# Copyright 2026 Ledo Enterprises
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Survey Signature",
    "summary": "Signature question type, with consent and tamper-evident "
    "e-signature evidence",
    "version": "20.0.1.0.0",
    "category": "Marketing/Surveys",
    "license": "AGPL-3",
    "author": "Ledo Enterprises,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/survey",
    "depends": ["survey", "sign_oca_base"],
    "data": [
        "security/ir.access.csv",
        "reports/survey_signed_copy.xml",
        "data/mail_template_data.xml",
        "views/survey_question_views.xml",
        "views/survey_survey_views.xml",
        "views/survey_user_views.xml",
        "views/survey_templates.xml",
    ],
    "assets": {
        "survey.survey_assets": [
            "survey_signature/static/src/scss/survey_signature.scss",
            "survey_signature/static/src/xml/signature_pad.xml",
            "survey_signature/static/src/js/signature_pad.esm.js",
            "survey_signature/static/src/js/survey_form.esm.js",
        ],
        "web.assets_tests": [
            "survey_signature/static/tests/tours/survey_signature_tour.esm.js",
        ],
    },
    "maintainers": ["dnplkndll"],
}
