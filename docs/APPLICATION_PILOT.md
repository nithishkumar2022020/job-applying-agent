# Application pilot — 30 November 2026

Priority is now accurate supervised applications, before further discovery expansion or cold-mail sending. This is not an unattended agent and no real employer submission has been validated yet. Fixture success is not certification for every ATS.

## Start locally

1. Open `http://127.0.0.1:8011/`. GitHub Pages cannot access the private local workflow by itself.
2. Reload the unpacked extension from the reviewed repository `extension` folder, then refresh the employer tab. The popup should show version **0.7.0**. Previously extracted ZIP folders do not update with the repository.
3. Save the dashboard profile. In Apply assistant, generate a one-time connection code and paste it into the extension's automatic sync section. Thereafter, website saves load automatically with no export/import. Six full-time months sync as **0.5 years**, not full-time plus internship experience. See `AUTOMATIC_PROFILE_SYNC.md`.
4. Open a relevant listing and **Open application workspace**. Create the workspace before optionally recording extension activity. Open the official employer form yourself and complete login/verification manually.
5. **Scan form fields**, inspect proposed values and unresolved fields, adjust supported mappings, update the preview, then separately approve **Fill approved fields only**. Rescan each page or new dependent fields; existing answers are not silently overwritten.
6. Use the workspace's **Prepare PDFs** action. Review and confirm truthful inventory facts, create the resume/cover-letter pair, inspect both PDFs, approve and download their receipt. Editing confirmed facts clears confirmation; stale approvals cannot authorise changed documents.
7. For each supported native upload, choose the exact PDF and receipt, scan/select its field, preview and approve attachment. The one-time sync connection also authorises local approval checks; no manual extension ID configuration is required. Manual uploads remain available when the local connection is unavailable.
8. Review every answer, attachment and consent on the actual employer page. On supported native forms, preview final submission and give fresh separate approval for one click within 60 seconds. Other forms require manual submission. Neither filling nor an attempted click is labelled submitted.
9. Personally observe the employer's confirmation, then record a user-attested outcome with a note in the private application workspace. Optional extension reports remain unconfirmed and never tick human review checklists.

## Boundaries

- Deterministic matching and the final native submission gate do not require Gemini. AI mapping is currently disabled/unconfigured; no model was called or billing enabled for this sprint.
- Local PDF approval/activity integration uses the origin/ID-bound paired credential (or the existing explicit environment allowlist); arbitrary extensions are not authorised. Optional activity is off by default each popup session and sends only action metadata, never answers or PDF bytes. Private URL query keys are rejected.
- Custom widgets, framed/shadow forms, unsupported uploads, ambiguous final buttons, cross-origin targets, CAPTCHA and login hand off to the user. This deliberately means some Workday and other custom ATS flows remain partly manual.
- No fabricated screening answers, salary guesses, demographic choices, consent decisions, automatic retries or blocker bypass. Employers may autosave filled values/files before final submission; cancellation cannot retract those autosaves.
- The inventory currently needs the candidate's factual confirmation. Software tests must never confirm the user's real facts, approve real PDFs or send a real application.

## Next quality gate

Run one user-selected real application with supervision, recording which fields mapped, which needed correction, why a widget was unsupported and whether employer confirmation appeared. Fix observed adapters next; expand one proven form type at a time rather than claim universal compatibility. Separate final approval stays mandatory. Cold mail remains on its own branch, draft-only, with no Gmail sending enabled.

## Regressions

`tests/check_application_journey.py` intercepts all traffic and combines profile filling, two exact receipt-bound attachments, manual consent, changed-field approval invalidation and one synthetic final submission. Supporting fixtures separately exercise mapping, PDF attachment, final submission, popup activity and the integrated dashboard. These do not prove a real portal accepted an application.

Final local checks: **297 Python tests**, **17 JavaScript tests**, **93 synthetic final-submission checks**, **42 synthetic attachment checks**, combined application journey, popup activity privacy, deterministic/AI-fallback filling, document workspace, isolated and integrated application workspace, and live/static research/map/theme regressions passed. The local API was restarted successfully on port 8011 and serves extension 0.4.1. No real application or email was submitted; no provider call, push, merge or deployment was performed.
