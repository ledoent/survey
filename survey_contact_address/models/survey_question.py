# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models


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
                ("name", "=", "contact_address"),
            ]
        return res
