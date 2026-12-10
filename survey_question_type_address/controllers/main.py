# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request

from odoo.addons.survey.controllers import main


class Survey(main.Survey):
    def _address_access(self, survey_token, answer_token, question_id):
        """The participant's answer and address question, or NotFound.

        Only a participant with a survey in progress may use these routes, and
        only for an address question of that survey: they are not an open proxy
        to the address provider.
        """
        access_data = self._get_access_data(survey_token, answer_token)
        answer_sudo = access_data["answer_sudo"]
        if access_data["validity_code"] is not True or answer_sudo.state == "done":
            raise NotFound()
        question = answer_sudo.survey_id.question_ids.filtered(
            lambda q: q.id == question_id and q.question_type == "address"
        )
        if not question:
            raise NotFound()
        return answer_sudo, question

    def _address_country(self, question, country_id):
        if not question.address_show_country:
            return question._address_fixed_country()
        return (
            request.env["res.country"]
            .sudo()
            .browse(question._address_int(country_id))
            .exists()
        )

    @http.route(
        "/survey/address/country/<string:survey_token>/<string:answer_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def survey_address_country(
        self, survey_token, answer_token, question_id, country_id
    ):
        """How the question asks for an address in another country."""
        _answer_sudo, question = self._address_access(
            survey_token, answer_token, question_id
        )
        return question._address_layout(self._address_country(question, country_id))

    @http.route(
        "/survey/address/suggest/<string:survey_token>/<string:answer_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def survey_address_suggest(
        self,
        survey_token,
        answer_token,
        question_id,
        country_id=None,
        query=None,
        postcode=None,
    ):
        """Addresses matching what the participant typed in the street, or the
        city and state of a postal code."""
        answer_sudo, question = self._address_access(
            survey_token, answer_token, question_id
        )
        return question._address_suggest(
            answer_sudo,
            query=query,
            country=self._address_country(question, country_id),
            postcode=postcode,
        )
