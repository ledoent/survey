# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models

from odoo.addons.sign_oca_base.models.sign_oca_evidence import signature_bytes

# A drawn signature is a few kilobytes; an uploaded image is capped here.
SIGNATURE_MAX_BYTES = 1024 * 1024
SIGNATURE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")  # PNG, JPEG


class SurveyQuestion(models.Model):
    _inherit = "survey.question"

    question_type = fields.Selection(selection_add=[("signature", "Signature")])
    signature_consent_text = fields.Text(
        string="Consent Text",
        translate=True,
        help="Shown beside the signature; the respondent must accept it to "
        "sign. Leave empty to use the company's e-signature consent.",
    )

    signature_consent_display = fields.Text(
        compute="_compute_signature_consent_display",
        help="The consent text the respondent is shown.",
    )

    @api.depends("signature_consent_text")
    @api.depends_context("company")
    def _compute_signature_consent_display(self):
        for question in self:
            question.signature_consent_display = question._get_signature_consent_text()

    def _get_signature_consent_text(self):
        self.ensure_one()
        return (
            self.signature_consent_text or self.env.company.sign_oca_consent_text or ""
        )

    def validate_question(self, answer, comment=None):
        errors = super().validate_question(answer, comment)
        if errors or self.question_type != "signature" or not answer:
            return errors
        return self._validate_signature(answer)

    def _validate_signature(self, answer):
        unreadable = {self.id: self.env._("The signature could not be read.")}
        if not isinstance(answer, dict) or not isinstance(answer.get("signature"), str):
            return unreadable
        if not answer.get("consent"):
            return {self.id: self.env._("Please agree to sign electronically.")}
        try:
            raw = signature_bytes(answer["signature"])
        except ValueError:
            return unreadable
        if len(raw) > SIGNATURE_MAX_BYTES or not raw.startswith(SIGNATURE_MAGIC):
            return unreadable
        return {}
