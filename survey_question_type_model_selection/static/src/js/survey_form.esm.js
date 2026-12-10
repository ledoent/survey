/* Copyright 2026 Tecnativa - Eduardo Ezerouali
   Copyright 2026 Ledo Enterprises
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
*/
import {Interaction} from "@web/public/interaction";
import {SurveyForm} from "@survey/interactions/survey_form";
import {patch} from "@web/core/utils/patch";
import {registry} from "@web/core/registry";
import {rpc} from "@web/core/network/rpc";

const MODEL_SELECT = 'select[data-question-type="model"]';

patch(SurveyForm.prototype, {
    validateForm(formEl) {
        const valid = super.validateForm(...arguments);
        const inactiveIds = this.options.sessionInProgress
            ? []
            : this.getInactiveConditionalQuestionIds();
        const errors = {};
        for (const selectEl of formEl.querySelectorAll(MODEL_SELECT)) {
            const questionEl = selectEl.closest(".o_survey_question");
            if (
                questionEl.hasAttribute("data-required") &&
                !selectEl.value &&
                !inactiveIds.includes(parseInt(questionEl.id, 10))
            ) {
                errors[questionEl.id] = questionEl.dataset.constrErrorMsg || "";
            }
        }
        if (Object.keys(errors).length) {
            this.showErrors(errors);
            return false;
        }
        return valid;
    },

    prepareSubmitValues(formData, params) {
        super.prepareSubmitValues(...arguments);
        for (const selectEl of this.el.querySelectorAll(MODEL_SELECT)) {
            params[selectEl.name] = selectEl.value;
        }
    },
});

/**
 * A model selection that depends on another one on the same page, such as a
 * state after its country: when the other answer changes, fetch the records it
 * now allows and clear the current answer.
 */
export class SurveyModelSelection extends Interaction {
    static selector = `${MODEL_SELECT}[data-parent-question]`;

    setup() {
        this.formEl = this.el.closest("form.o_survey-fill-form");
        this.parentEl = this.formEl?.querySelector(
            `.o_survey_question[id="${this.el.dataset.parentQuestion}"] ${MODEL_SELECT}`
        );
        this.requestId = 0;
    }

    start() {
        if (this.parentEl) {
            this.addListener(this.parentEl, "change", this.onParentChange);
        }
    }

    async onParentChange() {
        const requestId = ++this.requestId;
        const {surveyToken, answerToken} = this.formEl.dataset;
        const questionEl = this.el.closest(".o_survey_question");
        this.setOptions([]);
        this.el.disabled = true;
        let records = [];
        try {
            records = await this.waitFor(
                rpc(`/survey/model_selection/${surveyToken}/${answerToken}`, {
                    question_id: parseInt(questionEl.id, 10),
                    parent_id: parseInt(this.parentEl.value, 10) || false,
                })
            );
        } finally {
            if (requestId === this.requestId) {
                this.el.disabled = false;
            }
        }
        if (requestId === this.requestId) {
            this.setOptions(records);
        }
    }

    /**
     * Replace the options, keeping the placeholder, and leave nothing selected.
     *
     * @param {Array<{id: Number, name: String}>} records
     */
    setOptions(records) {
        const options = records.map(({id, name}) => {
            const optionEl = document.createElement("option");
            optionEl.value = id;
            optionEl.textContent = name;
            return optionEl;
        });
        const changed = Boolean(this.el.value);
        this.el.replaceChildren(this.el.options[0], ...options);
        this.el.value = "";
        if (changed) {
            // Let a question depending on this one follow.
            this.el.dispatchEvent(new Event("change"));
        }
    }
}

registry
    .category("public.interactions")
    .add(
        "survey_question_type_model_selection.SurveyModelSelection",
        SurveyModelSelection
    );
