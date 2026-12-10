# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from collections import defaultdict

from odoo import api, fields, models

from .survey_question import DEFAULT_ADDRESS_FORMAT


class SurveyUserInputLine(models.Model):
    _inherit = "survey.user_input.line"

    answer_type = fields.Selection(
        selection_add=[("address", "Address")], ondelete={"address": "cascade"}
    )
    value_address = fields.Char(
        string="Address answer",
        compute="_compute_value_address",
        store=True,
        precompute=True,
        help="The address on one line, as the country writes it.",
    )
    value_address_street = fields.Char(string="Street")
    value_address_street2 = fields.Char(string="Street 2")
    value_address_city = fields.Char(string="City")
    value_address_zip = fields.Char(string="ZIP")
    value_address_state_id = fields.Many2one(
        string="State", comodel_name="res.country.state", ondelete="restrict"
    )
    value_address_country_id = fields.Many2one(
        string="Country", comodel_name="res.country", ondelete="restrict"
    )
    value_address_same_as = fields.Boolean(
        string="Same as another address",
        help="The participant ticked “Same as …”: the address is a copy.",
    )

    @api.depends(
        "answer_type",
        "value_address_street",
        "value_address_street2",
        "value_address_city",
        "value_address_zip",
        "value_address_state_id",
        "value_address_country_id",
    )
    def _compute_value_address(self):
        for line in self:
            line.value_address = (
                ", ".join(line._address_lines())
                if line.answer_type == "address"
                else False
            )

    @api.depends("value_address")
    def _compute_display_name(self):
        res = super()._compute_display_name()
        for line in self.filtered(lambda line: line.answer_type == "address"):
            line.display_name = line.value_address or self.env._("Skipped")
        return res

    def _address_value(self):
        """The answer's parts, as ``survey.question._address_parse`` gives them."""
        self.ensure_one()
        return {
            "street": self.value_address_street or "",
            "street2": self.value_address_street2 or "",
            "city": self.value_address_city or "",
            "zip": self.value_address_zip or "",
            "state_id": self.value_address_state_id,
            "country_id": self.value_address_country_id,
            "same_as": self.value_address_same_as,
        }

    def _address_payload(self):
        """The answer's parts, as the survey page posts them."""
        value = self._address_value()
        return value | {
            "state_id": value["state_id"].id,
            "country_id": value["country_id"].id,
        }

    def _address_lines(self):
        """The address, line by line, in its country's format."""
        self.ensure_one()
        country = self.value_address_country_id
        state = self.value_address_state_id
        values = defaultdict(
            str,
            street=self.value_address_street or "",
            street2=self.value_address_street2 or "",
            city=self.value_address_city or "",
            zip=self.value_address_zip or "",
            state_code=state.code or "",
            state_name=state.name or "",
            country_code=country.code or "",
            country_name=country.name or "",
        )
        text = (country.address_format or DEFAULT_ADDRESS_FORMAT) % values
        lines = (" ".join(line.split()).strip(" ,") for line in text.split("\n"))
        return [line for line in lines if line]

    def _get_answer_value(self):
        if self.answer_type == "address":
            return self.value_address
        return super()._get_answer_value()

    def _get_answer_matching_domain(self):
        if self.answer_type == "address":
            return [
                "&",
                ("question_id", "=", self.question_id.id),
                ("value_address", "=", self.value_address),
            ]
        return super()._get_answer_matching_domain()
