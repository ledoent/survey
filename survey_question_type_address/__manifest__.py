# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Survey address question type",
    "version": "20.0.1.0.0",
    "summary": "One compact postal address question: country-aware layout, "
    "browser autofill, optional address suggestions",
    "author": "Ledo Enterprises, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/survey",
    "license": "AGPL-3",
    "maintainers": ["dnplkndll"],
    "category": "Marketing/Survey",
    "depends": ["survey"],
    "data": [
        "data/ir_config_parameter.xml",
        "views/survey_question_views.xml",
        "views/survey_user_input_line_views.xml",
        "views/survey_templates.xml",
        "views/survey_templates_print.xml",
        "views/survey_templates_statistics.xml",
    ],
    "assets": {
        "survey.survey_assets": [
            "survey_question_type_address/static/src/scss/survey_address.scss",
            "survey_question_type_address/static/src/js/survey_address.esm.js",
        ],
        "web.assets_tests": [
            "survey_question_type_address/static/tests/tours/survey_address_tour.esm.js",
        ],
    },
}
