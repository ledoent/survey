# Copyright 2025 Tecnativa - Eduardo Ezerouali
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from requests import HTTPError

from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException

from odoo.addons.base.tests.common import BaseCommon


@tagged("-at_install", "post_install")
class TestSurveyModelSelection(BaseCommon, HttpCase):
    # Keep the fixtures readable by the test: 20.0 rebinds them to a plain
    # internal user otherwise, who cannot read surveys.
    _test_user_groups = ()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "partner test survey"})
        cls.user_portal = cls._create_new_portal_user(
            partner_id=cls.partner.id,
            login="portal_survey",
            password="portal_survey",
        )
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Test Question Model",
                "survey_type": "custom",
                "questions_layout": "one_page",
                "access_mode": "public",
                "access_token": "b137640d-14d4-4748-9ef6-344caaaaaaf",
            }
        )
        cls.country_question = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "Country",
                "question_type": "model",
                "question_model_id": cls.env["ir.model"]._get_id("res.country"),
                "question_domain": '[("code", "in", ["ES", "US"])]',
                "question_default_ref": f"res.country,{cls.env.ref('base.es').id}",
            }
        )
        cls.question = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "State",
                "question_type": "model",
                "question_model_id": cls.env["ir.model"]._get_id("res.country.state"),
                "question_parent_id": cls.country_question.id,
            }
        )

    def test_question_model(self):
        """Choosing another country replaces the states on the page."""
        self.start_tour(
            f"/survey/start/{self.survey.access_token}",
            "test_survey_question_model",
            login="portal_survey",
        )
        lines = self.survey.user_input_ids.user_input_line_ids
        self.assertEqual(
            lines.mapped("value_model"),
            [self.env.ref("base.us"), self.env.ref("base.state_us_39")],
        )

    def test_options_route(self):
        """The states of another country, as the page asks for them."""
        answer = self.survey._create_answer(user=self.env.ref("base.public_user"))
        url = (
            f"/survey/model_selection/{self.survey.access_token}/{answer.access_token}"
        )
        # In the database's order, as the route sorts: collations differ.
        us_states = self.env["res.country.state"].search(
            [("country_id.code", "=", "US")], order="name"
        )
        records = self.make_jsonrpc_request(
            url,
            {"question_id": self.question.id, "parent_id": self.env.ref("base.us").id},
        )
        self.assertEqual([record["id"] for record in records], us_states.ids)
        refused = [
            # a country the country question does not offer
            (
                url,
                {
                    "question_id": self.question.id,
                    "parent_id": self.env.ref("base.ca").id,
                },
            ),
            # a question without a parent
            (url, {"question_id": self.country_question.id, "parent_id": False}),
            # someone else's answer
            (
                url.replace(answer.access_token, "wrong"),
                {"question_id": self.question.id},
            ),
        ]
        for route, params in refused:
            with self.assertRaises((HTTPError, JsonRpcException)):
                self.make_jsonrpc_request(route, params)

    def test_question_model_survey_manager_without_access_rights(self):
        """A survey editor is not necessarily an access rights administrator,
        but still needs to read ir.model to configure this question type."""
        survey_manager = new_test_user(
            self.env,
            login="survey_manager",
            groups="base.group_user,survey.group_survey_manager",
        )
        self.assertFalse(
            survey_manager.has_group("base.group_erp_manager"),
            "This test is only meaningful without access rights administration",
        )
        question = self.question.with_user(survey_manager)
        self.assertEqual(question.question_model_name, "res.country.state")
        # Creating a question of this type must not require ir.model write access
        question.copy()
