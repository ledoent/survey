# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSurveyContactAddress(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.us = cls.env.ref("base.us")
        cls.ca = cls.env.ref("base.ca")
        cls.pennsylvania = cls.env.ref("base.state_us_39")
        cls.ontario = cls.env.ref("base.state_ca_on")
        cls.survey = cls.env["survey.survey"].create(
            {
                "title": "Credit application",
                "access_mode": "public",
                "generate_contact": True,
                "prefill_from_contact": True,
            }
        )
        cls.q_company = cls._question("Company name", 0, "name", "char_box")
        cls.q_billing = cls._question(
            "Billing address", 1, "contact_address", node=cls.q_company
        )
        cls.q_registered = cls._question(
            "Registered address",
            2,
            "contact_address",
            node=cls.q_company,
            address_same_as_id=cls.q_billing.id,
        )
        cls.q_reference = cls._question(
            "Trade reference",
            3,
            "name",
            "char_box",
            node=cls.q_company,
            res_partner_type="other",
        )
        cls.q_reference_address = cls._question(
            "Trade reference address", 4, "contact_address", node=cls.q_reference
        )
        cls.harrisburg = {
            "street": "100 Market Street",
            "street2": "Suite 4",
            "city": "Harrisburg",
            "state_id": cls.pennsylvania.id,
            "zip": "17101",
            "country_id": cls.us.id,
        }
        cls.toronto = {
            "street": "1 Front Street West",
            "city": "Toronto",
            "state_id": cls.ontario.id,
            "zip": "M5J 2X5",
            "country_id": cls.ca.id,
        }

    @classmethod
    def _question(
        cls, title, sequence, field, question_type="address", node=None, **vals
    ):
        return cls.env["survey.question"].create(
            {
                "survey_id": cls.survey.id,
                "title": title,
                "sequence": sequence,
                "question_type": question_type,
                "address_country_id": cls.us.id,
                "res_partner_field": cls.env["ir.model.fields"]
                ._get("res.partner", field)
                .id,
                "survey_question_node_id": node and node.id,
                **vals,
            }
        )

    def _submit(self, answers):
        user_input = self.survey._create_answer(user=self.env.ref("base.public_user"))
        for question, answer in answers.items():
            user_input._save_lines(question, answer)
        user_input._mark_done()
        return user_input

    def test_address_field_offered(self):
        domain = self.q_billing.allowed_partner_field_domain
        self.assertEqual(
            self.env["ir.model.fields"].search(domain).mapped("name"),
            ["contact_address"],
        )
        self.assertNotIn(
            "contact_address",
            self.env["ir.model.fields"]
            .search(self.q_company.allowed_partner_field_domain)
            .mapped("name"),
        )

    def test_generated_contacts_get_the_address(self):
        user_input = self._submit(
            {
                self.q_company: "Acme Tools",
                self.q_billing: self.harrisburg,
                self.q_registered: {"same_as": True},
                self.q_reference: "North Supply",
                self.q_reference_address: self.toronto,
            }
        )
        company = user_input.partner_id
        self.assertEqual(company.name, "Acme Tools")
        self.assertRecordValues(
            company,
            [
                {
                    "street": "100 Market Street",
                    "street2": "Suite 4",
                    "city": "Harrisburg",
                    "zip": "17101",
                    "state_id": self.pennsylvania.id,
                    "country_id": self.us.id,
                }
            ],
        )
        reference = company.child_ids
        self.assertEqual(reference.name, "North Supply")
        self.assertRecordValues(
            reference,
            [
                {
                    "type": "other",
                    "street": "1 Front Street West",
                    "street2": False,
                    "city": "Toronto",
                    "zip": "M5J 2X5",
                    "state_id": self.ontario.id,
                    "country_id": self.ca.id,
                }
            ],
        )

    def test_same_as_reaches_the_contact(self):
        """Only the copy is linked to the contact: its address is the copy's."""
        self.q_billing.res_partner_field = False
        user_input = self._submit(
            {
                self.q_company: "Acme Tools",
                self.q_billing: self.harrisburg,
                self.q_registered: {"same_as": True},
            }
        )
        self.assertEqual(user_input.partner_id.city, "Harrisburg")
        self.assertEqual(user_input.partner_id.state_id, self.pennsylvania)

    def test_node_contact_keeps_its_own_address(self):
        """A node without a contact type opens an "Other Address": as a
        "Contact", Odoo would copy its address to the applicant's company."""
        self.q_reference.res_partner_type = False
        user_input = self._submit(
            {
                self.q_company: "Acme Tools",
                self.q_reference: "North Supply",
                self.q_reference_address: self.toronto,
            }
        )
        company = user_input.partner_id
        self.assertFalse(company.city)
        self.assertRecordValues(
            company.child_ids, [{"type": "other", "city": "Toronto"}]
        )

    def test_address_question_fills_only_the_complete_address(self):
        with self.assertRaises(ValidationError):
            self.q_billing.res_partner_field = self.env["ir.model.fields"]._get(
                "res.partner", "street"
            )

    def _prefill_survey(self, **vals):
        """A survey about the participant's own contact: no nodes."""
        survey = self.env["survey.survey"].create(
            {"title": "Your details", "prefill_from_contact": True}
        )
        field = self.env["ir.model.fields"]._get("res.partner", "contact_address")
        billing, registered = self.env["survey.question"].create(
            [
                {
                    "survey_id": survey.id,
                    "title": title,
                    "sequence": sequence,
                    "question_type": "address",
                    "res_partner_field": field.id,
                    **vals,
                }
                for sequence, title in enumerate(["Billing", "Registered"])
            ]
        )
        registered.address_same_as_id = billing
        return survey, billing, registered

    def _prefilled(self, survey, **partner_vals):
        partner = self.env["res.partner"].create(
            {"name": "Pat Example", "email": "pat@example.com", **partner_vals}
        )
        return survey._create_answer(partner=partner).user_input_line_ids.grouped(
            "question_id"
        )

    def test_prefilled_from_the_contact(self):
        survey, billing, registered = self._prefill_survey()
        lines = self._prefilled(survey, **self.harrisburg)
        self.assertEqual(
            lines[billing].value_address,
            "100 Market Street, Suite 4, Harrisburg PA 17101, United States",
        )
        self.assertTrue(
            lines[registered].value_address_same_as,
            "An address that can copy the billing address starts as a copy",
        )
        self.assertEqual(lines[registered].value_address, lines[billing].value_address)

    def test_contact_without_address(self):
        survey = self._prefill_survey()[0]
        partner = self.env["res.partner"].create(
            {"name": "Pat Example", "country_id": self.us.id}
        )
        self.assertFalse(survey._create_answer(partner=partner).user_input_line_ids)

    def test_prefill_leaves_out_what_the_question_cannot_take(self):
        # A US-only question and a contact in Canada: nothing, and no error.
        survey = self._prefill_survey(
            address_show_country=False, address_country_id=self.us.id
        )[0]
        self.assertFalse(self._prefilled(survey, **self.toronto))
        # A state of another country is dropped, the rest kept.
        survey = self._prefill_survey()[0]
        lines = self._prefilled(
            survey, **dict(self.harrisburg, state_id=self.ontario.id)
        )
        billing = lines[survey.question_ids[0]]
        self.assertEqual(billing.value_address_city, "Harrisburg")
        self.assertFalse(billing.value_address_state_id)

    def test_prefill_copies_only_a_prefilled_address(self):
        """A "Same as" whose source is someone else's address, in a node, is
        not ticked: the source is not filled in from this contact."""
        survey, billing, registered = self._prefill_survey()
        node = self.env["survey.question"].create(
            {
                "survey_id": survey.id,
                "title": "Bank",
                "sequence": -1,
                "question_type": "char_box",
                "res_partner_field": self.env["ir.model.fields"]
                ._get("res.partner", "name")
                .id,
            }
        )
        billing.write({"survey_question_node_id": node.id, "sequence": 0})
        lines = self._prefilled(survey, **self.harrisburg)
        self.assertFalse(lines[registered].value_address_same_as)
        self.assertEqual(lines[registered].value_address_city, "Harrisburg")
