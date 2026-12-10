# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

from .survey_question import ADDRESS_FIELD

# The contact's address fields, named as the address question names its parts.
PARTS = ("street", "street2", "city", "zip", "state_id", "country_id")


class SurveyUserInput(models.Model):
    _inherit = "survey.user_input"

    def _prepare_partner_vals(self, elegible_inputs):
        """Write an address answer to the contact's address fields.

        As for any other field, a later answer filling the same contact
        replaces an earlier one. A contact opened by a node gets the type
        "Other Address" unless the node sets one: as a "Contact" it would share
        its parent's address, and Odoo would copy its own address to a parent
        that has none.
        """
        addresses = elegible_inputs.filtered(
            lambda line: (
                line.answer_type == "address"
                and line.question_id.res_partner_field.name == ADDRESS_FIELD
            )
        )
        vals = super()._prepare_partner_vals(elegible_inputs - addresses)
        for line in addresses:
            vals.update(self._address_partner_vals(line))
        if addresses.question_id.survey_question_node_id:
            vals.setdefault("type", "other")
        return vals

    def _address_partner_vals(self, line):
        """The contact's address fields from an address answer."""
        vals = {}
        for part in PARTS:
            value = line[f"value_address_{part}"]
            vals[part] = value.id if part.endswith("_id") else value or False
        return vals

    def _prefill_value(self, question, partner):
        """The contact's address, as the address question posts it.

        Nothing when the contact has no address, or one the question cannot
        take: an address abroad when the question keeps its own country. A
        state of another country is left out.
        """
        if (
            question.question_type != "address"
            or question.res_partner_field.name != ADDRESS_FIELD
        ):
            return super()._prefill_value(question, partner)
        country = partner.country_id or partner.state_id.country_id
        if not question.address_show_country:
            fixed = question._address_fixed_country()
            if country and country != fixed:
                return False
            country = fixed
        value = {part: partner[part] or "" for part in PARTS[:4]}
        value["country_id"] = country.id
        value["state_id"] = (
            partner.state_id.id if partner.state_id.country_id == country else False
        )
        if question._address_is_empty(question._address_parse(value)):
            return False
        # An address copying another one this contact fills in starts as a
        # copy, its "Same as" box ticked.
        source = question.address_same_as_id
        if (
            source.res_partner_field == question.res_partner_field
            and source in self._prefill_questions()
        ):
            value["same_as"] = True
        return value

    def _prefill_answer(self, question, value):
        if question.question_type == "address" and isinstance(value, dict):
            return value
        return super()._prefill_answer(question, value)
