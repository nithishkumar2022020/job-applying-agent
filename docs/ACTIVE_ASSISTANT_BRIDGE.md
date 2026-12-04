# Active Codex answer assistance

This is an explicit development bridge to an **active Codex chat**, not an
always-on model service. The backend does not call Gemini/OpenAI or use an API
key. A running chat must pick up the task. The current assistant can act as the
temporary planner without enabling paid provider usage.

## Use

1. Fill known fields, then open **Review remaining answers** and scan.
2. Expand **Active Codex assistance · development bridge**. Explicitly approve
   making the current questions and confirmed evidence available to the active
   assistant, then request proposals. Keep the panel open and tell the active
   chat there is a queued request.
3. The assistant reads the private packet and selects relevant approved fact
   blocks, or asks for information missing from those facts. No new candidate
   qualifications or arbitrary generated prose can enter through this protocol.
4. Review each returned answer, correct it if needed, and approve it individually.
   A separate fill approval enters only approved answers into unchanged empty
   controls. Consent, uploads and final Submit retain their own safeguards.

The form/task expires after at most five minutes. Rescanning, changing scope or
stopping invalidates the local preview and attempts to cancel pending work.
Unavailable requests expire without filling anything. Existing edits are not
discarded when assistance is requested. While waiting, popup answer editors are
locked; cancellation returns to a new scan rather than racing an old proposal.

## Private protocol

All routes are below `/api/agent/answers/assistant`. They retain the existing
paired-extension/local-dashboard access controls. Do not expose this local API
publicly or treat the task identifier as a substitute for access control.

- `POST /request`: `{draft_id, revision, approved:true}` creates/idempotently
  retrieves a task bound to that exact draft revision and fact context.
- `GET /pending`: compact task status; no facts or raw profile.
- `GET /task/{id}`: current status, revisions and expiry.
- `GET /packet/{id}`: eligible questions, confirmed fact blocks and explicitly
  bound job evidence, only while the task remains pending.
- `POST /respond`: `{task_id, revision, plans:[...]}` applies a complete, validated
  batch atomically as **unapproved proposals**, never as filled/submitted answers.
- `POST /cancel`: `{task_id, revision}` stops pending work.

Each plan is exactly `{field_id, action, fact_ids, job_evidence_ids}`. `facts`
selects existing confirmed blocks; `ask_user` has empty ID lists and creates a
missing-information question. Unknown/duplicate IDs, extra prose, unsupported
fields, incomplete batches and stale contexts are rejected. Job evidence is
context/provenance, not a new claim about the candidate. Long answers are not
silently truncated. Salary, work-authorisation and other sensitive controls do
not enter the bridge. No API response supplies permission to fill or submit.

Packets intentionally omit the raw profile, resume, contact fields and sensitive
fact categories. Selected career/project facts may still be personal: the
request explicitly authorises sharing them with the current Codex chat. Tasks
are private durable records; expiry prevents use, not physical erasure.
**Forget this application’s answers** removes matching stored bridge packets as
well as drafts/rules. It cannot retract facts already read by the chat.

## Validation and limits

`tests/check_active_assistant_loop.py` uses synthetic native form controls and a
scripted fixture planner by default. `--interactive` instead prints an ephemeral
loopback task packet and waits for the active assistant to submit its recipe.
The interactive trial selected the retrieval-evaluation project rather than an
unrelated portfolio project, asked for unknown shift availability, and reached
final manual review only after separate fixture-user answer approval. It did
not tick consent or submit, and it used no model API or live employer endpoint.

`tests/check_assistant_bridge_ui.py` tests the real private API and popup assets
with mocked Chrome transport, including late-response cancellation and unsaved
edits. This is not proof that a hosted model or every employer form works. A
permanent provider adapter, if added later, must retain evidence/review checks,
explicit sharing consent and the user's zero-paid-usage restriction.

### Installed-extension trial

An actual Sarvam application exercised the paired extension against the full
running server, not a router-only fixture. This exposed two integration faults:
the outer origin middleware omitted the request/cancel/task routes, and a Stop
operation passed an unserialisable `undefined` Chrome injection argument. The
middleware now permits only the paired request/cancel paths and exact read-only
task paths; packet/respond routes receive no extension-origin CORS grant. The
runtime transport uses a serialisable null argument, with Stop/rescan regression
coverage.

After reopening the popup without reloading the employer page, a fresh request
completed through the active assistant. The installed UI displayed the selected
confirmed facts as an unapproved proposal, with answer and fill approvals still
unchecked. Independent employer-page inspection confirmed the motivation field
remained empty, no resume was attached, and the five previously filled contact
fields were preserved. This validates live draft preparation only: neither a
complete application nor a permanent model connection. Expired requests still
require a fresh scan; their lifetime was not extended for the trial.

Stop transport failures and tab changes are surfaced as unconfirmed cancellation,
not successful stops. The rejected transport cannot poison subsequent explicit
rescans; fresh scans still clear prior approvals and bind to the current page.
The popup fixture covers both failures without touching a real employer form.
