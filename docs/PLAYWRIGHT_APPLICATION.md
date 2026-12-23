# Supervised Playwright application runner

The local runner reuses the extension's field, history, widget, upload and wizard
adapters. It opens a dedicated browser, not your everyday browser profile.

## Run

From the repository using the existing Python environment:

```sh
.venv/bin/python -m engine.playwright_application \
  --url 'https://employer.example/application' --approve-fill \
  --browser-executable '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'
```

Use an actual application you intend to fill. Employers may autosave values even
before submission. Login/challenges remain manual. Redirects and ambiguous
interrupted navigation require inspection, never an automatic retry.

Independent optional scopes:

- `--approve-open-application`: open one empty hidden application section using
  one uniquely identified visible "Apply Now" / "Start application" fragment
  link outside any form. The target must contain identifiable name/email fields
  and a separate final control. Existing answers, changed role/link, disabled
  controls, multiple targets or an interrupted attempt stop for manual review.
  Only the proven same-document target/hash is permitted, not arbitrary fragment
  navigation. This does not fill anything or approve uploading/submission; active
  verification remains a manual handoff before normal filling.
- `--approve-next`: at most five supported Next actions; `--max-steps 0..5`
  reduces the budget, which applies per explicit run/continue action.
- `--approve-step-url 'https://employer.example/review'`: allow a specific
  additional same-origin URL for full-document steps (up to five). Native POST
  continuation requires a pre-click checkpoint, exactly one observed POST,
  a new document and the explicitly announced next-step label. Unapproved
  destinations are never auto-filled. Browser-level redirects may occur before
  the runner hands control back; routing is not a network-isolation boundary.
  Wrong or interrupted results stop without replay. Same-URL native reloads
  are also supported. URL approval
  does not silently rebind PDF upload receipts to another page.
- `--approve-history`: add at most five supported history rows per run.
- `--approve-choices`: select supported high-confidence saved-profile choices.
- `--job-id ID --confirm-job-binding`: explicitly bind verified job evidence to
  this application. Company/URL similarity does not establish that approval.
- `--reuse-approved-answers`: reuse ordinary same-question, same-scope answers
  against unchanged facts. Sensitive screening answers require fresh review.
- `--approved-document-draft ID --upload resume --upload cover_letter`: attach
  exactly those approved files to unique empty supported fields. Existing files
  are never replaced. Native selection is not proof of employer processing.
  If the application URL differs from the saved listing, also provide the exact
  `--job-id` and `--confirm-job-binding`; a different job's PDF is never rebound
  merely because its company or title looks similar.

Known fields fill first. Missing information and unsupported widgets are
reported separately. Review corrections in the existing answer workspace.
Press `a` to review each ordinary proposal (or provide a genuinely missing
ordinary answer), then continue filling only those explicitly approved answers.
Sensitive questions remain on the employer page. Press `r` to continue on the
same approved URL without losing the browser.
Press `d` to inspect the generated PDF paths, hashes and warnings in this same
session. `APPROVE DOCUMENTS` approves the exact pair, not upload. A second
`UPLOAD resume`, `UPLOAD cover_letter` or `UPLOAD resume cover_letter` choice
approves only those attachments. No export or runner restart is needed.
Unchanged pairs are reused during the session rather than regenerated on every
answer rescan. Changes to profile, template, inventory or job evidence require
a fresh pair and approval. Delayed/expired answer review rescans instead of
using stale answers or crashing the session.
Controlled action/count events are written to the existing application log;
profile values and provider credentials are not logged.

## Reasoning

Default: **no model calls**. The CLI reuses the existing configured Gemini key
environment-variable name and model from `config/settings.yaml`/AgentConfig.
`ROLEATLAS_APPLICATION_MODEL` or `GEMINI_MODEL` can explicitly override the model;
the standard key variable is `GEMINI_API_KEY`. Then pass all three flags:

```sh
--enable-gemini --share-professional-facts --confirm-billing-disabled
```

Billing confirmation is the owner's attestation, not verification by RoleAtlas.
There is one attempted provider call per process, a bounded timeout, no retries,
no model change and no provider fallback. Only eligible professional facts,
question text and explicitly bound job evidence enter the packet—not contacts,
PDFs or the raw profile. Gemini selects evidence IDs or asks the user; local code
renders proposals. A proposal never approves/fills itself or learns a new fact.
Other providers can implement the same `propose(draft)` contract.

Current Gemini responses may attach an opaque `thoughtSignature` to the single
JSON text part. The adapter accepts this documented metadata without exposing,
interpreting or storing the signature as an answer. Thought text, tool calls,
extra answer prose, unknown facts and incomplete plans still fail closed.
Redacted error codes distinguish HTTP/quota failures, timeout, malformed
response envelopes and invalid evidence recipes; provider error bodies and
credentials are never included in those diagnostics.

## LaTeX and local archives

The private `data/resume-format.json` pins the supplied source and reviewed PDF.
With `compile_resume: true`, each pair freshly compiles that source. Confirmed
skills mentioned in the job can move an existing bullet earlier within the same
work or project list; wording, list membership and ties stay unchanged. Older
compiled drafts remain available for inspection but require a fresh pair and
new approval before upload when the ordering algorithm changes. The role-specific cover
letter uses confirmed facts and the same reviewed preamble/typography. Local
compilation is cached-only, untrusted and time-bounded. Changed templates,
unsafe commands, missing packages or overflow fail for review: no generic
layout fallback, silently omitted content or smaller fonts/margins.

When a supported empty document input appears with an explicit job binding,
the runner prepares a pair for review, not upload. Inventory confirmation is
required; a document error does not block useful known-field entry. A visible
form button explicitly asking to upload a resume or cover letter can also
trigger local drafting when there is no supported native file input. The
runner does not click that button or upload through it.

Set `archive_root` to an absolute directory ending in `job application documents`.
Each draft saves both PDFs, both `.tex` sources and a hash manifest:

```text
job application documents/<Company>/<role-and-draft-version>/draft/
```

Safe company names remain readable; unsafe names receive collision protection.
Snapshots are private and immutable, outside public assets/Git. Generating them
does not mark them approved or submitted. One page is preferred; the supplied
resume can use two pages when needed without shrinking the layout.

## Final approval

The fill/Next loop never clicks Submit. `s` prepares a separate 60-second final
preview. Inspect every answer, attachment and consent yourself, then type
`SUBMIT <exact approved URL>` to authorise one click. Any changed values, form,
attachment, profile, URL, expired preview or replay requires a fresh review.
Required consent is never checked for you. The result remains **attempted,
unconfirmed** until actual employer evidence proves success. No automatic retry.
The wizard's `final_review` state means a final control is present and automation
has stopped, not that the application is complete. Required gaps remain reported
and `submission_readiness` stays `not_verified`.

## Evidence and limitations

`tests/check_playwright_application.py` intercepts every request, using synthetic
facts/PDFs and a mocked provider. It covers known-first entry, SPA Next, missing
answers, document preparation, two approved uploads, answer reuse, challenge
refusal, final-review stop and separate one-use submission approval.
This is not proof of support for every employer or live provider availability.
Further supervised real-world verification remains. Do not reapply to the
already-submitted Sarvam role as a test.

Optional manual integration checks (not enabled in normal CI):

```sh
PYTHONPATH=.:tests .venv/bin/python -m tests.check_playwright_application \
  --latex --live-gemini --confirm-billing-disabled \
  --executable '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'
```

This requires local Tectonic/cached packages and the privately configured key.
It allows one live provider request for synthetic professional facts, compiles
synthetic documents in the supplied LaTeX typography, verifies private company
archives and uploads only to intercepted fake employer forms. It never sends
the candidate's resume or personal profile to the provider and never submits
to a real employer. Omit `--live-gemini` to keep provider calls mocked.
