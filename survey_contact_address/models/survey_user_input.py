# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

ADDRESS_FIELD = "contact_address"


class SurveyUserInput(models.Model):
    _inherit = "survey.user_input"

    def _prepare_partner_vals(self, elegible_inputs):
        """Write an address answer to the contact's address fields."""
        addresses = elegible_inputs.filtered(
            lambda line: (
                line.answer_type == "address"
                and line.question_id.res_partner_field.name == ADDRESS_FIELD
            )
        )
        vals = super()._prepare_partner_vals(elegible_inputs - addresses)
        for line in addresses:
            vals.update(self._address_partner_vals(line))
        return vals

    def _address_partner_vals(self, line):
        """The contact's address fields from an address answer."""
        return {
            "street": line.value_address_street or False,
            "street2": line.value_address_street2 or False,
            "city": line.value_address_city or False,
            "zip": line.value_address_zip or False,
            "state_id": line.value_address_state_id.id,
            "country_id": line.value_address_country_id.id,
        }

    def _prefill_value(self, question, partner):
        """The contact's address, as the address question posts it."""
        if (
            question.question_type != "address"
            or question.res_partner_field.name != ADDRESS_FIELD
        ):
            return super()._prefill_value(question, partner)
        if not (partner.street or partner.city):
            return False
        value = {
            "street": partner.street or "",
            "street2": partner.street2 or "",
            "city": partner.city or "",
            "zip": partner.zip or "",
            "state_id": partner.state_id.id,
            "country_id": partner.country_id.id,
        }
        # An address that can copy another one filled in from the same
        # contact field starts as a copy, its "Same as" box ticked.
        if question.address_same_as_id.res_partner_field == question.res_partner_field:
            value["same_as"] = True
        return value

    def _prefill_answer(self, question, value):
        if question.question_type == "address" and isinstance(value, dict):
            return value
        return super()._prefill_answer(question, value)
