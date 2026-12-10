# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.tools import html2plaintext

TEXT_TYPES = ("char_box", "text_box")
CHOICE_TYPES = ("simple_choice", "multiple_choice")
KNOWN_TYPES = (*TEXT_TYPES, *CHOICE_TYPES, "numerical_box", "date", "datetime")


class SurveyUserInput(models.Model):
    _inherit = "survey.user_input"

    @api.model_create_multi
    def create(self, vals_list):
        user_inputs = super().create(vals_list)
        user_inputs.filtered(
            lambda ui: ui.partner_id and ui.survey_id.prefill_from_contact
        )._prefill_from_contact()
        return user_inputs

    def _prefill_from_contact(self):
        """Answer the questions linked to a field of the participant's contact.

        Only the questions about the participant's own contact are filled in:
        a question opening another contact (a node) and the questions filling
        that contact are about someone else.
        """
        for user_input in self:
            partner = user_input.partner_id.sudo()
            answered = user_input.user_input_line_ids.question_id
            for question in user_input._prefill_questions() - answered:
                answer = user_input._prefill_answer(
                    question, user_input._prefill_value(question, partner)
                )
                if answer is not None:
                    user_input._save_lines(question, answer)

    def _prefill_questions(self):
        self.ensure_one()
        nodes = self._get_partner_nodes()
        return self.survey_id.question_ids.filtered(
            lambda q: (
                q.res_partner_field and not q.survey_question_node_id and q not in nodes
            )
        )

    def _prefill_value(self, question, partner):
        """The contact's value for the field a question is linked to."""
        name = question.res_partner_field.name
        if name == "parent_name":
            # What "company name" means on a form: the company the contact
            # works for, or the contact itself when it is the company. 20.0
            # computes is_company from the VAT number, so a company without
            # one is recognised by the contacts it holds.
            company = partner.commercial_partner_id
            if company != partner or company.is_company or company.child_ids:
                return company.name
            return False
        if name not in partner._fields:
            return False
        return partner[name]

    def _prefill_answer(self, question, value):
        """The value in the shape ``_save_lines`` takes, or ``None``."""
        if value is False or value is None or value == "":
            return None
        question_type = question.question_type
        if question_type in CHOICE_TYPES:
            choices = self._prefill_choices(question, value)
            if not choices:
                return None
            return choices[0].id if question_type == "simple_choice" else choices.ids
        if isinstance(value, models.BaseModel):
            if not value:
                return None
            if question_type not in KNOWN_TYPES:
                # A type another module adds to answer with a record, such as
                # a model selection: answered with the record itself.
                return value[:1].id
            value = ", ".join(value.mapped("display_name"))
        if question_type in TEXT_TYPES:
            if question.res_partner_field.ttype == "html":
                value = html2plaintext(value)
            return str(value)
        if question_type == "numerical_box":
            return value if isinstance(value, int | float) else None
        if question_type == "date":
            return fields.Date.to_string(value) if hasattr(value, "year") else None
        if question_type == "datetime":
            return fields.Datetime.to_string(value) if hasattr(value, "hour") else None
        return None

    def _prefill_choices(self, question, value):
        """The suggested answers matching the contact's value."""
        if isinstance(value, models.BaseModel):
            return question.suggested_answer_ids.filtered(
                lambda answer: (
                    answer.res_partner_field_resource_ref
                    and answer.res_partner_field_resource_ref._name == value._name
                    and answer.res_partner_field_resource_ref.id in value.ids
                )
            )
        return question.suggested_answer_ids.filtered(
            lambda answer: answer.value == str(value)
        )
