# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import json

from odoo import models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from odoo.addons.sign_oca_base.models.sign_oca_evidence import (
    sha256_hex,
    signature_bytes,
)

SIGNATURE_MODES = ("draw", "auto", "load")


class SurveyUserInput(models.Model):
    _name = "survey.user_input"
    _inherit = ("survey.user_input", "sign.oca.evidence.mixin")

    def _save_lines(self, question, answer, comment=None, overwrite_existing=True):
        if question.question_type != "signature":
            return super()._save_lines(
                question, answer, comment=comment, overwrite_existing=overwrite_existing
            )
        old_answers = self.env["survey.user_input.line"].search(
            [("user_input_id", "=", self.id), ("question_id", "=", question.id)]
        )
        if old_answers and not overwrite_existing:
            raise UserError(self.env._("This answer cannot be overwritten."))
        vals = self._get_signature_line_values(question, answer)
        if old_answers:
            old_answers.write(vals)
            return old_answers
        return self.env["survey.user_input.line"].create(vals)

    def _get_signature_line_values(self, question, answer):
        vals = {
            "user_input_id": self.id,
            "question_id": question.id,
            "skipped": True,
            "answer_type": False,
            "value_signature": False,
            "value_signature_name": False,
            "signature_mode": False,
            "signature_consent_text": False,
            "signature_consent_accepted": False,
        }
        if not answer:
            return vals
        mode = answer.get("mode")
        vals.update(
            skipped=False,
            answer_type="signature",
            value_signature=BinaryBytes(signature_bytes(answer["signature"])),
            value_signature_name=(answer.get("name") or "").strip()
            or self.partner_id.name
            or False,
            signature_mode=mode if mode in SIGNATURE_MODES else "draw",
            signature_consent_text=question._get_signature_consent_text(),
            signature_consent_accepted=bool(answer.get("consent")),
        )
        return vals

    def _mark_done(self):
        res = super()._mark_done()
        # The evidence is recorded when the survey is completed, so that its
        # document hash covers every final answer, not just those given
        # before the signature.
        for user_input in self:
            lines = user_input.user_input_line_ids.filtered(
                lambda line: (
                    line.answer_type == "signature" and not line.sign_evidence_id
                )
            )
            for line in lines:
                line.sign_evidence_id = user_input._sign_record_evidence(
                    signer_name=line.value_signature_name
                    or user_input.partner_id.name
                    or user_input.email
                    or self.env._("Anonymous"),
                    signer_email=user_input.email or False,
                    partner=user_input.partner_id,
                    signature=line.value_signature,
                    method=line.signature_mode,
                    consent_text=line.signature_consent_text,
                    consent_accepted=line.signature_consent_accepted,
                )
        self._send_signed_copy()
        return res

    def _send_signed_copy(self):
        for user_input in self:
            template = user_input.survey_id.signed_copy_mail_template_id
            if (
                template
                and not user_input.test_entry
                and (user_input.email or user_input.partner_id.email)
            ):
                template.send_mail(
                    user_input.id, email_layout_xmlid="mail.mail_notification_light"
                )

    # ------------------------------------------------------------------
    # Signed copy report
    # ------------------------------------------------------------------

    def _signed_copy_questions(self):
        """The pages and questions this participant was asked, in order."""
        self.ensure_one()
        asked = self.predefined_question_ids or self.survey_id.question_ids
        return self.survey_id.question_and_page_ids.filtered(
            lambda question: (
                question in asked
                if not question.is_page
                else bool(question.question_ids & asked)
            )
        )

    def _signed_copy_answers(self, question):
        self.ensure_one()
        return self.user_input_line_ids.filtered(
            lambda line: line.question_id == question and not line.skipped
        )

    def _signed_copy_evidence(self):
        self.ensure_one()
        return self.user_input_line_ids.sign_evidence_id.sudo()

    def _sign_evidence_document_hash(self):
        """SHA-256 of every answer of this participation."""
        self.ensure_one()
        lines = self.user_input_line_ids.sorted(
            lambda line: (line.question_id.id, line.id)
        )
        content = {
            "survey": self.survey_id.id,
            "user_input": self.id,
            "answers": [line._sign_evidence_value() for line in lines],
        }
        return sha256_hex(
            json.dumps(content, sort_keys=True, separators=(",", ":"), default=str)
        )
