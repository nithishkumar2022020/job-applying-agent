# Field learning and automatic form assistance — 0.7.0

## Use

Reload the reviewed unpacked extension (or download the new ZIP once) and refresh employer tabs. Existing automatic profile pairing remains valid; no profile exports or manual extension-ID setup are required.

On an employer application, expand **Automatic application-form assistant** and click **Enable automatic assistant on this site** once. The browser requests access to that exact HTTPS origin. A persistent, top-level detector then watches for visible application forms and newly appearing steps on that site. It does not read input values, fill fields or submit. Contact/login forms are not intended targets. Disable revokes the setting, unregisters the detector and removes that site's optional permission.

On detection, the service worker checks the approved origin, actual active tab, focused window and granted permission. It attempts the genuine toolbar popup, subject to browser support/policy; a local on-page launcher remains for reopening or blocked opening. Chrome documents normal `action.openPopup` availability from Chrome 127: https://developer.chrome.com/docs/extensions/reference/api/action#method-openPopup. The popup consumes a short-lived tab/URL-hash marker and scans automatically only after a saved profile is available. No private profile or approval UI is embedded in an employer page. Detections are throttled; repeat DOM mutations do not create an endless popup loop. Dormant/sleeping browser processes cannot detect new forms.

## Confirmed learning loop

**Detect → classify → ask → explicitly approve knowledge → rescan/review → separately approve fill → inspect remaining gaps.** A fill can trigger one metadata-only rescan, never another automatic fill. There is no unbounded retry, provider loop or self-modifying code.

The popup's **Questions for you** section distinguishes:

- **Missing known profile fact:** asks for the exact missing information, then saves only the approved missing allowlisted detail back to the website. Already populated facts are not overwritten. Grading, dates and current-employment validation still apply. Derived/uneditable details direct the user to Profile.
- **Unfamiliar field wording:** the user chooses the correct profile key and approves an employer-scoped mapping. Same wording/context/control/choices must match; a correction for one ATS tenant is not taught to another employer.
- **Short factual question:** the user can approve a literal answer for this exact application and question. It is not shared across jobs, changed choices, or employers. Values are never guessed or harvested from completed fields.
- **Sensitive or unsupported control:** explicitly asks for manual handling. Pay, sponsorship/authorisation, demographics, identity numbers, references, consent, attestations and essays are not reusable answers. Unsupported widgets cannot be fixed by declaring them learned. GPA/date answers cannot bypass existing scale/format guards.

Learned proposals are always unchecked and marked for review. Knowledge approval is not fill approval and neither is submission approval. `approved` or `profile_updated` queue status describes saved knowledge, not a filled field or successful application. The actual runtime independently checks constraints, existing values, current URL, control freshness, sensitive contexts and unique options before any approved fill.

The website's Apply assistant includes a local learning queue and **Forget approved rule**. The popup learning toggle is persistent and turns future recording/reuse off; disabling it invalidates the old preview. Profile saves carry ETags so a stale website editor cannot silently overwrite information newly saved through learning.

## Privacy and limits

Learning requires the existing origin/ID-bound local pairing credential. Only bounded unresolved-field labels/context/control metadata go to the local queue; candidate field values and full page bodies are not collected. Email/phone/URL-like label substrings are redacted. The source URL is validated, canonicalised and stored only as scope hashes; credential-bearing/query-secret URLs are rejected. Observations are capped at 30 fields/request; pending history is bounded. Explicitly approved factual answers are private local SQLite data, not encrypted storage, and never enter public snapshots, logs, hosted telemetry or the extension ZIP. No model is trained and no AI/provider calls were enabled.

The new service worker has no backend credential/profile access in the detector path. Existing `activeTab`, `scripting` and `storage` permissions remain; optional HTTPS host capability is added, but no blanket install-time host access or static all-site content script. Dynamic scripts register only on individually enabled origins (maximum 50). No CAPTCHA, login or blocker bypass was added.

## Validation boundary

Tests exercise missing-information prompts and explicit Save, employer-scoped mappings, job-specific factual answers, revocation, stale revisions, sensitivity/camel-case protections, metadata privacy, native guarded filling, dynamic visible-form detection, contact-form exclusion, repeat-mutation suppression and disable. Service-worker popup opening uses mocked browser APIs, including unsupported-browser fallback; synthetic runtime/browser success is not a certification for every Chrome/Edge policy or real employer form.

Release validation: 316 Python tests and 24 JavaScript tests passed, alongside synthetic learning/prompt/save/rescan, dynamic detector (including Workday-style non-form steps), existing mapping/AI fallback, automatic profile sync, profile Save/reload, final approval, combined PDF/application journey and wired application/document workspace browser regressions. No real application, model call, email, push or deployment was performed.
