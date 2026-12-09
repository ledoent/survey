/* Copyright 2026 Ledo Enterprises
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {SurveyForm} from "@survey/interactions/survey_form";
import {_t} from "@web/core/l10n/translation";
import {patch} from "@web/core/utils/patch";
import {signaturePads} from "./signature_pad.esm";

const SIGNATURE_INPUTS = "[data-question-type='signature']";

patch(SurveyForm.prototype, {
    validateForm(formEl, formData) {
        const valid = super.validateForm(formEl, formData);
        const errors = {};
        const inactiveQuestionIds = this.options.sessionInProgress
            ? []
            : this.getInactiveConditionalQuestionIds();
        for (const inputEl of formEl.querySelectorAll(SIGNATURE_INPUTS)) {
            const wrapperEl = inputEl.closest(".o_survey_question");
            if (
                !wrapperEl ||
                inactiveQuestionIds.includes(parseInt(wrapperEl.id, 10))
            ) {
                continue;
            }
            const value = signaturePads.get(inputEl)?.getValue() || "";
            if (!value) {
                if (wrapperEl.hasAttribute("data-required")) {
                    errors[wrapperEl.id] = wrapperEl.dataset.constrErrorMsg;
                }
            } else if (!value.consent) {
                errors[wrapperEl.id] = _t("Please agree to sign electronically.");
            }
        }
        if (Object.keys(errors).length) {
            this.showErrors(errors);
            return false;
        }
        return valid;
    },

    prepareSubmitValues(formData, params) {
        super.prepareSubmitValues(formData, params);
        for (const inputEl of this.el.querySelectorAll(SIGNATURE_INPUTS)) {
            params[inputEl.name] = signaturePads.get(inputEl)?.getValue() || "";
        }
    },
});
