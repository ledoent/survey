# Copyright 2025 Tecnativa - Eduardo Ezerouali
# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import ast

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.http import request


class SurveyQuestion(models.Model):
    _inherit = "survey.question"

    # Most records a question offers: a safety net for a broad domain.
    _model_selection_limit = 2000

    question_type = fields.Selection(selection_add=[("model", "Model selection")])
    question_model_id = fields.Many2one(
        string="Applies to",
        comodel_name="ir.model",
        default=lambda self: self.env["ir.model"]._get_id("res.partner"),
        domain=lambda self: [("model", "in", self._get_selectable_models())],
        ondelete="cascade",
    )
    question_model_name = fields.Char(related="question_model_id.model")
    question_domain = fields.Char(string="Filter Domain")
    question_default_ref = fields.Reference(
        string="Default answer",
        selection="_selection_question_default_ref",
        help="Preselected when the participant has not answered yet, "
        "if the question offers it.",
    )
    question_default_from_location = fields.Boolean(
        string="Default from the participant's location",
        help="Preselect the participant's country, or their state or region, "
        "from their IP address. Needs a GeoIP database on the server; "
        "otherwise the default answer applies.",
    )
    question_parent_id = fields.Many2one(
        string="Depends on",
        comodel_name="survey.question",
        domain="[('survey_id', '=', survey_id), ('question_type', '=', 'model'), "
        "('id', '!=', id)]",
        ondelete="set null",
        copy=False,
        help="An earlier model selection question: only records linked to its "
        "answer are offered, such as the states of the chosen country.",
    )
    question_parent_field_id = fields.Many2one(
        string="Linked through",
        comodel_name="ir.model.fields",
        compute="_compute_question_parent_field_id",
        store=True,
        readonly=False,
        domain="[('model', '=', question_model_name), ('ttype', '=', 'many2one'), "
        "('relation', '=', question_parent_model_name)]",
        ondelete="cascade",
        copy=False,
    )
    question_parent_model_name = fields.Char(
        string="Depends on model",
        related="question_parent_id.question_model_id.model",
    )

    @api.model
    def _get_selectable_models(self):
        return [
            name
            for name, model in self.env.registry.items()
            if not model._abstract and not model._transient
        ]

    @api.model
    def _selection_question_default_ref(self):
        return [
            (model.model, model.name)
            for model in self.env["ir.model"].sudo().search([])
        ]

    @api.depends("question_model_id", "question_parent_id.question_model_id")
    def _compute_question_parent_field_id(self):
        for question in self:
            parent_model = question.question_parent_model_name
            if not parent_model or not question.question_model_name:
                question.question_parent_field_id = False
                continue
            current = question.question_parent_field_id
            if current and question._is_parent_field(current):
                continue
            candidates = (
                self.env["ir.model.fields"]
                .sudo()
                .search(
                    [
                        ("model", "=", question.question_model_name),
                        ("ttype", "=", "many2one"),
                        ("relation", "=", parent_model),
                    ]
                )
            )
            question.question_parent_field_id = (
                candidates if len(candidates) == 1 else False
            )

    def _is_parent_field(self, field):
        self.ensure_one()
        return (
            field.model == self.question_model_name
            and field.ttype == "many2one"
            and field.relation == self.question_parent_model_name
        )

    @api.constrains(
        "question_parent_id",
        "question_parent_field_id",
        "question_model_id",
        "survey_id",
        "sequence",
    )
    def _check_question_parent(self):
        dependents = self.search([("question_parent_id", "in", self.ids)])
        for question in (self | dependents).filtered("question_parent_id"):
            parent = question.question_parent_id
            if (
                parent.question_type != "model"
                or parent.survey_id != question.survey_id
            ):
                raise ValidationError(
                    self.env._(
                        '"%(question)s" can only depend on a model selection '
                        "question of the same survey.",
                        question=question.title,
                    )
                )
            order = question.survey_id.question_ids.sorted().ids
            if order.index(parent.id) >= order.index(question.id):
                raise ValidationError(
                    self.env._(
                        '"%(question)s" must come after "%(parent)s", '
                        "the question it depends on.",
                        question=question.title,
                        parent=parent.title,
                    )
                )
            field = question.question_parent_field_id
            if not field or not question._is_parent_field(field):
                raise ValidationError(
                    self.env._(
                        'Choose the field linking "%(question)s" to "%(parent)s".',
                        question=question.title,
                        parent=parent.title,
                    )
                )

    @api.constrains("question_default_ref", "question_model_id")
    def _check_question_default_ref(self):
        for question in self.filtered("question_default_ref"):
            if question.question_default_ref._name != question.question_model_name:
                raise ValidationError(
                    self.env._(
                        'The default answer of "%(question)s" must be a record '
                        "of the model it applies to.",
                        question=question.title,
                    )
                )

    def _get_parsed_domain(self):
        """Parse domain string safely into a Python list."""
        if not self.question_domain:
            return []
        try:
            domain = ast.literal_eval(self.question_domain)
            return domain if isinstance(domain, list) else []
        except (ValueError, SyntaxError):
            return []

    # Records offered to the participant
    # ------------------------------------------------------------------

    def _model_selection_model(self):
        """The question's model, as the participant.

        Records are read with the participant's access rights and language, never
        with sudo: a question on a model the participant cannot read offers
        nothing, whatever its domain.
        """
        self.ensure_one()
        env = request.env if request else self.env
        return env(su=False)[self.question_model_name]

    def _model_selection_domain(self, user_input, parent=None, with_parent=True):
        """Domain of the records this question offers.

        :param parent: the answer to the question this one depends on; read from
            ``user_input`` when not given. No answer offers only records linked
            to nothing.
        :param with_parent: False to ignore the question this one depends on.
        """
        self.ensure_one()
        domain = Domain(self._get_parsed_domain())
        field = self.question_parent_field_id
        if with_parent and self.question_parent_id and field:
            if parent is None:
                parent = self.question_parent_id._model_selection_value(user_input)
            domain &= Domain(field.name, "=", parent.id if parent else False)
        return domain

    def _model_selection_records(
        self, user_input, parent=None, domain=None, limit=None, with_parent=True
    ):
        """Records this question offers to the participant of ``user_input``."""
        self.ensure_one()
        model = self._model_selection_model()
        full_domain = self._model_selection_domain(
            user_input, parent=parent, with_parent=with_parent
        )
        if domain is not None:
            full_domain &= Domain(domain)
        rec_name = model._rec_name
        order = rec_name if rec_name and model._fields[rec_name].store else None
        return model.search(
            full_domain,
            order=order,
            limit=self._model_selection_limit if limit is None else limit,
        )

    def _model_selection_label(self, record):
        """How a record reads in the list.

        By its bare name when the question depends on another, which already
        says what it belongs to: "Ontario" rather than "Ontario (CA)".
        """
        self.ensure_one()
        rec_name = record._rec_name
        if self.question_parent_id and rec_name in record._fields:
            return record[rec_name]
        return record.display_name

    def _model_selection_check(self, user_input, answer):
        """The record an answer posted for this question names.

        :raises ValidationError: when the question does not offer it.
        """
        self.ensure_one()
        model = self._model_selection_model()
        if not answer:
            return model
        try:
            record_id = int(answer)
        except (TypeError, ValueError):
            record_id = 0
        record = record_id and self._model_selection_records(
            user_input, domain=[("id", "=", record_id)], limit=1
        )
        if not record:
            raise ValidationError(
                self.env._(
                    'This is not an answer to "%(question)s".', question=self.title
                )
            )
        return record

    # Default and current answer
    # ------------------------------------------------------------------

    def _model_selection_value(self, user_input):
        """The question's answer as it stands: the saved one, else its default."""
        self.ensure_one()
        lines = user_input.user_input_line_ids.filtered(
            lambda line: line.question_id == self
        )
        if lines:
            return lines[:1].value_model or self._model_selection_model()
        return self._model_selection_default(user_input)

    def _model_selection_default(self, user_input, parent=None):
        """The record to preselect before the participant answers.

        The participant's location first, when the question uses it, then the
        configured default; either only if the question offers it.
        """
        self.ensure_one()
        model = self._model_selection_model()
        candidates = []
        if self.question_default_from_location:
            location = self._model_selection_location_domain(self._visitor_geoip())
            if location is not None:
                candidates.append(location)
        default = self.question_default_ref
        if default and default._name == model._name:
            candidates.append(Domain("id", "=", default.id))
        for domain in candidates:
            record = self._model_selection_records(
                user_input, parent=parent, domain=domain, limit=1
            )
            if record:
                return record
        return model

    @api.model
    def _visitor_geoip(self):
        """The visitor's GeoIP record (``odoo.http.geoip.GeoIP``), or None."""
        return request.geoip if request else None

    def _model_selection_location_domain(self, geoip):
        """Domain matching the visitor's location in this question's model.

        Countries match the visitor's country, states its first subdivision.
        Returns None for a model without a known location; override to add one.
        """
        self.ensure_one()
        country_code = geoip and geoip.country_code
        if not country_code:
            return None
        if self.question_model_name == "res.country":
            return Domain("code", "=", country_code)
        if self.question_model_name == "res.country.state":
            subdivisions = geoip.subdivisions
            region = subdivisions[0].iso_code if subdivisions else None
            if not region:
                return None
            return Domain("country_id.code", "=", country_code) & Domain(
                "code", "=", region
            )
        return None

    def _model_selection_render_values(self, user_input, answer_lines):
        """What the survey page needs to render this question."""
        self.ensure_one()
        records = self._model_selection_records(user_input)
        if answer_lines:
            selected = answer_lines[:1].value_model
        else:
            selected = self._model_selection_default(user_input)
        return {
            "records": records,
            "selected_id": (
                selected.id if selected and selected.id in records.ids else False
            ),
        }
