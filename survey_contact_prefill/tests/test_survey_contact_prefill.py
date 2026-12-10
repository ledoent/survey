# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from types import SimpleNamespace

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSurveyContactPrefill(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def field(name):
            return cls.env["ir.model.fields"]._get("res.partner", name).id

        cls.belgium = cls.env.ref("base.be")
        cls.france = cls.env.ref("base.fr")
        cls.vip, cls.prospect = cls.env["res.partner.category"].create(
            [{"name": "VIP"}, {"name": "Prospect"}]
        )
        cls.company = cls.env["res.partner"].create(
            {"name": "Acme Tools", "is_company": True}
        )
        cls.contact = cls.env["res.partner"].create(
            {
                "name": "Ada Buyer",
                "parent_id": cls.company.id,
                "email": "ada@example.com",
                "street": "1 Main Street",
                "country_id": cls.belgium.id,
                "category_id": [Command.set(cls.vip.ids)],
            }
        )
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Credit application",
                "access_mode": "public",
                "questions_layout": "one_page",
                "prefill_from_contact": True,
            }
        )

        def question(title, sequence, partner_field=None, **vals):
            return cls.env["survey.question"].create(
                {
                    "survey_id": cls.survey.id,
                    "title": title,
                    "sequence": sequence,
                    "question_type": "char_box",
                    "res_partner_field": partner_field and field(partner_field),
                    **vals,
                }
            )

        cls.q_company = question("Company name", 1, "parent_name")
        cls.q_email = question("Email", 2, "email")
        cls.q_street = question("Address", 3, "street")
        cls.q_country = question(
            "Country",
            4,
            "country_id",
            question_type="simple_choice",
            suggested_answer_ids=[
                Command.create(
                    {
                        "value": country.name,
                        "res_partner_field_resource_ref": f"res.country,{country.id}",
                    }
                )
                for country in cls.belgium | cls.france
            ],
        )
        cls.q_tags = question(
            "Tags",
            5,
            "category_id",
            question_type="multiple_choice",
            suggested_answer_ids=[
                Command.create(
                    {
                        "value": tag.name,
                        "res_partner_field_resource_ref": (
                            f"res.partner.category,{tag.id}"
                        ),
                    }
                )
                for tag in cls.vip | cls.prospect
            ],
        )
        cls.q_unlinked = question("Anything else?", 6)
        # A trade reference: another contact, opened by its name.
        cls.q_reference = question("Reference company", 7, "name")
        cls.q_reference_email = question(
            "Reference email",
            8,
            "email",
            survey_question_node_id=cls.q_reference.id,
        )

    def _answers(self, user_input):
        return {
            line.question_id: line.suggested_answer_id.value or line.display_name
            for line in user_input.user_input_line_ids
        }

    def test_invited_contact(self):
        user_input = self.survey._create_answer(partner=self.contact)
        lines = user_input.user_input_line_ids
        self.assertEqual(
            lines.question_id,
            self.q_company
            | self.q_email
            | self.q_street
            | self.q_country
            | self.q_tags,
        )
        by_question = lines.grouped("question_id")
        self.assertEqual(by_question[self.q_company].value_char_box, "Acme Tools")
        self.assertEqual(by_question[self.q_email].value_char_box, "ada@example.com")
        self.assertEqual(by_question[self.q_street].value_char_box, "1 Main Street")
        self.assertEqual(
            by_question[self.q_country].suggested_answer_id.value, "Belgium"
        )
        self.assertEqual(by_question[self.q_tags].suggested_answer_id.value, "VIP")
        # Prefilled answers are a starting point, not a submission.
        self.assertEqual(user_input.state, "new")

    def test_logged_in_user(self):
        user = new_test_user(self.env, login="ada", groups="base.group_portal")
        user.partner_id.write(
            {"parent_id": self.company.id, "email": "ada@example.org"}
        )
        user_input = self.survey._create_answer(user=user)
        by_question = user_input.user_input_line_ids.grouped("question_id")
        self.assertEqual(by_question[self.q_company].value_char_box, "Acme Tools")
        self.assertEqual(by_question[self.q_email].value_char_box, "ada@example.org")

    def test_company_participant(self):
        user_input = self.survey._create_answer(partner=self.company)
        by_question = user_input.user_input_line_ids.grouped("question_id")
        self.assertEqual(by_question[self.q_company].value_char_box, "Acme Tools")

    def test_no_company(self):
        alone = self.env["res.partner"].create({"name": "Sole Trader"})
        user_input = self.survey._create_answer(partner=alone)
        self.assertNotIn(self.q_company, user_input.user_input_line_ids.question_id)

    def test_anonymous_or_disabled(self):
        self.assertFalse(
            self.survey._create_answer(email="x@example.com").user_input_line_ids
        )
        self.survey.prefill_from_contact = False
        self.assertFalse(
            self.survey._create_answer(partner=self.contact).user_input_line_ids
        )

    def test_page_shows_the_contact_values(self):
        user_input = self.survey._create_answer(partner=self.contact)
        user_input.state = "in_progress"
        response = self.url_open(
            f"/survey/{self.survey.access_token}/{user_input.access_token}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('value="Acme Tools"', response.text)
        self.assertIn('value="ada@example.com"', response.text)

    def test_record_for_a_type_answered_with_records(self):
        """A question type added by another module gets the record's id."""
        user_input = self.env["survey.user_input"]
        country = self.env.ref("base.us")
        field = SimpleNamespace(ttype="many2one")
        model_question = SimpleNamespace(question_type="model", res_partner_field=field)
        self.assertEqual(
            user_input._prefill_answer(model_question, country), country.id
        )
        self.assertIsNone(
            user_input._prefill_answer(model_question, country.browse()),
            "No record, no answer",
        )
        text_question = SimpleNamespace(
            question_type="char_box", res_partner_field=field
        )
        self.assertEqual(
            user_input._prefill_answer(text_question, country), country.display_name
        )
