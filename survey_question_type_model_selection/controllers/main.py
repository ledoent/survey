# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from werkzeug.exceptions import NotFound

from odoo import http

from odoo.addons.survey.controllers.main import Survey


class SurveyModelSelection(Survey):
    @http.route(
        "/survey/model_selection/<string:survey_token>/<string:answer_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def survey_model_selection_options(
        self, survey_token, answer_token, question_id, parent_id=None
    ):
        """Records a question offers once the question it depends on is answered.

        Same tokens and checks as submitting the page; the records are those the
        page itself would offer for that answer.
        """
        access_data = self._get_access_data(survey_token, answer_token)
        answer_sudo = access_data["answer_sudo"]
        if access_data["validity_code"] is not True or answer_sudo.state == "done":
            raise NotFound()
        question = answer_sudo.survey_id.question_ids.filtered(
            lambda q: q.id == question_id and q.question_type == "model"
        )
        if not question or not question.question_parent_id:
            raise NotFound()
        # The parent's own parent may be changing on the same page, unsaved: check
        # the parent against its question alone. Saving checks the whole chain.
        parent = question.question_parent_id._model_selection_model()
        if parent_id:
            if not isinstance(parent_id, int):
                raise NotFound()
            parent = question.question_parent_id._model_selection_records(
                answer_sudo, domain=[("id", "=", parent_id)], limit=1, with_parent=False
            )
            if not parent:
                raise NotFound()
        records = question._model_selection_records(answer_sudo, parent=parent)
        return [
            {"id": record.id, "name": question._model_selection_label(record)}
            for record in records
        ]
