/* Copyright 2025 Tecnativa - Eduardo Ezerouali
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
*/
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("test_survey_question_model", {
    url: "/survey/start/b137640d-14d4-4748-9ef6-344caaaaaaf",
    steps: () => [
        {
            trigger: 'button[value="start"]:not(.disabled)',
            run: "click",
        },
        {
            content: "The default country's states are offered",
            trigger:
                ".o_survey_question:has(h2:contains('State')) select:has(option:contains('Madrid'))",
        },
        {
            content: "Choose another country",
            trigger: ".o_survey_question:has(h2:contains('Country')) select",
            run: "selectByLabel United States",
        },
        {
            content: "Its states replace the others",
            trigger:
                ".o_survey_question:has(h2:contains('State')) select:has(option:contains('Pennsylvania')):not(:has(option:contains('Madrid')))",
        },
        {
            content: "Choose a state",
            trigger: ".o_survey_question:has(h2:contains('State')) select:enabled",
            run: "selectByLabel Pennsylvania",
        },
        {
            content: "Click Submit and finish the survey",
            trigger: 'button[value="finish"]',
            run: "click",
        },
        {
            content: "Thank you",
            trigger: 'p:contains("Thank you!")',
        },
    ],
});
