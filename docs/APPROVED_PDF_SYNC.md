# Approved PDFs without exports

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
The expanded attachment regression has 46 checks. Existing final-submission
guards remain separate.

This removes the export handoff; it does not mean unattended upload/submission is
enabled. Unrecognised custom upload widgets, automatic creation of history rows,
full-navigation recovery and real employer trials remain active goal work.
