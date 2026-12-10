import {registry} from "@web/core/registry";

registry
    .category("web_tour.tours")
    .add("test_tour_contact_generation_model_selection", {
        steps: () => [
            {
                content: "Start Survey",
                trigger: 'button[value="start"]:not(.disabled)',
                run: "click",
            },
            {
                content: "Name",
                trigger: ".o_survey_question:has(h2:contains('Name')) input",
                run: "edit My Name",
            },
            {
                content: "Email",
                trigger: ".o_survey_question:has(h2:contains('Email')) input",
                run: "edit survey_contact_generation@test.com",
            },
            {
                content: "State",
                trigger:
                    ".o_survey_question:has(h2:contains('State')) select:has(option:contains('Murcia'))",
                run: "selectByLabel Murcia",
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
