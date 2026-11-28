# Field-aware autofill — extension 0.3.0

The extension identifies individual form controls rather than relying on a template for three ATS websites. Deterministic matching and filling happen locally on the user-opened HTTPS page. An optional, explicitly approved AI step suggests profile-key mappings for unresolved fields only. It never fills automatically or submits an application.

## Use

Edit and save your details at http://127.0.0.1:8011/#profile, then use **Apply assistant → Export private autofill profile** and choose that JSON in the extension popup. GitHub Pages is a public read-only snapshot, not the private editor. An unavailable profile shows a local-editor recovery link. Local pages use their own backend origin, ignoring stale saved connection URLs; profile editing and export remain available if unrelated job-feed requests fail. If the local page itself cannot open, start the installed local service first.

Reload the unpacked extension and refresh the employer tab once to replace old injected code. Export/import an updated private profile if you want the additional address, country, institution, portfolio, phone-country-code and explicit full-time-month fields. Older schema-version-1 profiles remain accepted; missing facts remain missing. Then:

1. Open the actual trusted application form and select **Scan form fields**.
2. Inspect each suggested value, its mapped profile key, match explanation and dropdown choice. Strong matches are preselected; uncertain or custom-autocomplete matches require selection.
3. For an uncertain field, choose the right known profile detail using its picker. Select **Update preview with my mappings**; the old approval/token is invalidated. Sensitive/third-party/unsupported controls cannot be promoted this way.
4. Give fresh per-preview approval and select **Fill approved fields only**. Check the actual form, especially autocomplete selections.
5. If choosing a country/degree exposes new dependent fields, scan and approve again. Upload documents and complete remaining answers yourself. Submit manually or use the separate **Final submission — separate approval** preview on supported native forms. There is no automatic Next/Apply/Submit sequence.

## Matching

### Optional local AI mapping

Open **Optional AI mapping assistant → Connect local AI** to request the single optional permission `http://127.0.0.1:8011/*`. No permission is requested or backend contacted on startup. The standard permissions remain `activeTab`, `scripting`, `storage`; no broad hosts or cloud endpoints are granted.

The panel displays `chrome.runtime.id`. Set that installed ID as `ROLEATLAS_AGENT_EXTENSION_ID` in the backend, explicitly enable the agent and configure the provider there, then restart it. Credentials belong only in the backend. A denied permission, disabled/unconfigured service, timeout, network failure or HTTP 403 leaves deterministic matching available. A 403 instructs you to allowlist the ID; this does not authorize access to private profile routes. Status comes from `GET /api/agent/status` and identifies the configured provider/model.

After scanning, explicitly consent to sending labels and metadata to the **configured AI provider (Gemini by default)** and select **Suggest mappings for review**. Each request sends `approved:true`, at most 30 eligible unresolved descriptors (`id`, `label`, `context`, `name`, `autocomplete`, `type`, `placeholder`), and available known profile key names from `ApplyRules.keys` to `POST /api/agent/field-matches`. No profile values, existing answers, page bodies, titles or page URL are included. Labels/context/placeholder text are page-controlled metadata, so review the form before approving disclosure. Requests omit credentials and cannot redirect to another endpoint. No model credentials or cloud calls exist in the extension.

Only empty, visible, enabled, unchanged, mappable unresolved fields are described; blocked fields and expired tokens return no descriptors. Responses are checked against freshly described fields and allowed keys. AI suggestions appear as **unselected options** in unresolved mapping pickers, never as filled values or selected mappings. Select a mapping yourself, update the preview, then give fresh fill approval. There is no freeform answer generation. Changing selections, rescanning, navigation or switching tabs discards pending suggestions. Consent resets on each new preview. AI mapping and filling never click Submit, Next or Apply. A separate final-submission preview can permit one explicit approved click on a supported native form; see `SUPERVISED_SUBMISSION.md`. No unattended/overnight submission authority is granted.

### Deterministic rules

- Recognises name/email/phone/social links, current address, education, graduation year, explicit full-time experience units and notice period. Uses explicit labels, ARIA labels/linked labels, browser autocomplete attributes, placeholders, field names/IDs, fieldsets and nearby section headings.
- Label/autocomplete disagreement requires review. Names inside reference, emergency-contact or manager sections are not matched to the applicant. Current address is not silently substituted for location preferences or country of birth.
- Six verified full-time months can be represented as 0.5 years or six months; inconsistent imported figures are rejected. Internship minima are not exported as exact experience and skill-specific experience is not guessed.
- Native dropdowns use unique exact/canonical matches, with limited explicit equivalences such as B.Tech and Bachelor of Technology, ECE and its full degree-branch name, or Immediate and zero notice days. Experience ranges may be matched only when exactly one explicit range contains the known amount; overlapping ranges stay manual. No rounding to whole years.
- A known national phone number may be derived only from a verified phone prefix. Using it to fit a limited-length input requires review of the site's country-code control. Unknown unit conversions and missing values remain manual.
- Editable ARIA comboboxes receive approved text, then wait at most two seconds for a uniquely matching option in their own explicitly linked listbox. No global option hunting, arbitrary button clicks or form navigation. If selected-state confirmation is unavailable, the result explicitly asks for manual verification rather than claiming success.

## Boundaries

Only visible, enabled, empty controls are eligible. Hidden/transparent controls, disabled fieldsets, existing answers and readonly inputs remain untouched. Scan and mapping resolution do not write form values. Fill rechecks field identity, labels/context, constraints, dropdown options, page URL and verification state. A changed/replaced control is skipped or causes a safe handoff. Preview tokens expire after five minutes and are consumed once; a filling pass is bounded to ninety seconds. An in-progress pass cannot be replaced by another scan; Stop remains accessible after reopening the popup.

File uploads, radio/checkbox groups and consent, salaries, protected demographics, authorisation/visa attestations, identity/security questions and screening essays remain manual. Top-level HTML inputs/selects/textareas are scanned; embedded or shadow-root forms and unsupported widgets are not claimed as supported. HTTPS access is not employer verification: the user must verify the employer and the values before approval. Employers may autosave or otherwise react to input/selection events.

Required permissions remain `activeTab`, `scripting` and `storage`, with only the optional loopback host described above. There is no background updater, remote code loader, automatic submission, login automation or blocker bypass. Changes stay local on `gemini` until separately approved for pushing.

Validation includes synthetic applications on a non-ATS HTTPS domain, phrased/ARIA/camelCase labels, native dropdowns, textareas, linked comboboxes, unit/phone transformations, explicit remapping, conflicting signals, stale options, existing values, reference/sensitive fields, cancellation, preview replay and popup mapping-dirty approval guards. No real employer form or application is used in these tests.

AI integration checks use a mocked local backend, including permission denial, metadata-only payloads, unselected suggestions, invalid keys, backend 403, changed selections and navigation/stale responses. They make no live provider calls.
