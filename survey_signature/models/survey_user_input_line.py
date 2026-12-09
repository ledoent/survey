# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models

from odoo.addons.sign_oca_base.models.sign_oca_evidence import (
    sha256_hex,
    signature_bytes,
)


class SurveyUserInputLine(models.Model):
    _inherit = "survey.user_input.line"

    answer_type = fields.Selection(
        selection_add=[("signature", "Signature")],
        ondelete={"signature": "cascade"},
    )
    value_signature = fields.Binary(string="Signature", attachment=True)
    value_signature_name = fields.Char(string="Signed Name")
    signature_mode = fields.Selection(
        [("draw", "Drawn"), ("auto", "Typed"), ("load", "Uploaded image")]
    )
    signature_consent_text = fields.Text(string="Consent Text")
    signature_consent_accepted = fields.Boolean(string="Consent Accepted")
    sign_evidence_id = fields.Many2one(
        "sign.oca.evidence", string="Signature Evidence", readonly=True
    )

    @api.depends(
        "answer_type",
        "value_text_box",
        "value_numerical_box",
        "value_char_box",
        "value_date",
        "value_datetime",
        "suggested_answer_id.value",
        "matrix_row_id.value",
        "value_signature_name",
    )
    def _compute_display_name(self):
        res = super()._compute_display_name()
        for line in self.filtered(lambda line: line.answer_type == "signature"):
            line.display_name = self.env._(
                "Signed by %s", line.value_signature_name or "?"
            )
        return res

    def _sign_evidence_value(self):
        """This answer, as covered by the document hash."""
        self.ensure_one()
        if self.answer_type == "signature":
            raw = signature_bytes(self.value_signature)
            value = [self.value_signature_name or "", sha256_hex(raw)]
        elif self.answer_type == "suggestion":
            value = [self.suggested_answer_id.id, self.matrix_row_id.id]
        elif self.answer_type:
            value = self[f"value_{self.answer_type}"]
        else:
            value = None
        return [self.question_id.id, self.answer_type or "", self.skipped, value]
