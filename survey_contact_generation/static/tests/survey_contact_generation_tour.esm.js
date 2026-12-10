import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("test_survey_contact_generation", {
    steps: () => [
        {
            content: "Click on Start",
            trigger: "button.btn:contains('Start Survey')",
            run: "click",
        },
        {
            content: "Company Name",
            trigger: "div.o_survey_question:contains('Company') input",
            run: "edit My Company Name",
        },
        {
            content: "Submit and go to Next Page",
            trigger: 'button[value="next"]',
            run: "click",
        },
        {
            content: "Name",
            trigger: "div.o_survey_question:contains('Name') input",
            run: "edit My Name",
        },
        {
            content: "Submit and go to Next Page",
            trigger: 'button[value="next"]',
            run: "click",
        },
        {
            content: "Email",
            trigger: "div.o_survey_question:contains('Email') input",
            run: "edit survey_contact_generation@test.com",
        },
        {
            content: "Submit and go to Next Page",
            trigger: 'button[value="next"]',
            run: "click",
        },
        {
            content: "Notes",
            trigger: "div.o_survey_question:contains('Notes') textarea",
            run: "edit This is a test note",
        },
        {
            content: "Submit and go to Next Page",
            trigger: 'button[value="next"]',
            run: "click",
        },
        {
            content: "Color",
            trigger: "div.o_survey_question:contains('Color') input",
            run: "edit 1",
        },
        {
            content: "Submit and go to Next Page",
            trigger: 'button[value="next"]',
            run: "click",
        },
        {
            content: "Country",
            trigger:
                "div.o_survey_question:contains('Country') label:contains('Romania')",
            run: "click",
        },
        {
            content: "Tags",
            trigger:
                "div.o_survey_question:contains('Tags') label:contains('Prospects')",
            run: "click",
        },
        {
            content: "Tags",
            trigger: "div.o_survey_question:contains('Tags') label:contains('Vendor')",
            run: "click",
        },
        {
            content: "Click Submit",
            trigger: 'button[value="finish"]',
            run: "click",
        },
        {
            content: "Thank you",
            trigger: "p:contains('Thank you!')",
        },
    ],
});
