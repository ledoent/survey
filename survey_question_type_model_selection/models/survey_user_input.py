# Copyright 2025 Tecnativa - Eduardo Ezerouali
# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class SurveyUserInput(models.Model):
    _inherit = "survey.user_input"

    def _save_lines(self, question, answer, comment=None, overwrite_existing=True):
        if question.question_type != "model":
            return super()._save_lines(
                question, answer, comment=comment, overwrite_existing=overwrite_existing
            )
        # Only a record the question offers this participant is saved: the page
        # posts an id, and anyone can post any id.
        record = question._model_selection_check(self, answer)
        old_answers = self.env["survey.user_input.line"].search(
            [
                ("user_input_id", "=", self.id),
                ("question_id", "=", question.id),
            ]
        )
        value = f"{record._name},{record.id}" if record else False
        return self._save_line_simple_answer(question, old_answers, value)

    def _get_line_answer_values(self, question, answer, answer_type):
        res = super()._get_line_answer_values(question, answer, answer_type)
        if answer_type == "model":
            res["value_model"] = answer
        return res
