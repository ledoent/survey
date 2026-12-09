# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import base64

from odoo.tests import HttpCase, tagged

from odoo.addons.sign_oca_base.models.sign_oca_evidence import sha256_hex
from odoo.addons.survey.tests.common import SurveyCase

# A 1x1 transparent PNG.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8A"
    "AAAASUVORK5CYII="
)
DATA_URL = "data:image/png;base64," + base64.b64encode(PNG).decode()


class SurveySignatureCase(SurveyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Credit application",
                "access_mode": "public",
                "users_login_required": False,
                "questions_layout": "one_page",
            }
        )
        cls.q_company = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "Company name",
                "question_type": "char_box",
                "sequence": 1,
            }
        )
        cls.q_signature = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "Signature",
                "question_type": "signature",
                "constr_mandatory": True,
                "sequence": 2,
            }
        )

    def _answer(self, **values):
        answer = {
            "signature": DATA_URL,
            "name": "Ada Signer",
            "mode": "draw",
            "consent": True,
        }
        answer.update(values)
        return answer


@tagged("post_install", "-at_install")
class TestSurveySignature(SurveySignatureCase):
    def test_validate(self):
        question = self.q_signature
        self.assertEqual(question.validate_question(self._answer()), {})
        self.assertIn(
            question.id, question.validate_question(self._answer(consent=False))
        )
        self.assertIn(
            question.id,
            question.validate_question(self._answer(signature="not base64!")),
        )
        not_an_image = "data:image/png;base64," + base64.b64encode(b"hello").decode()
        self.assertIn(
            question.id,
            question.validate_question(self._answer(signature=not_an_image)),
        )
        self.assertIn(question.id, question.validate_question({"signature": 1}))

    def test_save_and_complete(self):
        user_input = self.survey._create_answer(email="ada@example.com")
        user_input._save_lines(self.q_company, "Acme")
        user_input._save_lines(self.q_signature, self._answer())
        line = user_input.user_input_line_ids.filtered(
            lambda line: line.question_id == self.q_signature
        )
        self.assertEqual(line.answer_type, "signature")
        self.assertEqual(line.value_signature.content, PNG)
        self.assertEqual(line.value_signature_name, "Ada Signer")
        self.assertEqual(line.display_name, "Signed by Ada Signer")
        self.assertTrue(line.signature_consent_accepted)
        self.assertEqual(
            line.signature_consent_text, self.env.company.sign_oca_consent_text
        )
        self.assertFalse(line.sign_evidence_id)

        user_input._mark_done()
        evidence = line.sign_evidence_id
        self.assertTrue(evidence)
        self.assertEqual(evidence.res_model, "survey.user_input")
        self.assertEqual(evidence.res_id, user_input.id)
        self.assertEqual(evidence.signer_name, "Ada Signer")
        self.assertEqual(evidence.signer_email, "ada@example.com")
        self.assertEqual(evidence.signature_hash, sha256_hex(PNG))
        self.assertTrue(evidence.consent_accepted)
        self.assertEqual(evidence.integrity_state, "intact")
        self.assertEqual(
            evidence.document_hash, user_input._sign_evidence_document_hash()
        )
        self.assertEqual(user_input.sign_evidence_count, 1)
        self.assertFalse(user_input._sign_evidence_document_altered())

        # an answer changed after signing shows
        user_input.user_input_line_ids.filtered(
            lambda line: line.question_id == self.q_company
        ).value_char_box = "Acme Holdings"
        self.assertTrue(user_input._sign_evidence_document_altered())

    def test_question_consent_text(self):
        self.q_signature.signature_consent_text = "I accept the payment terms."
        user_input = self.survey._create_answer(email="ada@example.com")
        user_input._save_lines(self.q_signature, self._answer())
        user_input._mark_done()
        self.assertEqual(
            user_input.user_input_line_ids.sign_evidence_id.consent_text,
            "I accept the payment terms.",
        )

    def test_skipped_signature(self):
        self.q_signature.constr_mandatory = False
        user_input = self.survey._create_answer(email="ada@example.com")
        user_input._save_lines(self.q_signature, "")
        user_input._mark_done()
        line = user_input.user_input_line_ids
        self.assertTrue(line.skipped)
        self.assertFalse(line.sign_evidence_id)
        self.assertEqual(user_input.sign_evidence_count, 0)


@tagged("post_install", "-at_install")
class TestSurveySignedCopy(SurveySignatureCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = cls.env.ref("survey_signature.mail_template_signed_copy")

    def _complete(self, **kwargs):
        user_input = self.survey._create_answer(**kwargs)
        user_input._save_lines(self.q_company, "Acme")
        user_input._save_lines(self.q_signature, self._answer())
        user_input._mark_done()
        return user_input

    def _copies(self, user_input):
        return self.env["mail.mail"].search(
            [("model", "=", "survey.user_input"), ("res_id", "=", user_input.id)]
        )

    def test_copy_emailed_with_the_report(self):
        self.survey.signed_copy_mail_template_id = self.template
        user_input = self._complete(email="ada@example.com")
        mail = self._copies(user_input)
        self.assertEqual(len(mail), 1)
        self.assertEqual(mail.email_to, "ada@example.com")
        self.assertIn("Credit application", mail.subject)
        self.assertEqual(len(mail.attachment_ids), 1)
        self.assertTrue(
            mail.attachment_ids.name.startswith("Credit application - ada@example.com")
        )

    def test_no_copy(self):
        # no template on the survey
        self.assertFalse(self._copies(self._complete(email="ada@example.com")))
        self.survey.signed_copy_mail_template_id = self.template
        # nowhere to send it
        self.assertFalse(self._copies(self._complete()))
        # a test entry
        self.assertFalse(
            self._copies(self._complete(email="ada@example.com", test_entry=True))
        )

    def test_report(self):
        user_input = self._complete(email="ada@example.com")
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(
                "survey_signature.action_report_signed_copy", user_input.ids
            )[0]
            .decode()
        )
        self.assertIn("Company name", html)
        self.assertIn("Acme", html)
        self.assertIn("Signed by", html)
        self.assertIn("Ada Signer", html)
        self.assertIn("data:image/png;base64,", html)
        evidence = user_input.user_input_line_ids.sign_evidence_id
        self.assertIn(evidence.document_hash, html)


@tagged("post_install", "-at_install")
class TestSurveySignatureHttp(SurveySignatureCase, HttpCase):
    def _submit_result(self, response):
        # /survey/submit answers [correct_answers, result]
        return response.json()["result"][1]

    def test_submit_and_print(self):
        """A public respondent signs through the survey routes."""
        response = self._access_start(self.survey)
        user_input = self.env["survey.user_input"].search(
            [("survey_id", "=", self.survey.id)]
        )
        token = user_input.access_token
        csrf_token = self._find_csrf_token(response.text)
        self._access_begin(self.survey, token)
        response = self._access_submit(
            self.survey,
            token,
            {
                "csrf_token": csrf_token,
                "token": token,
                "button_submit": "finish",
                str(self.q_company.id): "Acme",
                str(self.q_signature.id): self._answer(),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("error", self._submit_result(response))
        self.assertEqual(user_input.state, "done")
        evidence = user_input.user_input_line_ids.sign_evidence_id
        self.assertEqual(evidence.signer_name, "Ada Signer")
        self.assertTrue(evidence.ip_address)
        self.assertTrue(evidence.user_agent)
        self.assertEqual(evidence.integrity_state, "intact")

        response = self.url_open(
            f"/survey/print/{self.survey.access_token}?answer_token={token}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Signed by", response.text)
        self.assertIn("o_survey_signature_image", response.text)

        self.authenticate("admin", "admin")
        response = self.url_open(f"/survey/results/{self.survey.id}")
        self.assertEqual(response.status_code, 200)

    def test_missing_consent_is_refused(self):
        response = self._access_start(self.survey)
        user_input = self.env["survey.user_input"].search(
            [("survey_id", "=", self.survey.id)]
        )
        token = user_input.access_token
        csrf_token = self._find_csrf_token(response.text)
        self._access_begin(self.survey, token)
        response = self._access_submit(
            self.survey,
            token,
            {
                "csrf_token": csrf_token,
                "token": token,
                "button_submit": "finish",
                str(self.q_company.id): "Acme",
                str(self.q_signature.id): self._answer(consent=False),
            },
        )
        result = self._submit_result(response)
        self.assertEqual(result.get("error"), "validation")
        self.assertIn(str(self.q_signature.id), result["fields"])
        self.assertNotEqual(user_input.state, "done")
        self.assertFalse(user_input.user_input_line_ids.sign_evidence_id)

    def test_tour(self):
        self.start_tour(
            f"/survey/start/{self.survey.access_token}", "survey_signature_tour"
        )
        user_input = self.env["survey.user_input"].search(
            [("survey_id", "=", self.survey.id)]
        )
        self.assertEqual(user_input.state, "done")
        line = user_input.user_input_line_ids.filtered(
            lambda line: line.question_id == self.q_signature
        )
        self.assertEqual(line.value_signature_name, "Ada Signer")
        self.assertEqual(line.signature_mode, "auto")
        self.assertTrue(line.value_signature.content.startswith(b"\x89PNG"))
        self.assertEqual(line.sign_evidence_id.integrity_state, "intact")
