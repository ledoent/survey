# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import json
import logging
import re
import threading
import time
import unicodedata
from collections import OrderedDict, deque

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)

PHOTON_URL = "https://photon.komoot.io"
PHOTON_URL_PARAM = "survey_question_type_address.photon_url"
# The public instance often takes 2 to 5 seconds; the page drops a stale reply.
PHOTON_TIMEOUT = 8
# Deliberately generic: nothing about the database, its company or its visitors.
USER_AGENT = "Odoo-survey_question_type_address"

DEFAULT_ADDRESS_FORMAT = (
    "%(street)s\n%(street2)s\n%(city)s %(state_code)s %(zip)s\n%(country_name)s"
)
TEXT_PARTS = ("street", "street2", "city", "zip")
AUTOCOMPLETE = {
    "country_id": "country",
    "street": "address-line1",
    "street2": "address-line2",
    "city": "address-level2",
    "state_id": "address-level1",
    "zip": "postal-code",
}
# Countries where the house number comes before the street name.
NUMBER_FIRST = frozenset(
    {"AU", "CA", "FR", "GB", "IE", "IL", "IN", "LU", "MY", "NZ", "PH", "SG", "US", "ZA"}
)

SUGGEST_MIN_LENGTH = 3
SUGGEST_LIMIT = 5
# Street words written short, which the start of the full word does not match.
ABBREVIATIONS = {
    "apt": "apartment",
    "blvd": "boulevard",
    "cir": "circle",
    "ct": "court",
    "ft": "fort",
    "hwy": "highway",
    "ln": "lane",
    "mt": "mount",
    "ne": "northeast",
    "nw": "northwest",
    "pkwy": "parkway",
    "pl": "place",
    "rd": "road",
    "se": "southeast",
    "sq": "square",
    "ste": "suite",
    "sw": "southwest",
    "ter": "terrace",
    "trl": "trail",
}

# Suggestions: a small in-process cache, and limits on calls to the provider.
# Both are per worker; the public Photon instance asks for fair use.
CACHE_SIZE = 512
CACHE_TTL = 24 * 3600
CALLS_PER_ANSWER = 30  # a minute, for one participant
CALLS_PER_WORKER = 300  # a minute, for everyone this worker serves
ANSWERS_TRACKED = 4096
_lock = threading.Lock()
_cache = OrderedDict()
_calls_by_answer = {}
_calls = deque()


def _call_allowed(key, now):
    """Count a call to the provider for answer ``key``, unless over a limit."""
    since = now - 60
    with _lock:
        answer_calls = _calls_by_answer.get(key) or deque()
        for calls in (_calls, answer_calls):
            while calls and calls[0] <= since:
                calls.popleft()
        if len(_calls) >= CALLS_PER_WORKER or len(answer_calls) >= CALLS_PER_ANSWER:
            return False
        if key not in _calls_by_answer and len(_calls_by_answer) >= ANSWERS_TRACKED:
            # The worker limit keeps the active ones well under this.
            for token in [
                t for t, c in _calls_by_answer.items() if not c or c[-1] <= since
            ]:
                del _calls_by_answer[token]
        answer_calls.append(now)
        _calls.append(now)
        _calls_by_answer[key] = answer_calls
        return True


def _words(text):
    """The words of a text, lowercase and without accents."""
    text = unicodedata.normalize("NFKD", text or "").casefold()
    return re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c)))


class SurveyQuestion(models.Model):
    _inherit = "survey.question"

    question_type = fields.Selection(
        selection_add=[("address", "Address")],
        # Uninstalled, an address question asks for a line of text.
        ondelete={
            "address": lambda questions: questions.write({"question_type": "char_box"})
        },
    )
    address_country_id = fields.Many2one(
        string="Default country",
        comodel_name="res.country",
        default=lambda self: self.env.company.country_id,
        help="The country an unanswered address starts in. When the country is "
        "not asked for, every address is in this country.",
    )
    address_show_country = fields.Boolean(string="Ask for the country", default=True)
    address_country_from_location = fields.Boolean(
        string="Country from the participant's location",
        help="Start in the participant's country, from their IP address. Needs a "
        "GeoIP database on the server; otherwise the default country applies.",
    )
    address_same_as_id = fields.Many2one(
        string="Same as",
        comodel_name="survey.question",
        domain="[('survey_id', '=', survey_id), ('question_type', '=', 'address'), "
        "('id', '!=', id)]",
        ondelete="set null",
        copy=False,
        help="An earlier address question. The participant can tick “Same as …” "
        "instead of typing this address again; it starts ticked.",
    )
    address_suggest = fields.Boolean(
        string="Suggest addresses",
        help="Suggest matching addresses as the participant types the street, "
        "and fill the city and state from the postal code. What they type is sent "
        "to the address search service: by default the public Photon service, "
        "built on OpenStreetMap data.",
    )
    address_autofill = fields.Selection(
        string="Browser autofill",
        selection=[
            ("billing", "The participant's billing address"),
            ("shipping", "The participant's shipping address"),
            ("other", "Another address"),
        ],
        default="other",
        help="Browsers offer the participant's saved addresses for their own "
        "billing or shipping address. Leave another party's address, such as a "
        "bank's or a reference's, as another address.",
    )

    @api.constrains("address_same_as_id", "question_type", "survey_id", "sequence")
    def _check_address_same_as(self):
        dependents = self.search([("address_same_as_id", "in", self.ids)])
        for question in (self | dependents).filtered(
            lambda q: q.address_same_as_id and q.question_type == "address"
        ):
            source = question.address_same_as_id
            if (
                source.question_type != "address"
                or source.survey_id != question.survey_id
            ):
                raise ValidationError(
                    self.env._(
                        '"%(question)s" can only be the same as an address question '
                        "of the same survey.",
                        question=question.title,
                    )
                )
            order = question.survey_id.question_ids.sorted().ids
            if order.index(source.id) >= order.index(question.id):
                raise ValidationError(
                    self.env._(
                        '"%(question)s" must come after "%(copied)s", the address '
                        "it can copy.",
                        question=question.title,
                        copied=source.title,
                    )
                )

    # Countries and their address layout
    # ------------------------------------------------------------------

    def _address_fixed_country(self):
        """The configured country: the default, and the only one when not asked."""
        self.ensure_one()
        return (self.address_country_id or self.env.company.country_id).sudo()

    def _address_default_country(self):
        """The country an unanswered address starts in."""
        self.ensure_one()
        if self.address_show_country and self.address_country_from_location:
            geoip = self._address_geoip()
            code = geoip and geoip.country_code
            located = code and self.env["res.country"].sudo().search(
                [("code", "=", code)], limit=1
            )
            if located:
                return located
        return self._address_fixed_country()

    @api.model
    def _address_geoip(self):
        """The visitor's GeoIP record (``odoo.http.geoip.GeoIP``), or None."""
        return request.geoip if request else None

    @api.model
    def _address_layout(self, country):
        """How an address in ``country`` is asked for.

        :returns: a dict with

            - ``locality``: the parts on the city row, in the country's order;
            - ``labels``: the label of each part;
            - ``required``: the parts an answered address needs;
            - ``states``: ``[(id, name)]`` of the country's states;
            - ``zip_pattern``: a regular expression postal codes match, or False.
        """
        country = country.sudo()
        address_format = country.address_format or DEFAULT_ADDRESS_FORMAT
        locality = []
        for name in re.findall(r"\((.+?)\)", address_format):
            part = {"state_code": "state_id", "state_name": "state_id"}.get(name, name)
            if part in ("city", "state_id", "zip") and part not in locality:
                locality.append(part)
        if "city" not in locality:
            locality.insert(0, "city")
        # A state the country's format leaves out is only asked when required:
        # German addresses, for one, never carry their state.
        if country.state_required and country.state_ids and "state_id" not in locality:
            locality.append("state_id")
        if not country.state_ids and "state_id" in locality:
            locality.remove("state_id")
        zip_applicability = country.zip_applicability if country else "optional"
        if zip_applicability == "not_applicable" and "zip" in locality:
            locality.remove("zip")
        elif zip_applicability == "required" and "zip" not in locality:
            locality.append("zip")
        required = ["street", "city"]
        if "state_id" in locality and country.state_required:
            required.append("state_id")
        if "zip" in locality and zip_applicability == "required":
            required.append("zip")
        states = country.state_ids.sorted(lambda state: state.name)
        return {
            "locality": locality,
            "labels": self._address_labels(country),
            "required": required,
            "states": [(state.id, state.name) for state in states],
            "zip_pattern": self._address_zip_pattern(country) or False,
        }

    @api.model
    def _address_labels(self, country):
        """The label of each part of an address in ``country``."""
        code = country.code
        if code in ("AR", "CA", "CN", "ES", "IT", "NL", "PH", "TR"):
            state = self.env._("Province")
        elif code in ("GB", "IE"):
            state = self.env._("County")
        elif code == "JP":
            state = self.env._("Prefecture")
        elif code == "AE":
            state = self.env._("Emirate")
        elif code in ("CL", "FR", "PE"):
            state = self.env._("Region")
        else:
            state = self.env._("State")
        if code == "US":
            postal_code = self.env._("ZIP code")
        elif code in ("AU", "GB", "NZ"):
            postal_code = self.env._("Postcode")
        elif code == "IE":
            postal_code = self.env._("Eircode")
        elif code == "IN":
            postal_code = self.env._("PIN code")
        else:
            postal_code = self.env._("Postal code")
        return {
            "country_id": self.env._("Country/Region"),
            "street": self.env._("Address"),
            "street2": self.env._("Apartment, suite, etc."),
            "city": self.env._("City"),
            "state_id": state,
            "zip": postal_code,
        }

    @api.model
    def _address_zip_pattern(self, country):
        """A regular expression the postal codes of ``country`` match, if known."""
        return {
            "US": r"^\d{5}(-\d{4})?$",
            "CA": r"^[A-Za-z]\d[A-Za-z][ -]?\d[A-Za-z]\d$",
        }.get(country.code)

    # Answers
    # ------------------------------------------------------------------

    @api.model
    def _address_int(self, value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def _address_parse(self, answer):
        """The address an answer posted for this question gives.

        :param answer: a dict of the parts: ``street``, ``street2``, ``city``,
            ``zip``, ``state_id``, ``country_id`` and ``same_as``.
        :returns: a dict of the same parts, with records for the state and the
            country; missing parts are empty.
        :raises ValidationError: for a state that is not in the country.
        """
        self.ensure_one()
        if not isinstance(answer, dict):
            answer = {}
        value = {
            part: " ".join(str(answer.get(part) or "").split()) for part in TEXT_PARTS
        }
        same_as = bool(self.address_same_as_id and answer.get("same_as"))
        if self.address_show_country:
            country_id = self._address_int(answer.get("country_id"))
            country = self.env["res.country"].sudo().browse(country_id).exists()
        else:
            country = self._address_fixed_country()
        state_id = self._address_int(answer.get("state_id"))
        state = self.env["res.country.state"].sudo().browse(state_id).exists()
        if state and state.country_id != country:
            if not same_as:
                raise ValidationError(
                    self.env._("Choose a state or province of the chosen country.")
                )
            # A copy, of an address in another country: it is checked on the
            # question it copies, and saved as that answer is.
            state = state.browse()
        value.update(state_id=state, country_id=country, same_as=same_as)
        return value

    @api.model
    def _address_is_empty(self, value):
        """Whether a parsed address says nothing: a country alone is no answer."""
        return not any(value[part] for part in (*TEXT_PARTS, "state_id"))

    def validate_question(self, answer, comment=None):
        if self.question_type != "address":
            return super().validate_question(answer, comment=comment)
        self.ensure_one()
        try:
            value = self._address_parse(answer)
        except ValidationError as error:
            return {self.id: error.args[0]}
        if self._address_is_empty(value):
            if self.constr_mandatory and not self.survey_id.users_can_go_back:
                if value["same_as"]:
                    return {
                        self.id: self.env._(
                            'Fill in "%(question)s" first: this address copies it.',
                            question=self.address_same_as_id.title,
                        )
                    }
                return {
                    self.id: self.constr_error_msg
                    or self.env._("This question requires an answer.")
                }
            return {}
        if value["same_as"]:
            # The address copied is checked on its own question.
            return {}
        return self._address_errors(value)

    def _address_errors(self, value):
        """``{question id: error}`` for an incomplete or invalid address."""
        self.ensure_one()
        layout = self._address_layout(value["country_id"])
        labels = layout["labels"]
        missing = []
        if self.address_show_country and not value["country_id"]:
            missing.append(labels["country_id"])
        missing += [
            labels[part]
            for part in ("street", *layout["locality"])
            if part in layout["required"] and not value[part]
        ]
        if missing:
            return {
                self.id: self.env._(
                    "Please fill in: %(parts)s", parts=", ".join(missing)
                )
            }
        pattern = layout["zip_pattern"]
        if value["zip"] and pattern and not re.match(pattern, value["zip"]):
            return {self.id: self.env._("%(label)s is not valid.", label=labels["zip"])}
        return {}

    # Rendering
    # ------------------------------------------------------------------

    def _address_render_values(self, user_input, answer_lines):
        """What the survey page needs to render this question."""
        self.ensure_one()
        line = answer_lines.filtered(lambda line: not line.skipped)[:1]
        if line:
            value = line._address_value()
            country = value["country_id"]
            same_as_checked = value["same_as"]
        else:
            value = dict.fromkeys(TEXT_PARTS, "")
            country = self._address_default_country()
            # A first visit starts ticked; an address skipped before does not.
            same_as_checked = not answer_lines
        if not self.address_show_country or not country:
            country = self._address_fixed_country()
        source_line = user_input.user_input_line_ids.filtered(
            lambda line: (
                line.question_id == self.address_same_as_id and not line.skipped
            )
        )[:1]
        same_as = self._address_copyable(user_input, source_line)
        source_value = source_line and json.dumps(source_line._address_payload())
        section = f"section-q{self.id}"
        if self.address_autofill in ("billing", "shipping"):
            section = f"{section} {self.address_autofill}"
        return {
            "value": value,
            "state": line.value_address_state_id,
            "country": country,
            "countries": (
                # Every country, about 250: offering them all is the point.
                self.env["res.country"].sudo().search([], limit=None)
                if self.address_show_country
                else self.env["res.country"]
            ),
            "layout": self._address_layout(country),
            "same_as": same_as,
            "same_as_checked": bool(same_as and same_as_checked),
            "same_as_value": source_value or None,
            "autocomplete": {
                part: f"{section} {token}" for part, token in AUTOCOMPLETE.items()
            },
            "dom_id": f"o_survey_address_{self.id}",
            # The page asks for suggestions from this many characters.
            "suggest_min_length": SUGGEST_MIN_LENGTH if self.address_suggest else None,
        }

    def _address_copyable(self, user_input, source_line):
        """The address question this one may offer to copy, if any.

        "Same as" is offered when there is something to copy: the address
        already saved, or one the participant fills in on the same page.
        """
        self.ensure_one()
        source = self.address_same_as_id
        if not source or source_line:
            return source
        drawn = user_input.predefined_question_ids
        layout = self.survey_id.questions_layout
        if (not drawn or source in drawn) and (
            layout == "one_page"
            or (layout == "page_per_section" and source.page_id == self.page_id)
        ):
            return source
        return source.browse()

    # Suggestions
    # ------------------------------------------------------------------

    def _address_suggest(self, user_input, query=None, country=None, postcode=None):
        """Addresses matching what the participant typed.

        :param query: the start of a street address.
        :param postcode: a postal code, to look up its city and state instead.
        :returns: a list of dicts with the parts of each address and a ``label``
            and ``detail`` to show it; empty when the provider cannot answer.
        """
        self.ensure_one()
        if not self.address_suggest:
            return []
        country = (country or self.env["res.country"]).sudo()
        if postcode:
            path = "/structured"
            params = {"postcode": " ".join(str(postcode).split())[:20], "limit": 1}
        else:
            query = " ".join(str(query or "").split())[:200]
            if len(query) < SUGGEST_MIN_LENGTH:
                return []
            path = "/api"
            params = {"q": query, "layer": ["house", "street"], "limit": 10}
        if country:
            params["countrycode"] = country.code
        params["lang"] = self._address_provider_lang()
        results, seen = [], set()
        for feature in self._address_provider_features(path, params, user_input):
            value = self._address_from_feature(
                feature, country, query=query, postcode=bool(postcode)
            )
            key = value and (value["street"], value["city"], value["zip"])
            if not value or key in seen:
                continue
            seen.add(key)
            results.append(value)
        if not postcode:
            results = self._address_rank(results, query)
        return results[:SUGGEST_LIMIT]

    @api.model
    def _address_rank(self, results, query):
        """The results that match what was typed, best first.

        The provider fills its list with addresses that share only the house
        number. A result is kept when it matches as many typed words as the
        best result does, or one fewer; each word matches the start of a word
        of the address, or of the word it abbreviates.
        """
        typed = [{word, ABBREVIATIONS.get(word, word)} for word in _words(query)]

        def score(value):
            words = _words(
                " ".join(
                    value[key] or ""
                    for key in ("label", "detail", "street", "city", "zip")
                )
            )
            return sum(
                any(word.startswith(form) for form in forms for word in words)
                for forms in typed
            )

        scores = [score(value) for value in results]
        best = max(scores, default=0)
        if not best:
            return results
        ranked = sorted(range(len(results)), key=lambda index: -scores[index])
        return [results[i] for i in ranked if scores[i] >= max(1, best - 1)]

    def _address_provider_lang(self):
        lang = (self.env.lang or "en_US")[:2]
        return lang if lang in ("de", "en", "fr") else "default"

    def _address_provider_features(self, path, params, user_input):
        """The provider's features for a request, from the cache when possible."""
        # Databases on this worker may each have their own provider.
        url = self._address_provider_url()
        key = json.dumps([self.env.cr.dbname, url, path, params], sort_keys=True)
        now = time.monotonic()
        with _lock:
            cached = _cache.get(key)
            if cached and cached[0] > now:
                _cache.move_to_end(key)
                return cached[1]
        if not _call_allowed(user_input.access_token, now):
            return []
        features = self._address_provider_request(path, params)
        if features is None:
            return []
        with _lock:
            _cache[key] = (now + CACHE_TTL, features)
            _cache.move_to_end(key)
            while len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
        return features

    @api.model
    def _address_provider_url(self):
        return (
            self.env["ir.config_parameter"].sudo().get_str(PHOTON_URL_PARAM)
            or PHOTON_URL
        ).rstrip("/")

    @api.model
    def _address_provider_request(self, path, params):
        """GeoJSON features from the Photon instance; None if it did not answer."""
        url = self._address_provider_url()
        try:
            response = requests.get(
                url + path,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=PHOTON_TIMEOUT,
            )
            response.raise_for_status()
            return response.json().get("features") or []
        except (requests.RequestException, ValueError) as error:
            # Not the error itself: its URL holds what the participant typed.
            _logger.info(
                "Address suggestions unavailable from %s: %s",
                url,
                type(error).__name__,
            )
            return None

    def _address_from_feature(self, feature, country, query="", postcode=False):
        """The address a Photon feature describes, or None to leave it out."""
        self.ensure_one()
        props = feature.get("properties") or {}
        code = (props.get("countrycode") or "").upper()
        if country and country.code == code:
            result_country = country
        else:
            result_country = code and self.env["res.country"].sudo().search(
                [("code", "=", code)], limit=1
            )
        if not result_country or (
            not self.address_show_country
            and result_country != self._address_fixed_country()
        ):
            return None
        state = self._address_match_state(result_country, props.get("state"))
        city = props.get("city") or props.get("district") or ""
        if postcode:
            return {
                "street": "",
                "city": city,
                "zip": "",
                "state_id": state.id,
                "country_id": result_country.id,
                "label": city,
                "detail": state.name or "",
            }
        if props.get("type") == "house" and props.get("street"):
            number = props.get("housenumber")
            street = props["street"]
        elif props.get("type") == "street" and props.get("name"):
            number = self._address_typed_number(result_country, query)
            street = props["name"]
        else:
            return None
        street = self._address_street_line(result_country, number, street)
        postal_code = props.get("postcode") or ""
        region = " ".join(filter(None, [state.code or props.get("state"), postal_code]))
        detail = ", ".join(filter(None, [city, region]))
        if result_country != country:
            detail = ", ".join(filter(None, [detail, result_country.name]))
        return {
            "street": street,
            "city": city,
            "zip": postal_code,
            "state_id": state.id,
            "country_id": result_country.id,
            "label": street,
            "detail": detail,
        }

    @api.model
    def _address_match_state(self, country, name):
        """The state of ``country`` named ``name`` (a full name, or its code)."""
        name = (name or "").strip().lower()
        if not name:
            return self.env["res.country.state"]
        return country.state_ids.filtered(
            lambda state: name in (state.name.lower(), state.code.lower())
        )[:1]

    @api.model
    def _address_typed_number(self, country, query):
        """The house number the participant typed, where the country puts it."""
        if country.code in NUMBER_FIRST:
            match = re.match(r"\s*(\d+[A-Za-z]?)\b", query or "")
        else:
            match = re.search(r"\b(\d+[A-Za-z]?)\s*$", query or "")
        return match and match.group(1)

    @api.model
    def _address_street_line(self, country, number, street):
        if not number:
            return street
        if country.code in NUMBER_FIRST:
            return f"{number} {street}"
        return f"{street} {number}"

    # Statistics
    # ------------------------------------------------------------------

    def _prepare_statistics(self, user_input_lines):
        all_questions_data = super()._prepare_statistics(user_input_lines)
        for question_data in all_questions_data:
            question = question_data["question"]
            if question_data["is_page"] or question.question_type != "address":
                continue
            question_data["answers_data"] = json.dumps(
                [
                    [
                        line.id,
                        line._get_answer_value(),
                        line.user_input_id.get_print_url(),
                    ]
                    for line in question_data["table_data"]
                    if not line.skipped
                ],
                default=str,
            )
        return all_questions_data
