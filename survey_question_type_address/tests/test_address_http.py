# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from unittest.mock import patch

from requests import HTTPError

from odoo.tests import HttpCase, tagged
from odoo.tests.common import JsonRpcException

from odoo.addons.base.tests.common import BaseCommon

from .test_address import HARRISBURG


@tagged("-at_install", "post_install")
class TestAddressHttp(BaseCommon, HttpCase):
    # Keep the fixtures readable by the test: 20.0 rebinds them to a plain
    # internal user otherwise, who cannot read surveys.
    _test_user_groups = ()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.us = cls.env.ref("base.us")
        cls.pennsylvania = cls.env.ref("base.state_us_39")
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Credit application",
                "access_mode": "public",
                "questions_layout": "one_page",
                "access_token": "5b1c6a52-2c4c-4c5a-9e44-address00001",
            }
        )
        cls.company = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "Company name",
                "question_type": "char_box",
                "constr_mandatory": True,
            }
        )
        cls.billing = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "Billing address",
                "question_type": "address",
                "constr_mandatory": True,
                "address_country_id": cls.us.id,
                "address_autofill": "billing",
                "address_suggest": True,
            }
        )
        cls.registered = cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": "Registered address",
                "question_type": "address",
                "constr_mandatory": True,
                "address_country_id": cls.us.id,
                "address_same_as_id": cls.billing.id,
            }
        )

    def _provider(self):
        def request(question, path, params):
            return [HARRISBURG]

        return patch.object(
            self.registry["survey.question"], "_address_provider_request", request
        )

    def test_tour(self):
        """Submit too soon, then pick a suggestion, keep "Same as", submit: both
        addresses are saved."""
        with self._provider():
            self.start_tour(
                f"/survey/start/{self.survey.access_token}", "test_survey_address"
            )
        answer = self.survey.user_input_ids
        self.assertEqual(answer.state, "done")
        lines = answer.user_input_line_ids.grouped("question_id")
        billing, registered = lines[self.billing], lines[self.registered]
        self.assertEqual(
            billing.value_address,
            "100 Market Street, Harrisburg PA 17101, United States",
        )
        self.assertEqual(billing.value_address_state_id, self.pennsylvania)
        self.assertTrue(registered.value_address_same_as)
        self.assertEqual(registered.value_address, billing.value_address)

        self.authenticate("admin", "admin")
        print_page = self.url_open(
            f"/survey/print/{self.survey.access_token}"
            f"?answer_token={answer.access_token}"
        )
        self.assertEqual(print_page.status_code, 200)
        self.assertIn("Harrisburg PA 17101", print_page.text)
        results = self.url_open(f"/survey/results/{self.survey.id}")
        self.assertEqual(results.status_code, 200)
        self.assertIn("100 Market Street, Harrisburg PA 17101", results.text)

    def test_routes(self):
        answer = self.survey._create_answer(user=self.env.ref("base.public_user"))
        tokens = f"{self.survey.access_token}/{answer.access_token}"
        layout = self.make_jsonrpc_request(
            f"/survey/address/country/{tokens}",
            {"question_id": self.billing.id, "country_id": self.env.ref("base.ca").id},
        )
        self.assertEqual(layout["labels"]["state_id"], "Province")
        with self._provider():
            results = self.make_jsonrpc_request(
                f"/survey/address/suggest/{tokens}",
                {
                    "question_id": self.billing.id,
                    "country_id": self.us.id,
                    "query": "100 Market",
                },
            )
        self.assertEqual(results[0]["detail"], "Harrisburg, PA 17101")
        elsewhere = self.env["survey.question"].create(
            {
                "survey_id": self.env["survey.survey"].create({"title": "Other"}).id,
                "title": "Elsewhere",
                "question_type": "address",
                "address_suggest": True,
            }
        )
        refused = [
            # someone else's answer
            (
                f"/survey/address/suggest/{self.survey.access_token}/wrong",
                {"question_id": self.billing.id, "query": "100 Market"},
            ),
            # a question of another survey
            (
                f"/survey/address/suggest/{tokens}",
                {"question_id": elsewhere.id, "query": "100 Market"},
            ),
        ]
        for route, params in refused:
            with self.assertRaises((HTTPError, JsonRpcException)):
                self.make_jsonrpc_request(route, params)
        answer._mark_done()
        with self.assertRaises((HTTPError, JsonRpcException)):
            self.make_jsonrpc_request(
                f"/survey/address/suggest/{tokens}",
                {"question_id": self.billing.id, "query": "100 Market"},
            )
