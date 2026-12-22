# ENTER candidate registration: one consolidated decision request

**Status:** Prepared for Sheba's review. Not sent. Not approved. Not production configuration.

**Intended recipient:** Dikshita Verma, CEO, `dikshita@enterrecruitment.com`

## Requested decision

Please review and explicitly approve or reject the following **together**, after obtaining qualified Indian legal advice on the two unresolved registration questions below:

1. Publication of the single canonical Privacy Policy **enter-candidate-privacy-v1.9-consolidated**, exact proposed public-text SHA-256 `62ff0d420cf62efc65281cacf416cae0799828c00ff1a9e37071683316f6e7ac`.
2. Publication of the separate Terms of Use **enter-candidate-terms-v1.7-registration-accuracy**, exact proposed public-text SHA-256 `520556574ebf915fe4ee6e9040505a03c6d01e914ea478fc138300cd79448f2f`.
3. New Google candidate registration through **enter-google-signup-no-notice-production-v1**, with an empty signup notice (SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`), the unchanged Google signup page, and direct access to the existing candidate platform after authentication.

The proposed text is attached as the two source files linked by `production/source/review/google-signup-v1.9-consolidated/review-manifest.json` (manifest SHA-256 `a21de5b29d0430a0ed27e257785ecacd2b25c9663698615551d32c38e010a1cf`). The separately versioned age and profile-submission documents remain unchanged: age `enter-candidate-age-v1.0` / `66b79e5cc63ddd3760ed02abb947604bf28ca152fc991dd09e59e5711e960bdf`; submission `enter-candidate-submission-v1.0` / `d1beaf60fbea2b351f039dc64f37a54e76d8e42083fe216da199ece72b1b70ba`; resume processing `enter-resume-processing-service-v1.0` / `0fc1268b040d98b079e58ad92a05a3725f7f45999e3283352697588d5b32a59b`.

## Exact Google candidate journey and records

The candidate clicks the existing **Continue with Google** button, completes Google OAuth, and, if eligible for a new account, proceeds directly to the current candidate platform. No checkbox, notice card, popup, new screen, age question, country selector or other candidate step is added.

The backend records the server-received signup action ID and timestamp, the method `google_signup_no_notice_v1`, the approved release hash, and the pinned Privacy Policy version, full text and hash. The signup notice text is empty. It does **not** record a Terms acceptance, an age declaration or verification, a registration-country declaration or verification, recruiter sharing permission, or AI consent. Google identity verification is not any of those confirmations. Existing linked Google candidate login remains separate and creates no new signup acceptance.

The existing email registration form separately requests age and Terms confirmation. The existing profile-submission confirmation remains specific to submission; it is not repurposed as registration acceptance. Historical candidate acceptance and consent records remain unchanged.

## Decisions that cannot be inferred from the prior approval

1. **Terms:** May ENTER create a Google candidate account and allow platform use without an explicit Terms acceptance at registration? If so, what is the enforceable basis and how should the Terms describe it? The proposed Terms accurately state that no acceptance is recorded; they do not assert click-to-accept.
2. **18-plus and India:** May ENTER operate the adult-intended, India-focused Google registration flow without collecting or verifying age or registration country at signup? What controls are required now and before the later DPDP provisions take effect? Google OAuth supplies no age or location proof to ENTER.
3. **Personal-data basis and notice:** Does the unchanged journey provide a lawful basis and adequate notice for the limited registration data collected before entering the platform? If consent is required for any particular processing, identify the actual affirmative action and prior notice; do not treat Google identity verification or a Privacy Policy link alone as consent.

The v1.6 WhatsApp decision approved removal of the visible signup notice for v1.6 documents. Its notes said the backend recorded acceptance, but the original code did not create Terms or age acceptance records. It does not authorise changed v1.9/v1.7 document hashes or cure that evidence discrepancy. Do not copy its decision time or imply it approved this request.

**If qualified review finds that any mandatory requirement cannot be met with this exact journey, please reject the no-notice registration mechanism.** Approval must not be interpreted as permission to invent a declaration, bypass a safeguard, or change the candidate UI without a separate decision.

## Relevant legal timing for review

India's [DPDP Act commencement notification](https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf) sets sections 3–5, most of section 6, and sections 7–10 to commence 18 months after 13 November 2025. Those provisions include notice, consent and child-data safeguards. The [DPDP Rules notification](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf) similarly delays Rule 3 notice and Rule 10 child-data provisions for 18 months. This timing does not itself authorise the current mechanism or waive other applicable law or ENTER's existing approved registration requirements. Qualified counsel should decide whether the proposed journey can be used now and how it must change before those provisions take effect.

## Activation condition

No production activation from this request alone. Only an actual decision by the authorised approver, documented legal resolution of the questions above, an approval record pinned to these exact document and review-manifest hashes, and passing local and staged release gates can authorise a separate deployment. If the decision is conditional or negative, the registration gate remains closed. Previous pending v1.7 and v1.8 requests are superseded by this consolidated request; historical published documents and evidence are retained.
