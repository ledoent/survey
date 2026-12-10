# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class SurveySurvey(models.Model):
    _inherit = "survey.survey"

    def copy(self, default=None):
        """Point a copied question at the copy of the question it depends on.

        Questions are matched in order, as core does for conditional questions.
        """
        new_surveys = super().copy(default)
        if default and "question_ids" in default:
            return new_surveys
        for old_survey, new_survey in zip(self, new_surveys, strict=True):
            old_questions = old_survey.question_ids.sorted()
            new_questions = new_survey.question_ids.sorted()
            questions_map = dict(zip(old_questions, new_questions, strict=False))
            for old, new in questions_map.items():
                if old.question_parent_id:
                    new.write(
                        {
                            "question_parent_id": questions_map[
                                old.question_parent_id
                            ].id,
                            "question_parent_field_id": old.question_parent_field_id.id,
                        }
                    )
        return new_surveys
