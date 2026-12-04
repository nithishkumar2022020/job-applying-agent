# Approved PDFs without exports

## Preserve a supplied resume master

A private `resume-format.json` beside the discovery database may select
`resume_mode: preserve_supplied_master`, with repository-relative
`editable_source` and `baseline_pdf` paths plus exact `source_sha256` and
`pdf_sha256` pins. The supplied resume PDF is copied byte-for-byte into the normal
private draft artifact store; the existing factual cover-letter composer still
runs. Runtime drafting never executes LaTeX, downloads compiler packages, changes
typography or silently falls back to the generic layout. Missing, changed,
escaping or invalid sources require a new reviewed snapshot. Alternative test
databases do not inherit the personal format preference from the default DB.

This mode deliberately does **not** tailor or verify the supplied resume's
claims. Its source provenance is separate from confirmed-inventory facts, and
the review UI explicitly scopes inventory selection/omissions to cover-letter
preparation and role analysis. Normal approval still requires reviewing both
PDFs and warnings; attachment/submission remain separate. Selecting, removing
or changing the pinned source makes older automatic document approvals stale
without deleting saved PDFs. Source layout/content edits must first be compiled
and visually reviewed locally, then explicitly repinned. Do not overwrite a
master or reduce font sizes to force one page.

Prepare and review both PDFs on the local website. In the extension's upload
panel use **Find approved PDFs for this application**, choose the approved set
and resume/cover-letter variant, then **Load approved PDF & preview upload**.
No PDF download, receipt JSON export or manual file-picker step is needed.

The extension retrieves bytes directly from the paired private backend, verifies
size/SHA-256/PDF prefix, loads its in-memory fallback controls, scans native upload
fields and prepares the existing upload preview. An exact unique resume or
cover-letter label can select the field; ambiguity still asks the user to choose.
No upload occurs until the existing upload approval is checked and Attach is
clicked. Final submission remains separately approved/manual.

## Job/form URL binding

Some ATS forms use a different URL from the original posting. A base document
approval never authorises arbitrary application URLs. The extension shows the
company/role and requires explicit same-company/same-job confirmation to bind a
different form URL. The backend creates an opaque, two-hour, exact-URL binding
tied to the original approval and document revision. A valid binding is reused
on reopening the same application; other jobs still need a fresh confirmation.

This is candidate-confirmed ownership, not independent proof that a website is
the employer. Revoking the document set, changing confirmed facts/profile/history,
closing/changing the saved job, changing artifact bytes or expiry invalidates
delivery/attachment. Upload approval rechecks the current backend approval even
after bytes have loaded. A revoked file can remain in popup memory but cannot
use its old approval to upload; already-uploaded data cannot be recalled.

All three `/api/extension-documents/{catalogue,bind,file}` routes require a paired
extension or the same-origin private dashboard. Payloads accept only selection
metadata, not file paths, credentials or caller-supplied PDF bytes. PDF bytes are
not stored in extension storage, logs or public snapshots. No Gemini key or
external model call is involved.

## Native control coverage

Visible, empty native PDF inputs remain supported. CSS-hidden native inputs can
also work when tied by native HTML label association to a visible resume/cover
letter control inside a visible form. Explicitly hidden/disabled/inert controls,
duplicate IDs, occupied uploads and unsupported accepts remain excluded. Native
inputs can be inside a native form or an explicit `role=form` container.
Ordinary framework wrapper tags do not make an otherwise native file input
unsupported; the actual target must still be a top-level native input.

A selected Application tab panel can also supply the native application scope.
The panel and tab must each have a unique ID, reciprocally link through
`aria-labelledby`/`aria-controls`, and be visible; the tab must be selected and
named Application. This covers the observed Sarvam/Ashby structure without
treating arbitrary visible tab panels as application forms. Inactive, unlinked,
duplicate or renamed tabs are refused even when they contain a native form.
The exact tab/panel identity is bound into the upload preview, so replacement or
a selection change invalidates it. The additional coverage is synthetic; the
previous Sarvam attachment was performed by active-assistant browser controls,
not this new installed-extension path.

An empty native input is not sufficient proof of an empty employer upload.
Employers may clear native file selection after saving an attachment. Visible
Remove/Delete file, resume, CV or cover-letter controls in the associated upload
group now mark that field occupied. A separately grouped empty cover-letter
field remains available; ambiguous shared groups are conservatively withheld.
Such controls appearing after a preview invalidate attachment availability.
Neither removal nor replacement is automatically clicked. The ordinary-fill
attachment watcher also recognises Delete file alongside Remove file.
Icon-only controls can expose the same explicit removal label through their
native title, as observed on Sarvam. That evidence is shared with wizard status:
an employer-saved file is described as requiring manual verification, not as a
known missing resume. It never waives native validation to click Next or Submit.

Unrelated frames/shadow widgets outside the upload form no longer disable an
otherwise supported native upload. Frames/shadow controls inside the target
form and unresolved login/CAPTCHA checks still hand off. The agent does not solve
or bypass them. Selection, display mode and relevant form/label changes invalidate
an existing preview.

## Evidence and limits

The integrated browser regression uses the actual popup, actual private PDF API,
genuine generated PDFs and an actual synthetic employer file input. It checks
explicit URL binding, byte integrity, no file pickers/exports, no upload before
approval, successful native transfer and revoked-cover-letter refusal. Chrome
injection is bridged to the synthetic page; no real employer receives data.
The expanded attachment regression has 48 checks. Existing final-submission
guards remain separate.

Approved PDFs can also join bounded background step assistance: preview the exact
current fields, separately approve uploads, then start the run. It privately
fetches/checks each PDF without export files or file pickers. The installed
profile/answer/document API regression fills known facts, reviewed essays and
both genuine PDFs to final review; revoking the second upload blocks it while
preserving the first. Native employer processing remains unconfirmed.

The bundle regression has 73 checks, including cross-variant token isolation,
ambiguous/stale fields, expiry, no replacement and manual challenge handling.
Previews do not extend to unknown future upload pages or survive worker restart.
See `APPLICATION_WIZARD.md` for the approval flow.

This removes the export handoff, not final-submission approval. Unrecognised custom
upload widgets, additional history/navigation layouts and real employer trials
remain active goal work.

## Explicit dialogs and role identity

An open native dialog (or rendered explicit ARIA dialog) can contain supported
native file inputs without a nested form. A bundle must stay within one explicit
application scope. Closed, ambiguous, occupied or challenge-protected controls
still require manual handling.

Receipt and approval responses now add trusted company/title metadata from the
approved document draft; legacy receipts remain supported. Explicit role captions
must match when present. Role/requisition captions, hidden requisition IDs,
application scope replacement/reparenting and native-dialog close/reopen invalidate
old upload previews. Relevant metadata outside a native form is also tracked.
Benign profile values, upload status text and selected-option displays do not
invalidate an otherwise unchanged second-file approval.

Twenty-three additional synthetic browser tests cover these boundaries. A reproduced
old failure attached a PDF after the selected role changed; the regression now
refuses that upload. This is not evidence of a real employer upload or submission.
