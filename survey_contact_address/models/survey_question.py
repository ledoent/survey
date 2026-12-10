# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models
from odoo.exceptions import ValidationError

ADDRESS_FIELD = "contact_address"


class SurveyQuestion(models.Model):
    _inherit = "survey.question"

    @api.depends("question_type")
    def _compute_allowed_partner_field_domain(self):
        """An address answers the contact's whole address.

        It maps to "Complete Address" (``contact_address``), which is computed
        and cannot be written: the answer is written to its parts instead.
        """
        res = super()._compute_allowed_partner_field_domain()
        for question in self.filtered(lambda q: q.question_type == "address"):
            question.allowed_partner_field_domain = [
                ("model", "=", "res.partner"),
                ("name", "=", ADDRESS_FIELD),
            ]
        return res

    @api.constrains("question_type", "res_partner_field")
    def _check_address_partner_field(self):
        """A question turned into an address keeps the field it was linked to;
        contact generation would then write the whole address into it."""
        for question in self:
            if (
                question.question_type == "address"
                and question.res_partner_field
                and question.res_partner_field.name != ADDRESS_FIELD
            ):
                raise ValidationError(
                    self.env._(
                        "An address question can only fill in the contact's "
                        '"Complete Address": change the contact field of '
                        '"%(question)s".',
                        question=question.title,
                    )
                )
