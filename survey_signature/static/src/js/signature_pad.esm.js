/* Copyright 2026 Ledo Enterprises
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {
    Component,
    onMounted,
    onWillUnmount,
    proxy,
    signal,
    t,
    useProps,
} from "@odoo/owl";
import {Interaction} from "@web/public/interaction";
import {NameAndSignature} from "@web/core/signature/name_and_signature";
import {registry} from "@web/core/registry";

/**
 * The pad behind each signature question's hidden input, so the survey form
 * can read its answer when the page is submitted.
 */
export const signaturePads = new WeakMap();

export class SurveySignaturePad extends Component {
    static template = "survey_signature.SignaturePad";
    static components = {NameAndSignature};

    props = useProps({
        questionId: t.number(),
        consentText: t.string().optional(""),
        defaultName: t.string().optional(""),
        signatureImage: t.string().optional(""),
    });

    inputRef = signal.ref(HTMLInputElement);

    setup() {
        this.signature = proxy({
            name: this.props.defaultName,
            signatureImage: this.props.signatureImage,
            // NameAndSignature replaces both once it mounts.
            getSignatureImage: () => "",
            resetSignature: () => undefined,
        });
        this.state = proxy({
            // Coming back to a signed page keeps the consent given with it.
            consent: Boolean(this.props.signatureImage),
            mode: "auto",
        });
        this.nameAndSignatureProps = {
            signature: this.signature,
            fontColor: "black",
            onSignatureChange: (mode) => {
                this.state.mode = mode;
            },
        };
        onMounted(() => signaturePads.set(this.inputRef(), this));
        onWillUnmount(() => signaturePads.delete(this.inputRef()));
    }

    get consentInputId() {
        return `o_survey_signature_consent_${this.props.questionId}`;
    }

    onConsentChange(ev) {
        this.state.consent = ev.target.checked;
        if (this.state.consent && this.signature.isSignatureEmpty === false) {
            // A signed pad with consent answers the error the last submit
            // showed; core survey only clears errors on the next submit.
            const errorEl = this.inputRef()
                .closest(".o_survey_question")
                ?.querySelector(":scope > .o_survey_question_error");
            errorEl?.replaceChildren();
            errorEl?.classList.remove("slide_in", "mt-2");
        }
    }

    /**
     * The answer submitted for this question: "" until something is signed.
     *
     * @returns {Object|String}
     */
    getValue() {
        if (this.signature.isSignatureEmpty !== false) {
            return "";
        }
        return {
            signature: this.signature.getSignatureImage(),
            name: this.signature.name || "",
            mode: this.state.mode,
            consent: this.state.consent,
        };
    }
}

export class SurveySignature extends Interaction {
    static selector = ".o_survey_signature_pad";

    setup() {
        this.mountComponent(
            this.el,
            SurveySignaturePad,
            JSON.parse(this.el.dataset.props || "{}")
        );
    }
}

registry
    .category("public.interactions")
    .add("survey_signature.SurveySignature", SurveySignature);
