Adds a **Signature** question type to surveys. The respondent types their
name, then draws a signature, keeps the generated one or uploads an image, and
must accept an e-signature consent before the answer is accepted.

When the survey is completed, each signature is recorded as e-signature
evidence (module `sign_oca_base`): who signed, when, from which IP address and
browser, the consent text they accepted, the signature image, and a SHA-256
hash of every answer in that participation. Changing an answer afterwards
shows as a difference from what was signed.

Signatures appear on the printed answers and on the answer details.

A survey can also email each participant a PDF copy of what they submitted,
signatures and the e-signature record included, so the signer keeps their own
copy of the signed form.
