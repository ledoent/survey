/* Copyright 2026 Ledo Enterprises
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {registry} from "@web/core/registry";

function hasInk(canvas) {
    const {data} = canvas
        .getContext("2d")
        .getImageData(0, 0, canvas.width, canvas.height);
    return data.some((value, index) => index % 4 === 3 && value);
}

function waitForInk(canvas, attempts = 100) {
    if (hasInk(canvas)) {
        return Promise.resolve();
    }
    if (!attempts) {
        return Promise.reject(new Error("The typed name was never drawn."));
    }
    return new Promise((resolve) => setTimeout(resolve, 50)).then(() =>
        waitForInk(canvas, attempts - 1)
    );
}

registry.category("web_tour.tours").add("survey_signature_tour", {
    steps: () => [
        {
            content: "Start the survey",
            trigger: "button.btn:contains('Start')",
            run: "click",
        },
        {
            content: "Type the signer's name",
            trigger: ".o_survey_signature_pad input.o_web_sign_name_input",
            run: "edit Ada Signer",
        },
        {
            content: "Wait for the typed name to be drawn",
            trigger: ".o_survey_signature_pad canvas.o_web_sign_signature",
            run() {
                return waitForInk(this.anchor);
            },
        },
        {
            content: "Submit without consent",
            trigger: "button[value='finish']",
            run: "click",
        },
        {
            content: "Consent is required",
            trigger: ".o_survey_question_error:contains('agree to sign')",
        },
        {
            content: "Agree to sign electronically",
            trigger: ".o_survey_signature_consent",
            run: "click",
        },
        {
            content: "Ticking the box clears the consent error",
            // An empty error box collapses to nothing, so check its question.
            trigger:
                ".o_survey_question:has(.o_survey_signature_pad):not(:has(.o_survey_question_error:contains('agree to sign')))",
        },
        {
            content: "Submit",
            trigger: "button[value='finish']",
            run: "click",
        },
        {
            content: "The survey is completed",
            trigger: ".o_survey_finished",
        },
    ],
});
