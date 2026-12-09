# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class SurveySurvey(models.Model):
    _inherit = "survey.survey"

    signed_copy_mail_template_id = fields.Many2one(
        "mail.template",
        string="Signed Copy Email",
        domain="[('model', '=', 'survey.user_input')]",
        help="Emailed to the participant when they complete the survey, with a "
        "PDF of their answers and signatures attached. The participant's address "
        "comes from a question set to 'Save as user email'. Leave empty to send "
        "nothing.",
    )
