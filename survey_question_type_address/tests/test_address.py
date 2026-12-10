# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import json
from types import SimpleNamespace
from unittest.mock import patch

import requests
from lxml import html

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from odoo.addons.survey_question_type_address.models import survey_question

MODULE = "odoo.addons.survey_question_type_address.models.survey_question"


def feature(**properties):
    return {"type": "Feature", "properties": properties}


HARRISBURG = feature(
    type="house",
    housenumber="100",
    name="Keystone Plaza",
    street="Market Street",
    city="Harrisburg",
    state="Pennsylvania",
    postcode="17101",
    countrycode="US",
)


@tagged("-at_install", "post_install")
class TestAddressQuestion(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.public_user = cls.env.ref("base.public_user")
        cls.us = cls.env.ref("base.us")
        cls.ca = cls.env.ref("base.ca")
        cls.de = cls.env.ref("base.de")
        cls.pennsylvania = cls.env.ref("base.state_us_39")
        cls.ontario = cls.env.ref("base.state_ca_on")
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Credit application",
                "access_mode": "public",
                "questions_layout": "one_page",
            }
        )
        cls.billing = cls._question(
            "Billing address",
            constr_mandatory=True,
            address_autofill="billing",
            address_suggest=True,
        )
        cls.registered = cls._question(
            "Registered address",
            constr_mandatory=True,
            address_same_as_id=cls.billing.id,
        )
        cls.bank = cls._question("Bank address", address_show_country=False)
        cls.answer = cls.survey._create_answer(user=cls.public_user)
        cls.harrisburg = {
            "street": "100 Market Street",
            "street2": "",
            "city": "Harrisburg",
            "state_id": cls.pennsylvania.id,
            "zip": "17101",
            "country_id": cls.us.id,
        }

    @classmethod
    def _question(cls, title, **values):
        return cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": title,
                "question_type": "address",
                "address_country_id": cls.us.id,
                **values,
            }
        )

    def setUp(self):
        super().setUp()
        survey_question._cache.clear()
        survey_question._calls.clear()
        survey_question._calls_by_answer.clear()

    def _as_public(self, records):
        """Records as the controller holds them: sudo, for the public visitor."""
        return records.with_user(self.public_user).sudo()

    def _save(self, question, answer):
        self._as_public(self.answer)._save_lines(self._as_public(question), answer)

    def _line(self, question):
        return self.answer.user_input_line_ids.filtered(
            lambda line: line.question_id == question
        )

    def _provider(self, features):
        """Replace the address provider, recording what is asked of it."""
        calls = []

        def request(question, path, params):
            calls.append((path, params))
            return features

        return calls, patch.object(
            self.registry["survey.question"], "_address_provider_request", request
        )

    # Layout and validation
    # ------------------------------------------------------------------

    def test_layout_follows_country(self):
        layout = self.billing._address_layout(self.us)
        self.assertEqual(layout["locality"], ["city", "state_id", "zip"])
        self.assertEqual(layout["required"], ["street", "city", "state_id", "zip"])
        self.assertEqual(layout["labels"]["state_id"], "State")
        self.assertEqual(layout["labels"]["zip"], "ZIP code")
        self.assertEqual(
            {state_id for state_id, name in layout["states"]},
            set(self.us.state_ids.ids),
        )
        layout = self.billing._address_layout(self.ca)
        self.assertEqual(layout["labels"]["state_id"], "Province")
        self.assertEqual(layout["labels"]["zip"], "Postal code")
        layout = self.billing._address_layout(self.de)
        self.assertEqual(
            layout["locality"],
            ["zip", "city"],
            "The postal code comes first, and a German address carries no state",
        )
        self.assertFalse(layout["zip_pattern"])

    def test_validation(self):
        validate = self.billing.validate_question
        self.assertEqual(validate(self.harrisburg), {})
        self.assertEqual(
            validate({}),
            {self.billing.id: "This question requires an answer."},
        )
        self.assertEqual(
            validate({"street": "100 Market Street", "country_id": self.us.id}),
            {self.billing.id: "Please fill in: City, State, ZIP code"},
        )
        self.assertEqual(
            validate(self.harrisburg | {"zip": "1710"}),
            {self.billing.id: "ZIP code is not valid."},
        )
        self.assertIn(
            self.billing.id,
            validate(self.harrisburg | {"state_id": self.ontario.id}),
            "A state of another country",
        )
        self.assertEqual(
            validate(
                {
                    "street": "Unter den Linden 1",
                    "zip": "10117",
                    "city": "Berlin",
                    "country_id": self.de.id,
                }
            ),
            {},
            "No state needed, any postal code",
        )
        self.assertEqual(
            self.bank.validate_question({}), {}, "An optional address may be empty"
        )
        self.assertIn(
            self.bank.id,
            self.bank.validate_question({"city": "Harrisburg"}),
            "But one begun must be complete",
        )

    def test_same_as_validation(self):
        self.assertEqual(
            self.registered.validate_question({"same_as": True}),
            {
                self.registered.id: 'Fill in "Billing address" first: '
                "this address copies it."
            },
        )
        self.assertEqual(
            self.registered.validate_question(self.harrisburg | {"same_as": True}), {}
        )

    # Saving
    # ------------------------------------------------------------------

    def test_save_and_format(self):
        self._save(self.billing, self.harrisburg | {"street2": "Suite 4"})
        line = self._line(self.billing)
        self.assertEqual(line.answer_type, "address")
        self.assertEqual(line.value_address_state_id, self.pennsylvania)
        self.assertEqual(
            line._address_lines(),
            ["100 Market Street", "Suite 4", "Harrisburg PA 17101", "United States"],
        )
        self.assertEqual(
            line.value_address,
            "100 Market Street, Suite 4, Harrisburg PA 17101, United States",
        )
        self.assertEqual(line.display_name, line.value_address)
        self.assertEqual(line._get_answer_value(), line.value_address)
        self._save(self.billing, {"country_id": self.us.id})
        self.assertTrue(line.skipped, "A country alone is no answer")
        self.assertFalse(line.answer_type)
        self.assertFalse(line.value_address_city)
        self.assertFalse(line.value_address)

    def test_same_as_copies(self):
        self._save(self.registered, {"same_as": True, "city": "Elsewhere"})
        self.assertTrue(self._line(self.registered).skipped, "Nothing to copy")
        self._save(self.billing, self.harrisburg)
        # The page also posts the copied parts; the saved answer is what counts.
        self._save(self.registered, {"same_as": True, "city": "Elsewhere"})
        line = self._line(self.registered)
        self.assertTrue(line.value_address_same_as)
        self.assertEqual(line.value_address, self._line(self.billing).value_address)
        self._save(self.registered, self.harrisburg | {"city": "Pittsburgh"})
        self.assertFalse(line.value_address_same_as)
        self.assertEqual(line.value_address_city, "Pittsburgh")

    def test_same_as_keeps_the_copied_address(self):
        """A copy through another copy, into a question that does not ask for
        the country, keeps the address whole: there the participant could not
        correct it."""
        self.bank.address_same_as_id = self.registered
        toronto = {
            "street": "1 Front Street West",
            "city": "Toronto",
            "state_id": self.ontario.id,
            "zip": "M5J 2X5",
            "country_id": self.ca.id,
        }
        self.assertEqual(self.bank.validate_question(toronto | {"same_as": True}), {})
        self.assertIn(
            self.bank.id,
            self.bank.validate_question(toronto),
            "Typed in, the state must be of the question's country",
        )
        self._save(self.billing, toronto)
        self._save(self.registered, toronto | {"same_as": True})
        self._save(self.bank, toronto | {"same_as": True})
        self.assertRecordValues(
            self._line(self.bank),
            [
                {
                    "value_address_same_as": True,
                    "value_address_state_id": self.ontario.id,
                    "value_address_country_id": self.ca.id,
                }
            ],
        )

    def test_hidden_country(self):
        self._save(self.bank, self.harrisburg | {"country_id": self.ca.id})
        self.assertEqual(
            self._line(self.bank).value_address_country_id,
            self.us,
            "A question that does not ask for the country keeps its own",
        )

    def test_same_as_constraint_and_copy(self):
        with self.assertRaises(ValidationError):
            self.billing.address_same_as_id = self.registered
        other = self.env["survey.survey"].create({"title": "Other"})
        with self.assertRaises(ValidationError):
            self.registered.address_same_as_id = self.env["survey.question"].create(
                {
                    "survey_id": other.id,
                    "title": "Elsewhere",
                    "question_type": "address",
                }
            )
        copy = self.survey.copy()
        billing, registered, bank = copy.question_ids.sorted()
        self.assertEqual(registered.address_same_as_id, billing)
        self.assertFalse(bank.address_same_as_id)

    # Rendering
    # ------------------------------------------------------------------

    def test_render_values(self):
        values = self._as_public(self.billing)._address_render_values(
            self.answer, self._line(self.billing)
        )
        self.assertEqual(values["country"], self.us)
        self.assertEqual(
            values["autocomplete"]["street"],
            f"section-q{self.billing.id} billing address-line1",
        )
        registered = self._as_public(self.registered)
        values = registered._address_render_values(
            self.answer, self._line(self.registered)
        )
        self.assertTrue(values["same_as_checked"], "A first visit starts ticked")
        self.assertFalse(values["same_as_value"], "Nothing to copy yet")
        self._save(self.billing, self.harrisburg)
        self._save(self.registered, {})
        values = registered._address_render_values(
            self.answer, self._line(self.registered)
        )
        self.assertFalse(values["same_as_checked"], "Skipped before: not ticked")
        self.assertEqual(json.loads(values["same_as_value"])["city"], "Harrisburg")
        self.assertEqual(
            values["autocomplete"]["street"],
            f"section-q{self.registered.id} address-line1",
            "Another address keeps to its own section",
        )

    def test_same_as_offered_with_something_to_copy(self):
        registered = self._as_public(self.registered)

        def offered():
            values = registered._address_render_values(
                self.answer, self._line(self.registered)
            )
            return bool(values["same_as"])

        self.assertTrue(offered(), "Billing is on the same page")
        self.answer.predefined_question_ids = self.registered | self.bank
        self.assertFalse(offered(), "Billing was not drawn for this participant")
        self.answer.predefined_question_ids = self.survey.question_ids
        self.survey.questions_layout = "page_per_section"
        first, second = self.env["survey.question"].create(
            [
                {"survey_id": self.survey.id, "title": title, "is_page": True}
                for title in ("Your company", "Its registration")
            ]
        )

        def order(*questions):
            for sequence, question in enumerate(questions):
                question.sequence = sequence

        order(first, self.billing, self.registered, second, self.bank)
        self.assertTrue(offered(), "Billing is in the same section")
        order(first, self.billing, second, self.registered, self.bank)
        self.assertFalse(offered(), "Billing is in an earlier section, unanswered")
        self._save(self.billing, {})
        self.assertFalse(offered(), "Billing was skipped")
        self._save(self.billing, self.harrisburg)
        self.assertTrue(offered(), "Billing was answered")

    def test_country_from_location(self):
        self.billing.address_country_from_location = True
        billing = self._as_public(self.billing)

        def located(country_code):
            geoip = SimpleNamespace(country_code=country_code)
            return patch.object(
                self.registry["survey.question"], "_address_geoip", lambda self: geoip
            )

        with located("CA"):
            self.assertEqual(billing._address_default_country(), self.ca)
        with located(None):
            self.assertEqual(billing._address_default_country(), self.us)
        with located("CA"):
            self.assertEqual(
                self._as_public(self.bank)._address_default_country(), self.us
            )

    def test_page_renders(self):
        self._save(self.billing, self.harrisburg)
        page = html.fromstring(
            self.env["ir.qweb"]._render(
                "survey_question_type_address.question_address",
                {
                    "question": self._as_public(self.billing),
                    "answer": self.answer,
                    "answer_lines": self._line(self.billing),
                    "survey": self.survey,
                },
            )
        )
        street = page.xpath("//input[@data-address-part='street']")[0]
        self.assertEqual(street.get("value"), "100 Market Street")
        self.assertEqual(street.get("role"), "combobox")
        self.assertEqual(
            page.xpath(
                "//select[@data-address-part='state_id']/option[@selected]/text()"
            ),
            ["Pennsylvania"],
        )
        self.assertEqual(
            len(page.xpath("//select[@data-address-part='state_id']/option")) - 1,
            len(self.us.state_ids),
        )
        self.assertEqual(
            page.xpath(
                "//select[@data-address-part='country_id']/option[@selected]/@value"
            ),
            [str(self.us.id)],
        )
        self.assertEqual(
            page.xpath("//div[@data-address-cell='zip']/@style"), ["order: 2"]
        )
        self.assertFalse(page.xpath("//input[@data-address-same-as]"))
        page = html.fromstring(
            self.env["ir.qweb"]._render(
                "survey_question_type_address.question_address",
                {
                    "question": self._as_public(self.bank),
                    "answer": self.answer,
                    "answer_lines": self._line(self.bank),
                    "survey": self.survey,
                },
            )
        )
        self.assertFalse(page.xpath("//select[@data-address-part='country_id']"))
        self.assertFalse(page.xpath("//input[@role='combobox']"), "Suggestions off")

    # Suggestions
    # ------------------------------------------------------------------

    def test_suggestions(self):
        features = [
            HARRISBURG,
            # the same address again, as another place at it
            feature(**dict(HARRISBURG["properties"], name="An office")),
            feature(
                type="street",
                name="Market Street",
                city="Pittsburgh",
                state="Pennsylvania",
                postcode="15222",
                countrycode="US",
            ),
            feature(type="city", name="Marketville", countrycode="US"),
            feature(
                type="house",
                housenumber="100",
                street="Market Street",
                city="Toronto",
                state="Ontario",
                postcode="M5V 2T6",
                countrycode="CA",
            ),
        ]
        calls, provider = self._provider(features)
        with provider:
            results = self._as_public(self.billing)._address_suggest(
                self.answer, query="100 Market St", country=self.us
            )
        self.assertEqual(calls[0][0], "/api")
        self.assertEqual(calls[0][1]["countrycode"], "US")
        self.assertEqual(calls[0][1]["layer"], ["house", "street"])
        self.assertEqual(
            [(r["label"], r["detail"]) for r in results],
            [
                ("100 Market Street", "Harrisburg, PA 17101"),
                ("100 Market Street", "Pittsburgh, PA 15222"),
                ("100 Market Street", "Toronto, ON M5V 2T6, Canada"),
            ],
            "One per address; a street keeps the number typed; a place is no address",
        )
        self.assertEqual(results[0]["state_id"], self.pennsylvania.id)
        self.assertEqual(results[0]["country_id"], self.us.id)
        self.assertEqual(results[2]["country_id"], self.ca.id)
        self.bank.address_suggest = True
        with provider:
            results = self._as_public(self.bank)._address_suggest(
                self.answer, query="100 Market Street", country=self.us
            )
        self.assertNotIn(
            self.ca.id,
            [r["country_id"] for r in results],
            "Not in another country when the question keeps its own",
        )

    def test_suggestions_match_what_was_typed(self):
        """Results sharing only the house number are dropped, abbreviations
        match their full word, and the best match comes first."""
        noise = [
            feature(
                type="house",
                housenumber=number,
                street=street,
                city=city,
                state="Texas",
                postcode="77009",
                countrycode="US",
            )
            for number, street, city in (
                ("100", "Wythe Creek Road", "Poquoson"),
                ("1002", "Boundary Street", "Houston"),
            )
        ]
        road = feature(
            type="house",
            housenumber="100",
            street="Market Road",
            city="Harrisburg",
            state="Pennsylvania",
            postcode="17102",
            countrycode="US",
        )
        _calls, provider = self._provider([*noise, road, HARRISBURG])
        with provider:
            results = self._as_public(self.billing)._address_suggest(
                self.answer, query="100 Market St Harr", country=self.us
            )
            self.assertEqual(
                [(r["label"], r["detail"]) for r in results],
                [
                    ("100 Market Street", "Harrisburg, PA 17101"),
                    ("100 Market Road", "Harrisburg, PA 17102"),
                ],
            )
            results = self._as_public(self.billing)._address_suggest(
                self.answer, query="100 Market Rd", country=self.us
            )
        self.assertEqual(results[0]["label"], "100 Market Road")

    def test_suggestions_short_or_off(self):
        calls, provider = self._provider([HARRISBURG])
        with provider:
            self.assertEqual(
                self._as_public(self.billing)._address_suggest(self.answer, query="10"),
                [],
            )
            self.assertEqual(
                self._as_public(self.registered)._address_suggest(
                    self.answer, query="100 Market"
                ),
                [],
                "Suggestions are opt-in",
            )
        self.assertFalse(calls)

    def test_postcode_lookup(self):
        calls, provider = self._provider(
            [
                feature(
                    type="other",
                    name="15222",
                    city="Pittsburgh",
                    state="Pennsylvania",
                    countrycode="US",
                )
            ]
        )
        with provider:
            (result,) = self._as_public(self.billing)._address_suggest(
                # as a number: the page posts what it likes
                self.answer,
                postcode=15222,
                country=self.us,
            )
        self.assertEqual(calls[0][0], "/structured")
        self.assertEqual(calls[0][1]["postcode"], "15222")
        self.assertEqual(result["city"], "Pittsburgh")
        self.assertEqual(result["state_id"], self.pennsylvania.id)

    def test_cache_and_limits(self):
        calls, provider = self._provider([HARRISBURG])
        billing = self._as_public(self.billing)
        with provider:
            billing._address_suggest(self.answer, query="100 Market", country=self.us)
            billing._address_suggest(self.answer, query="100  Market", country=self.us)
            self.assertEqual(len(calls), 1, "The same search is answered once")
            self.env["ir.config_parameter"].set_str(
                survey_question.PHOTON_URL_PARAM, "https://photon.example.com"
            )
            billing._address_suggest(self.answer, query="100 Market", country=self.us)
            self.assertEqual(len(calls), 2, "Another service is asked again")
            for n in range(survey_question.CALLS_PER_ANSWER + 5):
                billing._address_suggest(
                    self.answer, query=f"{n} Market", country=self.us
                )
        self.assertEqual(
            len(calls),
            survey_question.CALLS_PER_ANSWER,
            "One participant cannot call the provider without limit",
        )

    def test_worker_limit(self):
        allowed = survey_question._call_allowed
        tracked = survey_question._calls_by_answer
        self.assertTrue(allowed("early", 0))
        # Twenty participants, each under their own limit, fill the worker's.
        for n in range(survey_question.CALLS_PER_WORKER):
            self.assertTrue(allowed(f"busy-{n % 20}", 61))
        self.assertFalse(allowed("early", 61), "The worker's limit holds for all")
        self.assertFalse(allowed("newcomer", 61))
        self.assertNotIn("newcomer", tracked, "A refused call is not counted")
        self.assertTrue(allowed("newcomer", 122), "A minute later, calls resume")
        with patch.object(survey_question, "ANSWERS_TRACKED", 5):
            self.assertTrue(allowed("fresh", 200))
        self.assertEqual(
            set(tracked), {"fresh"}, "Participants quiet for a minute are forgotten"
        )

    def test_provider_unavailable(self):
        self.env["ir.config_parameter"].set_str(
            survey_question.PHOTON_URL_PARAM, "https://photon.example.com/"
        )
        with patch(f"{MODULE}.requests.get", side_effect=requests.Timeout) as get:
            results = self._as_public(self.billing)._address_suggest(
                self.answer, query="100 Market", country=self.us
            )
        self.assertEqual(results, [], "The form keeps working")
        self.assertEqual(get.call_args.args[0], "https://photon.example.com/api")
        self.assertEqual(
            get.call_args.kwargs["headers"]["User-Agent"], survey_question.USER_AGENT
        )
        self.assertFalse(survey_question._cache, "A failure is not cached")

    # Results
    # ------------------------------------------------------------------

    def test_statistics(self):
        self._save(self.billing, self.harrisburg)
        lines = self.answer.user_input_line_ids
        data = {
            item["question"]: item
            for item in self.survey.question_ids._prepare_statistics(lines)
        }
        answers = json.loads(data[self.billing]["answers_data"])
        self.assertEqual(
            answers[0][1], "100 Market Street, Harrisburg PA 17101, United States"
        )
        line = self._line(self.billing)
        others = []
        for address in (self.harrisburg, self.harrisburg | {"street2": "Suite 4"}):
            answer = self._as_public(self.survey._create_answer(user=self.public_user))
            answer._save_lines(self._as_public(self.billing), address)
            others.append(answer.user_input_line_ids)
        # The first saved in French: its line of text names the country so.
        self.env.cr.execute(
            "UPDATE survey_user_input_line SET value_address = %s WHERE id = %s",
            ["100 Market Street, Harrisburg PA 17101, États-Unis", others[0].id],
        )
        others[0].invalidate_recordset(["value_address"])
        self.assertEqual(
            self.env["survey.user_input.line"].search(
                line._get_answer_matching_domain()
            ),
            line | others[0],
            "Filtering on an address finds the same address, part for part",
        )

    def test_uninstall_keeps_the_answers_as_text(self):
        self._save(self.billing, self.harrisburg)
        line = self._line(self.billing)
        line._fields["answer_type"].ondelete["address"](line)
        self.assertRecordValues(
            line,
            [
                {
                    "answer_type": "char_box",
                    "value_char_box": "100 Market Street, Harrisburg PA 17101, "
                    "United States",
                }
            ],
        )
        questions = self.survey.question_ids
        questions._fields["question_type"].ondelete["address"](questions)
        self.assertEqual(set(questions.mapped("question_type")), {"char_box"})
