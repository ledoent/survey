# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class SurveySurvey(models.Model):
    _inherit = "survey.survey"

    prefill_from_contact = fields.Boolean(
        string="Fill in from the contact",
        help="When the participant is a known contact (a logged-in user, or a "
        "contact invited to the survey), the questions linked to a contact "
        "field start with that contact's values, for them to check and change.",
    )
