# Application workspace contract

Approval-first, local application preparation and human-recorded outcomes. No network,
model, email, browser automation, attachment or submission service is invoked by the engine.
No final click, activity count, document approval or submission attempt proves submission.

## Parent wiring (not performed by this track)

After constructing the existing DiscoveryStore and local profile loader, register:

```python
from engine.application_workspace import ApplicationWorkspace
from api.application_workspace import application_workspace_router

application_workspace = ApplicationWorkspace(discovery, profile_loader)
app.include_router(application_workspace_router(application_workspace))
```

`discovery` is the existing DiscoveryStore instance, not the legacy ApplicationStore.
`profile_loader` is a zero-argument callable returning the current profile dictionary.
It must be a local loader; this service never calls remote providers. No document service
injection or changes to another agent's document contracts are needed.

Load the classic script after `app.js` (not `type="module"`, because it consumes existing
global lexical bindings):

```html
<script src="application-workspace.js"></script>
```

It initializes once on DOMContentLoaded, or immediately if the document is already loaded.
It inserts its own `#applicationWorkspace` surface after `#applications .standard-intro`;
legacy application history stays intact. Uses existing `state`, `api`, `esc`, `$`,
`safeUrl`, `backend` and `showTab`. No CSS or existing HTML edits are required by the module.
It reads saved rows when the live Applications tab is visited; explicit refresh rereads
both saved rows and the selected workspace. Private notes and IDs are not stored in
localStorage, sessionStorage, URLs or global telemetry.

The parent job dialog button should dispatch this exact contract when the human clicks:

```javascript
window.dispatchEvent(new CustomEvent('roleatlas-open-application', {
  detail: {jobId: job.id}
}));
```

Dispatch on `document` also works (with or without bubbling). The module closes an open
job dialog, selects Applications and explicitly creates/gets that job's workspace.
The hook never opens an external portal or records a submission. The module also provides
its own active-job selector, Create workspace button and saved-workspace buttons.

The selected workspace's **Prepare PDFs** button dispatches
`window.dispatchEvent(new CustomEvent('roleatlas-prepare-documents',
{detail: {jobId: selected.job.id}}))`. The Documents module owns the receiver and any
subsequent drafting/approval. This button is disabled for unavailable jobs; it never approves
documents or records a reviewed checklist item.

## API

All routes use `/api/workspace`; success and handled error responses use `Cache-Control:
no-store`. Strict JSON objects reject unknown fields, duplicate keys, invalid types,
control bytes and oversized input. Request body limit: 12 KB.

| Method | Path | Input / output |
| --- | --- | --- |
| GET | `/applications` | Array of complete saved workspace views, newest created first |
| POST | `/applications` | `{job_id: string}`; creates/gets one canonical workspace |
| GET | `/applications/{id}` | One complete saved workspace view |
| POST | `/applications/{id}/events` | `{revision: integer, event: string, note?: string, confirmed?: boolean, idempotency_key?: string}`; returns updated view |
| POST | `/observations` | `{job_url: string, event: string, idempotency_key: string, approval_id?: string}`; independent, unconfirmed extension journal |

Service methods: `create(job_id)`, `listing()`, `get(application_id)` and
`record_event(application_id, revision, event, note=None, confirmed=None,
idempotency_key=None)`. Validation errors are 422, unknown workspaces 404, stale revisions,
eligibility/confirmation/order conflicts 409 and oversized bodies 413. Revision is an exact
nonnegative integer (not boolean); it starts at zero and increments once per appended event.
Notes are at most 2,000 characters; identifiers at most 200 characters. Optional idempotency
keys are 1–100 ASCII letters/digits/underscore/hyphen, scoped to one workspace. Identical
retries including the original revision return the current view without appending again;
reuse with a different payload conflicts. No delete, update-history or submit route exists.

### Fixed events and semantics

- `opened_link`: human records reviewing the official link; merely rendering/opening a URL
  does not automatically record it.
- `fields_reviewed`, `documents_reviewed`, `attachment_reviewed`: separate human review
  checklist entries, not programmatic verification or approval of PDF bytes.
- `submission_attempted`: all four checklist entries must already exist. Outcome becomes
  `attempted_unconfirmed`, never submitted.
- `user_confirmed_submitted`: requires literal `confirmed: true` and a nonblank explanatory
  note. Outcome is `user_attested_submitted`, not verified submission.
- `response_received`, `withdrawn`: also require literal human confirmation and a note;
  they record historical outcomes without pretending to read email or a portal.

Historical attestations do not require a prior attempt: a person may have applied manually
before creating the workspace. Withdrawal is terminal. After submission/response attestations,
preparation cannot reset history. Historical outcome attestations remain possible for archived
jobs, but new preparation/review/attempt records are blocked. Existing identical idempotent
retries remain valid after archival. Notes must not contain passwords, OTPs or sensitive portal
credentials; they remain private local database text, not encrypted storage.

### View shape

`id`, immutable minimal `job` snapshot (`id,title,company,apply_url,source,location`), persisted
`aliases`, `created_at`, `revision`, ordered `events`, four-key `checklist`, `status`,
`available`, `warnings`, `next_action`, `documents`, `submission_verified`, `outcome_source`,
`source`. Every `submission_verified` value is **false**. `outcome_source` is `none` or
`user_attestation`; event sources are `user_recorded` or `user_attestation`.

Views additionally include an ordered `observations` array; human `events`, `revision`,
`checklist`, `status`, `next_action` and `outcome_source` are unaffected by observations.

`status` is `preparing`, `attempted_unconfirmed`, `user_attested_submitted`,
`response_received` or `withdrawn`. Event entries contain `revision,event,note,confirmed,at,
source,submission_verified`. Activity entry counts are never submission counts.

`documents` contains `status,draft_id,links,warning`. The latest saved pair is selected by
`created_at` then draft ID, matching only canonical job IDs or known aliases, never company
name/title or a fuzzy URL. `links` contains relative resume/cover-letter preview URLs.
Recorded status is deliberately not a freshness/integrity claim. The Documents service must
revalidate the exact pair, inventory, profile and PDFs before approval/download/attachment.
This engine does not read PDFs, return document contents or mutate document tables.

## Persistence and boundaries

Four additive SQLite tables in the existing discovery DB: `workspace_applications`,
`workspace_aliases`, `workspace_events`, `workspace_observations`. Canonical identity comes from the existing
`job_identity`; aliases are appended, never reassigned. Identity collisions between two saved
histories reject preparation rather than merge/delete/reset evidence. Event appends serialize
with `BEGIN IMMEDIATE` and compare revisions atomically. Legacy application DB, bookmarks,
job history and extension state are not migrated or rewritten. Discovery's normal local
profile reassessment is used to revalidate eligibility on preparation and on reads.

Preparing an existing workspace still revalidates that the job is active and non-excluded.
Saved archived, excluded or missing jobs remain readable with an explicit warning and their
original job snapshot. Source freshness warnings never become eligibility or submission proof.
Existing server local-access/auth protections should apply unchanged; this router adds no
external identity/authentication mechanism and is not designed for public unauthenticated hosting.

## Optional extension observation contract

`record_observation(job_url, event, idempotency_key, approval_id=None)` is exposed as
`POST /api/workspace/observations`. Only these events are accepted:
`fields_filled_unconfirmed`, `attachment_attempted_unconfirmed`,
`submission_attempted_unconfirmed`. They are extension-reported metadata, never automatic
human confirmations, approvals or portal proof. Unknown fields including PDF bytes, profile
values, filled-field contents, notes, confirmed flags and human revisions are rejected.

Matching scans only immutable URLs of **existing** workspace snapshots using the existing
`canonical_url` normalizer (including tracking-parameter removal). No discovery lookup,
profile load, external fetch or job/workspace creation is performed. URL is at most 2,048
characters, HTTP(S), without embedded credentials or whitespace/control bytes. No fuzzy
host/company/path-prefix matching is used. Ambiguous matching histories return 409.
Before normalization, query keys are percent-decoded (including nested encoding), lowercased
and stripped of punctuation. Keys containing `token`, `secret`, `password`, `email`, `apikey`,
`session`, `auth`, `signature`, `pdf`, `answer`, `profile` or `resume` are rejected with 422,
including blank values and tracking-prefixed keys. Sensitive query values are never echoed
or journaled by this route, even on an idempotent retry. Public requisition parameters such
as `id`, `gh_jid` and `title` are preserved; checks examine keys, not job-title values.
An unmatched URL returns 200 with
`{recorded: false, message: 'Create workspace for this saved job before recording extension observations.'}`.
Nothing is journaled for unmatched requests; that key can be retried after workspace creation.

On success the response is `{recorded: true, application_id, observation}`. Observation
metadata is `id,event,job_url,approval_id,at,source:'extension_reported',confirmed:false,
submission_verified:false`; missing approval ID is represented as null. The approval ID is
only an unverified reference, not proof of approval or a valid document/attachment receipt.
It must be 1–200 ASCII letters/digits/underscore/hyphen when supplied. Idempotency keys are
required 1–100 character tokens with the same alphabet and globally unique within the
observation journal. An identical canonical-URL/event/approval-ID replay returns the exact
original observation. Reuse on another job or with changed metadata returns 409.

This journal is append-only and independent of human revision checks. Even a submission
attempt observation leaves the human workspace status unchanged and never marks submitted.
The UI lists these separately as **Extension-reported observations — unconfirmed**. Refresh
the workspace to read newly persisted reports. Parent integration must narrowly allow this
route only for the registered extension origin, retain existing server access protections,
and emit metadata only after existing approved popup actions; this track does not change
extension code or weaken origin rules. Origin identification does not make a report verified.

## Validation

From the repository root:

```sh
.venv/bin/python -m unittest discover -s tests -p test_application_workspace.py -v
node --check web/application-workspace.js
PYTHONPATH=.:tests .venv/bin/python tests/check_application_workspace.py --executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
PYTHONPATH=.:tests .venv/bin/python tests/check_application_workspace.py --integrated --executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
```

The browser check uses an isolated synthetic app, temporary SQLite, a localhost-only API and
blocks all external requests. It does not import the parent server, touch real candidate data,
open an employer page or submit anything. It checks explicit confirmation, checklist/order,
attempt-vs-attestation, persistence, dynamic hook, escaping, mobile widths and zero localStorage.
Unit/API tests cover strict schemas, privacy, atomic/stale revisions, idempotency, aliases and
collisions, cross-job isolation, read-only document metadata and archived history.

The `--integrated` check uses the parent's actual server, HTML and document event receiver
with temporary synthetic databases and a patched synthetic profile. Background discovery is
disabled and external browser requests are blocked. It exercises the job-dialog workspace
button, Prepare PDFs event, fact confirmation, both PDF previews, explicit document approval,
return to workspace, registered-extension origin handling, unconfirmed observation replay,
sensitive-query rejection, unmatched URLs, human-only outcome attestation, reload persistence
and both themes/mobile. It never opens an employer portal or submits a real application.
