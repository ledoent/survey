# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from types import SimpleNamespace
from unittest.mock import patch

from lxml import html

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("-at_install", "post_install")
class TestModelSelection(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.public_user = cls.env.ref("base.public_user")
        cls.us = cls.env.ref("base.us")
        cls.ca = cls.env.ref("base.ca")
        cls.es = cls.env.ref("base.es")
        cls.pennsylvania = cls.env.ref("base.state_us_39")
        cls.ontario = cls.env.ref("base.state_ca_on")
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Where are you",
                "access_mode": "public",
                "questions_layout": "one_page",
            }
        )
        cls.country_question = cls._question(
            "Country",
            "res.country",
            question_domain="[('code', 'in', ['US', 'CA', 'ES'])]",
            question_default_ref=f"res.country,{cls.us.id}",
        )
        cls.state_question = cls._question(
            "State", "res.country.state", question_parent_id=cls.country_question.id
        )
        cls.answer = cls.survey._create_answer(user=cls.public_user)

    @classmethod
    def _question(cls, title, model, **values):
        return cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": title,
                "question_type": "model",
                "question_model_id": cls.env["ir.model"]._get_id(model),
                **values,
            }
        )

    def _as_public(self, records):
        """Records as the controller holds them: sudo, for the public visitor."""
        return records.with_user(self.public_user).sudo()

    def _offered(self, question):
        return self._as_public(question)._model_selection_records(self.answer)

    def _save(self, question, answer):
        self._as_public(self.answer)._save_lines(self._as_public(question), answer)

    def _answer_of(self, question):
        return self.answer.user_input_line_ids.filtered(
            lambda line: line.question_id == question
        )

    def _geoip(self, country_code, region=None):
        geoip = SimpleNamespace(
            country_code=country_code,
            subdivisions=[SimpleNamespace(iso_code=region)] if region else [],
        )
        return patch.object(
            self.registry["survey.question"], "_visitor_geoip", lambda self: geoip
        )

    def test_offered_as_participant(self):
        """Records are read with the participant's rights, never sudo."""
        offered = self._offered(self.country_question)
        self.assertEqual(offered, self.us | self.ca | self.es)
        self.assertEqual(offered.env.user, self.public_user)
        self.assertFalse(offered.env.su)
        contacts = self._question("Contact", "res.partner")
        self.assertGreater(self.env["res.partner"].search_count([]), 1)
        self.assertFalse(
            self._offered(contacts), "A visitor may read no contact, so none is offered"
        )

    def test_parent_filters_records(self):
        self.assertEqual(
            self._offered(self.state_question).country_id,
            self.us,
            "Before an answer, the country's default decides the states",
        )
        self._save(self.country_question, str(self.ca.id))
        self.assertEqual(self._offered(self.state_question).country_id, self.ca)
        self._save(self.country_question, "")
        self.assertFalse(self._offered(self.state_question))

    def test_save_refuses_what_is_not_offered(self):
        self._save(self.country_question, str(self.ca.id))
        for posted in (
            str(self.pennsylvania.id),  # a state of another country
            str(self.env.ref("base.partner_admin").id),  # a contact's id
            "not an id",
        ):
            with self.assertRaises(ValidationError):
                self._save(self.state_question, posted)
        self._save(self.state_question, str(self.ontario.id))
        self.assertEqual(self._answer_of(self.state_question).value_model, self.ontario)
        self._save(self.state_question, "")
        self.assertTrue(self._answer_of(self.state_question).skipped)

    def test_default_answer(self):
        values = self._as_public(self.country_question)._model_selection_render_values(
            self.answer, self._answer_of(self.country_question)
        )
        self.assertEqual(values["selected_id"], self.us.id)
        self.country_question.question_domain = "[('code', '!=', 'US')]"
        values = self._as_public(self.country_question)._model_selection_render_values(
            self.answer, self._answer_of(self.country_question)
        )
        self.assertFalse(values["selected_id"], "A default not offered is not used")

    def test_default_from_location(self):
        self.country_question.question_default_from_location = True
        self.state_question.question_default_from_location = True
        country = self._as_public(self.country_question)
        state = self._as_public(self.state_question)
        with self._geoip("ES"):
            self.assertEqual(country._model_selection_default(self.answer), self.es)
        with self._geoip("FR"):
            self.assertEqual(
                country._model_selection_default(self.answer),
                self.us,
                "A country the question does not offer falls back to the default",
            )
        with self._geoip("US", "PA"):
            self.assertEqual(
                state._model_selection_default(self.answer), self.pennsylvania
            )
        with self._geoip("CA", "ON"):
            self.assertEqual(
                state._model_selection_default(self.answer),
                self.ontario,
                "The located country also decides the states",
            )
        with self._geoip(None):
            self.assertEqual(country._model_selection_default(self.answer), self.us)

    def test_page_renders_saved_answer(self):
        self._save(self.country_question, str(self.ca.id))
        self._save(self.state_question, str(self.ontario.id))
        question = self._as_public(self.state_question)
        page = html.fromstring(
            self.env["ir.qweb"]._render(
                "survey_question_type_model_selection.question_model",
                {
                    "question": question,
                    "answer": self.answer,
                    "answer_lines": self._answer_of(self.state_question),
                    "survey": self.survey,
                },
            )
        )
        select = page.xpath("//select")[0]
        self.assertEqual(select.get("name"), str(self.state_question.id))
        self.assertEqual(
            select.get("data-parent-question"), str(self.country_question.id)
        )
        self.assertEqual(select.xpath("option[1]/@value"), [""])
        self.assertEqual(
            select.xpath("option[@selected]/@value"), [str(self.ontario.id)]
        )
        self.assertEqual(
            select.xpath("option[@selected]/text()"),
            ["Ontario"],
            "The country is already chosen above: no (CA)",
        )
        self.assertEqual(
            len(select.xpath("option")) - 1,
            self.env["res.country.state"].search_count(
                [("country_id", "=", self.ca.id)]
            ),
        )

    def test_parent_field_and_constraints(self):
        self.assertEqual(
            self.state_question.question_parent_field_id,
            self.env.ref("base.field_res_country_state__country_id"),
        )
        with self.assertRaises(ValidationError):
            self.country_question.sequence = self.state_question.sequence + 1
        other = self.env["survey.survey"].create({"title": "Other"})
        with self.assertRaises(ValidationError):
            self.state_question.question_parent_id = self.env["survey.question"].create(
                {
                    "survey_id": other.id,
                    "title": "Elsewhere",
                    "question_type": "model",
                    "question_model_id": self.env["ir.model"]._get_id("res.country"),
                }
            )
        with self.assertRaises(ValidationError):
            self.country_question.question_default_ref = (
                f"res.partner,{self.env.user.partner_id.id}"
            )

    def test_copy_keeps_dependency(self):
        copy = self.survey.copy()
        country, state = copy.question_ids.sorted()
        self.assertEqual(state.question_parent_id, country)
        self.assertEqual(
            state.question_parent_field_id, self.state_question.question_parent_field_id
        )
