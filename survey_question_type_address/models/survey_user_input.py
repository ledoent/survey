# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.exceptions import UserError


class SurveyUserInput(models.Model):
    _inherit = "survey.user_input"

    def _save_lines(self, question, answer, comment=None, overwrite_existing=True):
        if question.question_type != "address":
            return super()._save_lines(
                question, answer, comment=comment, overwrite_existing=overwrite_existing
            )
        old_answers = self.env["survey.user_input.line"].search(
            [("user_input_id", "=", self.id), ("question_id", "=", question.id)]
        )
        if old_answers and not overwrite_existing:
            raise UserError(self.env._("This answer cannot be overwritten."))
        value = question._address_parse(answer)
        if value["same_as"]:
            # Questions are saved in order, so the address copied is saved. A
            # copy is that address as it is now, or nothing.
            source = self.env["survey.user_input.line"].search(
                [
                    ("user_input_id", "=", self.id),
                    ("question_id", "=", question.address_same_as_id.id),
                    ("skipped", "=", False),
                ],
                limit=1,
            )
            value = (
                source._address_value() | {"same_as": True}
                if source
                else question._address_parse({})
            )
        vals = self._address_line_values(question, value)
        if old_answers:
            old_answers.write(vals)
            return old_answers
        return self.env["survey.user_input.line"].create(vals)

    def _address_line_values(self, question, value):
        self.ensure_one()
        vals = {"user_input_id": self.id, "question_id": question.id}
        empty = question._address_is_empty(value)
        vals.update(
            skipped=empty,
            answer_type=False if empty else "address",
            value_address_street=not empty and value["street"] or False,
            value_address_street2=not empty and value["street2"] or False,
            value_address_city=not empty and value["city"] or False,
            value_address_zip=not empty and value["zip"] or False,
            value_address_state_id=not empty and value["state_id"].id,
            value_address_country_id=not empty and value["country_id"].id,
            value_address_same_as=not empty and value["same_as"],
        )
        return vals
