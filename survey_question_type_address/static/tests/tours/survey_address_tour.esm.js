/* Copyright 2026 Ledo Enterprises
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
*/
import {registry} from "@web/core/registry";

const BILLING = ".o_survey_question:has(h2:contains('Billing address'))";
const REGISTERED = ".o_survey_question:has(h2:contains('Registered address'))";

registry.category("web_tour.tours").add("test_survey_address", {
    url: "/survey/start/5b1c6a52-2c4c-4c5a-9e44-address00001",
    steps: () => [
        {
            trigger: 'button[value="start"]:not(.disabled)',
            run: "click",
        },
        {
            content: "Type the start of the street",
            trigger: `${BILLING} input[data-address-part='street']`,
            run: "edit 100 Market",
        },
        {
            content: "Choose the suggested address",
            trigger: `${BILLING} [role='option']:contains('Harrisburg, PA 17101')`,
            run: "click",
        },
        {
            content: "It fills the city, the state and the ZIP code",
            trigger: `${BILLING} input[data-address-part='city']:value(Harrisburg)`,
        },
        {
            trigger: `${BILLING} input[data-address-part='zip']:value(17101)`,
        },
        {
            trigger: `${BILLING} select[data-address-part='state_id']:has(option:checked:contains(Pennsylvania))`,
        },
        {
            content: "The registered address starts as the same, its fields hidden",
            trigger: `${REGISTERED} input[data-address-same-as]:checked`,
        },
        {
            trigger: `${REGISTERED}:not(:has(.o_survey_address_fields:visible))`,
        },
        {
            content: "Submit",
            trigger: 'button[value="finish"]',
            run: "click",
        },
        {
            content: "Thank you",
            trigger: 'p:contains("Thank you!")',
        },
    ],
});
