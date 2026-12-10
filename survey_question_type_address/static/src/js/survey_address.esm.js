/* Copyright 2026 Ledo Enterprises
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
*/
import {Interaction} from "@web/public/interaction";
import {SurveyForm} from "@survey/interactions/survey_form";
import {_t} from "@web/core/l10n/translation";
import {patch} from "@web/core/utils/patch";
import {registry} from "@web/core/registry";
import {rpc} from "@web/core/network/rpc";

const ADDRESS = '.o_survey_address[data-question-type="address"]';
const ANSWER_PARTS = ["street", "street2", "city", "zip", "state_id"];

function partEl(blockEl, part) {
    return blockEl.querySelector(`[data-address-part="${part}"]`);
}

/**
 * A typed value as the server reads it: spaces collapsed, trimmed.
 *
 * @param {HTMLInputElement|HTMLSelectElement} el
 * @returns {String}
 */
function clean(el) {
    return el.value.replace(/\s+/g, " ").trim();
}

/**
 * Whether a part is asked for: present, and not hidden because the chosen
 * country does not use it.
 *
 * @param {HTMLElement} el
 */
function isAsked(el) {
    return Boolean(el) && !el.closest(".o_survey_address_cell.d-none");
}

function labelOf(blockEl, el) {
    const labelEl = blockEl.querySelector(`label[for="${el.id}"]`);
    if (!labelEl) {
        return "";
    }
    const textEl = labelEl.querySelector(".o_survey_address_label");
    return (textEl || labelEl).textContent.trim();
}

/**
 * The parts of an address block, as typed.
 *
 * @param {HTMLElement} blockEl
 * @returns {Object}
 */
function readAddress(blockEl) {
    const value = {};
    for (const part of [...ANSWER_PARTS, "country_id"]) {
        const el = partEl(blockEl, part);
        value[part] = isAsked(el) ? clean(el) : "";
    }
    return value;
}

/**
 * What an address question posts: its own parts, or with "Same as" ticked,
 * those of the address it copies, read from the page when that address is on
 * it and as the server saved it otherwise.
 *
 * @param {HTMLElement} formEl
 * @param {HTMLElement} blockEl
 * @returns {Object}
 */
function addressAnswer(formEl, blockEl) {
    const sameAsEl = blockEl.querySelector("[data-address-same-as]");
    if (!sameAsEl?.checked) {
        return readAddress(blockEl);
    }
    const sourceEl = formEl.querySelector(
        `.o_survey_question[id="${sameAsEl.dataset.sourceQuestion}"] ${ADDRESS}`
    );
    let source = {};
    if (sourceEl) {
        source = addressAnswer(formEl, sourceEl);
    } else if (sameAsEl.dataset.sourceValue) {
        source = JSON.parse(sameAsEl.dataset.sourceValue);
    }
    return {...source, same_as: true};
}

/**
 * The error for an address begun but incomplete, or with a postal code that
 * does not look like one, marking the fields at fault.
 *
 * @param {HTMLElement} blockEl
 * @returns {String}
 */
function partsError(blockEl) {
    const missing = [];
    for (const el of blockEl.querySelectorAll("[data-address-required]")) {
        if (isAsked(el) && !clean(el)) {
            el.classList.add("is-invalid");
            missing.push(labelOf(blockEl, el));
        }
    }
    if (missing.length) {
        return _t("Please fill in: %s", missing.join(", "));
    }
    const zipEl = partEl(blockEl, "zip");
    const pattern = isAsked(zipEl) && zipEl.dataset.addressPattern;
    if (pattern && clean(zipEl) && !new RegExp(pattern).test(clean(zipEl))) {
        zipEl.classList.add("is-invalid");
        return _t("%s is not valid.", labelOf(blockEl, zipEl));
    }
    return "";
}

/**
 * The error to show for an address question, or "" when it may be submitted.
 * Mirrors ``survey.question.validate_question``, which has the last word.
 *
 * @param {HTMLElement} formEl
 * @param {HTMLElement} blockEl
 * @param {HTMLElement} questionEl
 * @returns {String}
 */
function addressError(formEl, blockEl, questionEl) {
    const sameAsEl = blockEl.querySelector("[data-address-same-as]");
    const value = addressAnswer(formEl, blockEl);
    if (!ANSWER_PARTS.some((part) => value[part])) {
        if (!questionEl.hasAttribute("data-required")) {
            return "";
        }
        if (sameAsEl?.checked) {
            return _t(
                'Fill in "%s" first: this address copies it.',
                sameAsEl.dataset.sourceTitle
            );
        }
        return questionEl.dataset.constrErrorMsg || "";
    }
    if (sameAsEl?.checked) {
        // The copied address is checked on its own question.
        return "";
    }
    return partsError(blockEl);
}

patch(SurveyForm.prototype, {
    validateForm(formEl) {
        this.addressErrors = this.addressFormErrors(formEl);
        try {
            const valid = super.validateForm(...arguments);
            if (valid && Object.keys(this.addressErrors).length) {
                this.showErrors({});
                return false;
            }
            return valid;
        } finally {
            this.addressErrors = {};
        }
    },

    /**
     * Show the addresses' errors with the survey's own, so that the page
     * shows them all at once and scrolls to the first.
     *
     * @param {Object} errors
     */
    showErrors(errors) {
        return super.showErrors({...errors, ...this.addressErrors});
    },

    /**
     * @param {HTMLElement} formEl
     * @returns {Object} the error of each address question at fault, by id
     */
    addressFormErrors(formEl) {
        const inactiveIds = this.options.sessionInProgress
            ? []
            : this.getInactiveConditionalQuestionIds();
        const errors = {};
        for (const blockEl of formEl.querySelectorAll(ADDRESS)) {
            const questionEl = blockEl.closest(".o_survey_question");
            for (const el of blockEl.querySelectorAll(".is-invalid")) {
                el.classList.remove("is-invalid");
            }
            if (inactiveIds.includes(parseInt(questionEl.id, 10))) {
                continue;
            }
            const error = addressError(formEl, blockEl, questionEl);
            if (error) {
                errors[questionEl.id] = error;
            }
        }
        return errors;
    },

    prepareSubmitValues(formData, params) {
        super.prepareSubmitValues(...arguments);
        for (const blockEl of this.el.querySelectorAll(ADDRESS)) {
            const questionEl = blockEl.closest(".o_survey_question");
            params[questionEl.id] = addressAnswer(this.el, blockEl);
        }
    },
});

/**
 * One address question: the layout follows the chosen country, "Same as" hides
 * the fields, and with suggestions on, the street is an accessible combobox
 * and a postal code fills in the city and state.
 */
export class SurveyAddress extends Interaction {
    static selector = ADDRESS;
    dynamicContent = {
        "[data-address-same-as]": {"t-on-change": this.onSameAsChange},
        "[data-address-add-street2]": {
            "t-on-click": this.onAddStreet2,
            "t-on-keydown": this.onControlKeydown,
        },
        '[data-address-part="country_id"]': {"t-on-change": this.onCountryChange},
        '[data-address-part="zip"]': {"t-on-change": this.onZipChange},
        '[data-address-part="street"]': {
            "t-on-input": this.onStreetInput,
            "t-on-keydown": this.onStreetKeydown,
            "t-on-blur": this.closeList,
        },
        ".o_survey_address_suggestions": {
            "t-on-mousedown": this.onListMousedown,
        },
        "input, select": {"t-on-input": this.onPartInput},
        select: {"t-on-keydown": this.onControlKeydown},
    };

    setup() {
        this.formEl = this.el.closest("form.o_survey-fill-form");
        this.questionId = parseInt(this.el.dataset.questionId, 10);
        // Suggestions are asked for from this many characters typed.
        this.minQuery = parseInt(this.el.dataset.suggest, 10) || 0;
        this.suggest = Boolean(this.minQuery && this.formEl);
        this.streetEl = partEl(this.el, "street");
        this.listEl = this.el.querySelector(".o_survey_address_suggestions");
        this.statusEl = this.el.querySelector("[data-address-status]");
        this.suggestions = [];
        this.activeIndex = -1;
        this.suggestRequest = 0;
        this.countryRequest = 0;
        this.fetchSuggestionsSoon = this.debounced(this.fetchSuggestions, 300);
    }

    // Routes
    // ------------------------------------------------------------------

    callRoute(route, params) {
        const {surveyToken, answerToken} = this.formEl.dataset;
        return this.waitFor(
            rpc(`/survey/address/${route}/${surveyToken}/${answerToken}`, {
                question_id: this.questionId,
                country_id: this.countryId(),
                ...params,
            })
        );
    }

    countryId() {
        const countryEl = partEl(this.el, "country_id");
        return (countryEl && parseInt(countryEl.value, 10)) || false;
    }

    // Layout
    // ------------------------------------------------------------------

    onSameAsChange(ev) {
        const fieldsEl = this.el.querySelector(".o_survey_address_fields");
        fieldsEl.classList.toggle("d-none", ev.currentTarget.checked);
        if (!ev.currentTarget.checked) {
            this.streetEl.focus();
        }
    }

    onAddStreet2(ev) {
        this.el.querySelector("[data-address-street2-row]").classList.remove("d-none");
        ev.currentTarget.parentElement.classList.add("d-none");
        partEl(this.el, "street2").focus();
    }

    onPartInput(ev) {
        ev.currentTarget.classList.remove("is-invalid");
    }

    /**
     * Keep the survey's keyboard navigation (Enter, or an arrow, to change
     * page) away from a focused list or button; Ctrl+Enter still submits.
     *
     * @param {KeyboardEvent} ev
     */
    onControlKeydown(ev) {
        const keys =
            ev.currentTarget.tagName === "SELECT"
                ? ["Enter", "ArrowLeft", "ArrowRight"]
                : ["Enter"];
        if (
            keys.includes(ev.key) &&
            !(ev.key === "Enter" && (ev.ctrlKey || ev.metaKey))
        ) {
            ev.stopPropagation();
        }
    }

    async onCountryChange() {
        if (!this.formEl) {
            return;
        }
        const request = ++this.countryRequest;
        const layout = await this.callRoute("country", {});
        if (request === this.countryRequest) {
            this.applyLayout(layout);
        }
    }

    /**
     * Show the parts the country uses, in its order, with its labels and
     * required parts, and offer its states.
     *
     * @param {Object} layout see ``survey.question._address_layout``
     * @param {Number} [stateId] the state to select
     */
    applyLayout(layout, stateId = false) {
        for (const part of ["city", "state_id", "zip"]) {
            const cellEl = this.el.querySelector(`[data-address-cell="${part}"]`);
            const index = layout.locality.indexOf(part);
            const required = layout.required.includes(part);
            cellEl.classList.toggle("d-none", index < 0);
            cellEl.style.order = index < 0 ? "" : String(index);
            const el = partEl(this.el, part);
            el.toggleAttribute("data-address-required", required);
            el.classList.remove("is-invalid");
            const labelEl = this.el.querySelector(`label[for="${el.id}"]`);
            labelEl.querySelector(".o_survey_address_label").textContent =
                layout.labels[part];
            labelEl
                .querySelector(".o_survey_address_optional")
                .classList.toggle("d-none", required);
        }
        const stateEl = partEl(this.el, "state_id");
        const options = layout.states.map(([id, name]) => {
            const optionEl = document.createElement("option");
            optionEl.value = id;
            optionEl.textContent = name;
            return optionEl;
        });
        stateEl.replaceChildren(stateEl.querySelector('option[value=""]'), ...options);
        stateEl.value = stateId ? String(stateId) : "";
        const zipEl = partEl(this.el, "zip");
        if (layout.zip_pattern) {
            zipEl.dataset.addressPattern = layout.zip_pattern;
        } else {
            delete zipEl.dataset.addressPattern;
        }
    }

    // Postal code lookup
    // ------------------------------------------------------------------

    async onZipChange() {
        const zipEl = partEl(this.el, "zip");
        const cityEl = partEl(this.el, "city");
        const postcode = clean(zipEl);
        const pattern = zipEl.dataset.addressPattern;
        if (
            !this.suggest ||
            !postcode ||
            clean(cityEl) ||
            (pattern && !new RegExp(pattern).test(postcode))
        ) {
            return;
        }
        const countryId = this.countryId();
        let results = [];
        try {
            results = await this.callRoute("suggest", {postcode});
        } catch {
            return;
        }
        const [found] = results;
        // The participant may have moved on while the reply was on its way.
        if (
            !found ||
            clean(cityEl) ||
            clean(zipEl) !== postcode ||
            this.countryId() !== countryId
        ) {
            return;
        }
        cityEl.value = found.city;
        cityEl.classList.remove("is-invalid");
        this.selectState(found.state_id, true);
    }

    selectState(stateId, onlyIfEmpty = false) {
        const stateEl = partEl(this.el, "state_id");
        if (onlyIfEmpty && stateEl.value) {
            return;
        }
        const exists = stateId && stateEl.querySelector(`option[value="${stateId}"]`);
        stateEl.value = exists ? String(stateId) : "";
        stateEl.classList.remove("is-invalid");
    }

    // Street suggestions
    // ------------------------------------------------------------------

    onStreetInput() {
        if (!this.suggest) {
            return;
        }
        if (clean(this.streetEl).length < this.minQuery) {
            this.closeList();
            return;
        }
        this.fetchSuggestionsSoon();
    }

    async fetchSuggestions() {
        const query = clean(this.streetEl);
        if (query.length < this.minQuery) {
            return;
        }
        const request = ++this.suggestRequest;
        let results = [];
        try {
            results = await this.callRoute("suggest", {query});
        } catch {
            results = [];
        }
        if (
            request === this.suggestRequest &&
            document.activeElement === this.streetEl
        ) {
            this.showList(results);
        }
    }

    showList(results) {
        this.suggestions = results;
        this.activeIndex = -1;
        const itemEls = results.map((result, index) => {
            const itemEl = document.createElement("li");
            itemEl.id = `${this.listEl.id}_${index}`;
            itemEl.className = "dropdown-item o_survey_address_suggestion";
            itemEl.dataset.index = index;
            itemEl.setAttribute("role", "option");
            itemEl.setAttribute("aria-selected", "false");
            const labelEl = document.createElement("span");
            labelEl.className = "d-block text-truncate";
            labelEl.textContent = result.label;
            const detailEl = document.createElement("small");
            detailEl.className = "d-block text-muted text-truncate";
            detailEl.textContent = result.detail;
            itemEl.append(labelEl, detailEl);
            return itemEl;
        });
        if (itemEls.length) {
            // The data is OpenStreetMap's, under the ODbL: credit it.
            const creditEl = document.createElement("li");
            creditEl.className =
                "o_survey_address_credit dropdown-item-text small border-top mt-1 pt-1";
            creditEl.setAttribute("role", "presentation");
            const linkEl = document.createElement("a");
            linkEl.href = "https://www.openstreetmap.org/copyright";
            linkEl.target = "_blank";
            linkEl.rel = "noopener noreferrer";
            linkEl.className = "text-muted";
            linkEl.textContent = _t("Addresses: © OpenStreetMap contributors");
            creditEl.append(linkEl);
            itemEls.push(creditEl);
        }
        this.listEl.replaceChildren(...itemEls);
        const open = results.length > 0;
        this.listEl.classList.toggle("d-none", !open);
        this.listEl.classList.toggle("show", open);
        this.streetEl.setAttribute("aria-expanded", String(open));
        this.streetEl.removeAttribute("aria-activedescendant");
        if (open) {
            // A street low on the screen would open its list out of sight.
            this.listEl.scrollIntoView({block: "nearest"});
        }
        this.statusEl.textContent = open
            ? _t(
                  "%s addresses found. Use the arrow keys to choose one.",
                  results.length
              )
            : "";
    }

    /**
     * Close the list, dropping any search typed for it that has not answered.
     */
    closeList() {
        if (!this.listEl) {
            return;
        }
        this.suggestRequest++;
        this.fetchSuggestionsSoon.cancel();
        this.suggestions = [];
        this.activeIndex = -1;
        this.listEl.classList.add("d-none");
        this.listEl.classList.remove("show");
        this.listEl.replaceChildren();
        this.streetEl.setAttribute("aria-expanded", "false");
        this.streetEl.removeAttribute("aria-activedescendant");
    }

    setActive(index) {
        const optionEls = this.listEl.querySelectorAll('[role="option"]');
        optionEls.forEach((optionEl, i) => {
            optionEl.classList.toggle("active", i === index);
            optionEl.setAttribute("aria-selected", String(i === index));
        });
        this.activeIndex = index;
        this.streetEl.setAttribute("aria-activedescendant", optionEls[index].id);
        optionEls[index].scrollIntoView({block: "nearest"});
    }

    onStreetKeydown(ev) {
        const count = this.suggestions.length;
        if (!count) {
            return;
        }
        switch (ev.key) {
            case "ArrowDown":
                ev.preventDefault();
                ev.stopPropagation();
                this.setActive((this.activeIndex + 1) % count);
                break;
            case "ArrowUp":
                ev.preventDefault();
                ev.stopPropagation();
                this.setActive(
                    this.activeIndex <= 0 ? count - 1 : this.activeIndex - 1
                );
                break;
            case "Enter":
                if (this.activeIndex >= 0) {
                    ev.preventDefault();
                    ev.stopPropagation();
                    this.choose(this.activeIndex);
                }
                break;
            case "Escape":
                ev.preventDefault();
                ev.stopPropagation();
                this.closeList();
                break;
            case "Tab":
                this.closeList();
                break;
        }
    }

    onListMousedown(ev) {
        // Keep the focus in the street, so choosing does not close the list first.
        ev.preventDefault();
        const itemEl = ev.target.closest('[role="option"]');
        if (itemEl) {
            this.choose(parseInt(itemEl.dataset.index, 10));
        }
    }

    /**
     * Fill the address from a suggestion, changing the country first when it
     * is in another one. Every part stays editable.
     *
     * @param {Number} index
     */
    async choose(index) {
        const result = this.suggestions[index];
        this.closeList();
        if (!result) {
            return;
        }
        const countryEl = partEl(this.el, "country_id");
        if (
            countryEl &&
            result.country_id &&
            String(result.country_id) !== countryEl.value
        ) {
            const previousCountry = countryEl.value;
            countryEl.value = String(result.country_id);
            const request = ++this.countryRequest;
            const layout = await this.callRoute("country", {}).catch(() => null);
            if (request !== this.countryRequest) {
                return;
            }
            if (!layout) {
                // Not filled in: the participant can still type the address.
                countryEl.value = previousCountry;
                return;
            }
            this.applyLayout(layout);
        }
        this.streetEl.value = result.street;
        partEl(this.el, "city").value = result.city || "";
        partEl(this.el, "zip").value = result.zip || "";
        this.selectState(result.state_id);
        for (const el of this.el.querySelectorAll(".is-invalid")) {
            el.classList.remove("is-invalid");
        }
        this.statusEl.textContent = _t(
            "Address filled in: %s",
            [result.label, result.detail].filter(Boolean).join(", ")
        );
    }
}

registry
    .category("public.interactions")
    .add("survey_question_type_address.SurveyAddress", SurveyAddress);
