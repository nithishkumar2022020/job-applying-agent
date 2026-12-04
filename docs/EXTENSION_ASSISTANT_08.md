# RoleAtlas application assistant 0.8

## Using the assistant

1. Reload the installed unpacked extension in `chrome://extensions` or `edge://extensions`, then reload the employer tab. If using a ZIP installation, replace it with the new archive first. Updating repository files alone does not update a separate downloaded copy.
2. Open the toolbar assistant once. Connect the existing website profile under **Settings**, or retain/import an offline profile. Existing connections, learning records, document approvals and application history are not migrated or deleted.
3. If website access is missing, choose **Enable on this site**. Existing granted HTTPS access is reused; no new mandatory all-sites permission is added. Detection is registered for browser-granted host patterns, including previously approved sites. A site can be paused independently.
4. On a careers page, a compact launcher appears. On a detected visible application form it expands into an isolated on-page assistant. It does not depend on `chrome.action.openPopup`, open new tabs/windows or steal focus. Minimise it with the launcher; × pauses it for the current page.
5. Choose **Fill saved details** for a deliberate known-fields pass. Alternatively enable the disclosed **Fill saved details when approved-site forms appear** preference. That preference is off unless explicitly enabled; employers may autosave entered values.
6. Read the filled count, required missing answers and controls needing review. Required questions are shown first; optional questions are collapsed separately. If connected, explicitly approve a fact/mapping before saving it. Known compatible details are not blocked by unanswered questions.

## What fills and what does not

- The known-first pass is limited to high-confidence, compatible, empty contact/address, supported education and explicitly scoped full-time experience/notice fields. It never overwrites employer answers.
- Native text, email, phone, URL, textarea, number and uniquely matching native select controls are supported within the existing matching rules. Numeric units, step/range, date meaning, option uniqueness and GPA scales are checked. Six months is never rounded up to one year, nor substituted for skill-specific or internship experience.
- A current-city suggestion formatted as `City, State, Country` can match only when all three components match saved facts and the option is unique. Missing state/country, duplicate options, a different country or a merely similar city name do not qualify. Custom menus retain explicit review and linked-option checks. This fills residence, not a preferred job location or relocation commitment.
- Invalid units/steps/scales and values incompatible with an existing control are labelled **controls needing review**, not repeatedly asked as missing profile facts.
- Grade fields, dates, uncertain/transformed values, radios and custom menus may require explicit value review even when a saved fact exists. Linked custom controls remain subject to their original supported-adapter checks and separate fill approval.
- Existing saved employer-scoped mappings and exact-application answers remain reviewable proposals; this release does not silently auto-approve uncertain or generated screening answers.
- Resume/cover-letter PDF attachment requires approved artifacts, job/file/field binding and upload approval. Approved PDFs/receipts now load directly from the private website without exports; see `APPROVED_PDF_SYNC.md`. Standard CSS-hidden native file inputs can work through a visible associated upload label. Occupied, explicitly hidden, unsupported custom or target-form-framed controls remain manual.
- Final submission still requires a fresh separate approval. A requested click is not a confirmed application. Next/Apply/Submit are never clicked by the known-fields pass.
- If a native file or an explicit Remove file/resume/cover-letter control appears during a filling pass, assistance stops and asks you to inspect attachments. Employers and other extensions may restore saved documents independently. Existing files are not automatically removed. Detection covers the active pass and a short settling period, not every custom uploader or later background event; always review the employer page before submission.
- Login, CAPTCHA, rate limits, consent, sensitive choices, unverified qualifications and unsupported controls remain manual. No blocker bypass, external AI calls or inferred achievements are added.

## Reliability and privacy

Numbered work and education questions are grouped by their actual history record.
Missing records now ask you to review that entry in website Profile rather than
offer a misleading global current-employer or contact mapping. The private
learning service also rejects global mappings, reusable answers and scalar
profile updates for these history-scoped controls. Confirmed history still syncs
normally; unsupported date/widget explanations remain visible and are not
presented as facts that saving a record can magically fix.

- Only active, visible, focused top-level pages with granted access are processed. Contact-us, newsletter and login forms are excluded from application detection. Generic platform/domain detection is not proof that a particular application is supported.
- Dynamic and multi-step forms are observed through bounded shape changes, including headings and labels. There are at most twelve automatic shape checks per application URL in the detector and worker; unchanged forms do not repeatedly open the assistant. A URL change resets that application's budget. Manual Review fields remains available when the automatic budget is exhausted.
- Automatic input uses native setters without focusing controls. If the user is editing a field, the automatic pass pauses. A deliberate known-first click may fill other compatible controls while leaving the active edit untouched.
- The on-page UI is an extension-origin iframe inside a closed shadow root. A private, short-lived session capability binds it to the active tab and page hash. Arbitrary websites cannot embed the page and load the user's profile. Messages to the page contain counts/labels, not profile values or credentials.
- Private profile refresh and stale/revoked-connection rejection remain intact. Knowledge/profile changes rescan under the user's known-first preference. Diagnostics, pairing, AI controls, permissions and optional activity settings are tucked into Settings rather than the primary workflow.

## What was actually tested

No live employer application was completed, and no real submission or paid-model request was made.

- An actual unpacked extension was installed in an isolated Chrome for Testing profile and exercised against intercepted synthetic HTTPS pages. This covered the careers launcher, on-page iframe, explicit known-first control, existing-answer preservation, six-month numeric handling, GPA-scale mismatch, required/optional/manual separation, dynamic fields, focused-input preservation, background-tab refusal and forged panel rejection. The test forces toolbar popup opening to fail; the on-page workflow still works without requesting it.
- Workday-style native fields and labelled controls were tested with fixtures, including profile save/sync, dates and scale mismatches. Separately reviewed native radio and linked custom-menu adapters were regression-tested. **This does not establish support for every live Workday application or every custom control.**
- Existing synthetic tests cover one-time profile pairing, automatic profile updates, stale/revoked connections, employer/job-scoped learned facts/mappings, exact PDF attachment approvals, and separate final-submission approval/invalidation. Optional questions never block filling known fields.
- Browser-grant reconciliation, active-site rejection and panel capability validation have unit coverage. The native test grants only its fixture host in a temporary manifest; it does not click through the user's real Chrome/Edge permission prompts. Edge and live employer variants still need supervised user trials.

Run the installed-extension fixture regression with:

```sh
.venv/bin/python tests/check_assistant_experience.py --executable '/path/to/Chrome for Testing'
```

Local implementation remains on `gemini`. No merge, push, production deployment or crawler expansion is performed by this extension change. The separately developed upstream bundle is not injected into the assistant runtime.
