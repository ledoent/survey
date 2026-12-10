# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class SurveySurvey(models.Model):
    _inherit = "survey.survey"

    def copy(self, default=None):
        """Point a copied address at the copy of the address it can copy.

        Questions are matched in order, as core does for conditional questions.
        """
        new_surveys = super().copy(default)
        if default and "question_ids" in default:
            return new_surveys
        for old_survey, new_survey in zip(self, new_surveys, strict=True):
            questions_map = dict(
                zip(
                    old_survey.question_ids.sorted(),
                    new_survey.question_ids.sorted(),
                    strict=False,
                )
            )
            for old, new in questions_map.items():
                if old.address_same_as_id in questions_map:
                    new.address_same_as_id = questions_map[old.address_same_as_id]
        return new_surveys
