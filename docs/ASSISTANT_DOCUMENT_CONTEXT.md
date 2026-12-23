# User-selected document context

The general assistant can use explicitly selected plain text or Markdown files
for drafting, comparison, explanation and other user-requested tasks. This is
not automatic device, folder, resume-inventory or account access.

## Use

Open **Ask RoleAtlas → General assistant → Attach text for this request**.
Choose at most two UTF-8 `.txt`/`.md` files, at most 16,000 bytes combined.
Review the exact text and filenames, then check the explicit sharing approval.
Send a request such as “Compare these project notes with this selected job.”
Existing model/billing/privacy gates still apply. Files alone never enable AI.

Selection remains in browser memory until sent, replaced or removed. No file
contents are put in localStorage. No arbitrary server-side filepath is accepted.
Binary files, invalid Unicode, duplicate names, unsupported formats and oversized
content are rejected instead of silently decoded, truncated or uploaded anyway.
PDF, Word, images and automatic document extraction are not implemented here.
Export the relevant excerpt as text yourself if needed.

## Scope and retention

Each attachment requires explicit approval. It is context for the current
request, including its bounded reasoning rounds, not authority to invoke tools or
saved proof of qualifications. The model is instructed to identify the filename
when relying on it; live-model fidelity is not yet established. Claims in notes
do not silently become profile facts, job evidence or screening answers.

Files are not automatically reattached to later requests. The existing bounded
recent answers may still mention information derived from them. Chat deletion
removes stored attachment content from both chat turns and queued-request rows;
it does not retract content already sent to the provider or erase unrelated
action/application history. Existing provider data-use terms still apply.

The selected text is retained in the private backend chat database after an
accepted request, including an interrupted/failed request that was recorded.
It is not added to public static job snapshots. Remove files before sending if
you do not want that retention. Switching/new/deleting chat clears unsent
selection and approval. A failed/ambiguous submission retains selected files;
inspect the existing request before trying again rather than sending duplicates.

## Verified scope

Unit/API fixtures test explicit consent before budget use, byte limits, path
rejection, untrusted-source labels, no silent profile mutation, one-request scope,
changed-content request-ID rejection, queue forwarding and deletion. The isolated
browser fixture selects a real text-file payload, blocks sending without consent,
then sends it through the real local API to a fake model, clears the selection,
and verifies the next request has no attachment. Browser theme/width and existing
website-action regressions run in the same fixture.

These checks do not establish live Gemini quality, provider billing protection,
real-account access or support for every document format. The full general
assistant objective remains active.
