# Correspond implementation and API contract

## Bounded refinement increment (Gemini primary, off by default)

Implemented: opt-in Gemini REST layout assistance, a clearly labelled local deterministic layout,
protected fact-block validation, durable SQLite proposals and append-only review transition events,
and a per-draft UI queue with comparison, apply and discard. Existing routes and export-only semantics
are unchanged. **Approval does not submit an application or send an email.** Gmail OAuth, Gmail/SMTP
delivery, approval-triggered submission, automatic follow-ups, background workers and provider
failover are all deferred. No cloud request has been made to validate this increment.

The inherited `config/settings.yaml` model and all inherited credentials are deliberately ignored.
Its `gemini-2.0-flash` is retired; the adapter blocks Gemini 2.0 model IDs. There is no default model,
automatic upgrade, `.env` loading, account connection or credential discovery. Set environment
variables in the launching process only, after choosing a currently supported structured-output model
and an acceptable budget:

```sh
export COLD_MAILER_LLM_PROVIDER=gemini
export COLD_MAILER_LLM_MODEL='<explicit supported model ID>'
export GEMINI_API_KEY='<your key, never commit it>'
export COLD_MAILER_LLM_DAILY_LIMIT=1
export COLD_MAILER_LLM_ENABLED=true
```

Do not enable cloud until cost and data-sharing terms are acceptable. No spend cap was supplied:
cloud stays disabled in this checkout, with no model/key/limit configured. A request-count cap is
**not a monetary cap**. The cap must be explicitly set from 1–20 requests per UTC day, across this
database, counting failures, discarded/stale attempts and interrupted requests. Reservations are
atomic before network access. Multiple databases bypass a shared cap; no global billing control is
claimed. Each request has at most 8000 body characters, 40 blocks, one candidate, 1024 output tokens,
a 15-second socket timeout and a 32 KiB response read limit. There are no retries or redirects.
Provider error text, keys, endpoint response bodies and prompts are never returned or logged by
this adapter. The status endpoint never returns the model, key or endpoint configuration.

The injected adapter seam is `status()` plus `plan(blocks)`; Gemini is the only implemented remote
adapter. Unknown provider selections disable cloud. OpenAI-compatible transport is deferred rather
than introducing a second untested integration. Local mode works even when cloud configuration is
missing or broken, but cloud failures never silently switch to a fake AI result.

### Protected wording and human review

This is a narrow humanizer-style **ordering and spacing pass**, not unconstrained rewriting,
style imitation, an AI-detection bypass, or automated fact verification. Without a writing sample,
the requested voice is professional, concise and neutral. The first two and final three paragraphs
remain pinned and unchanged; only intervening paragraphs are eligible. Non-URL middle paragraphs
are split at sentence boundaries into immutable blocks. Every block must appear exactly once, using
strict integer IDs in a complete permutation and an allowlisted compact/spaced layout. No model
prose, claims, rewritten subject, sender or recipient can be applied. The plain local renderer
reconstructs text exclusively from saved blocks. Manual bodies shorter than six paragraphs or beyond
the limits are rejected instead of falling back to unconstrained generation. Template shaping is a
layout convention, not proof of factuality: manually entered falsehoods and embedded instructions
can remain in preserved blocks. Review all claims and contextual meaning/order yourself.

For each cloud request the user must confirm saved facts and explicitly consent to sharing **middle
blocks**. The full profile, original subject, recipient/provenance and pinned greeting/signature/
opt-out are not transmitted. Any personal data manually inserted into middle blocks *is* shared.
Blocks are serialized as untrusted data, isolated from system instructions; there are no model tools
or fetch operations. The structural validator is the enforcement boundary, not prompt compliance.

### Refinement API

All routes below use the existing strict, extra-forbidden payload handling, no-store responses and
same-origin middleware. Credentials cannot be provided via JSON.

- `GET /api/outreach/refinement`: sanitized `{provider,enabled,available,daily_limit,message}`.
- `POST /api/outreach/drafts/{id}/refine`: `{revision:1,mode:"local",facts_confirmed:true}`;
  cloud additionally needs `mode:"cloud",share_facts:true` and explicit enabled configuration.
  Returns a proposal without changing the draft. Wrong types, missing confirmation and unknown fields
  fail closed. Provider failures return a persisted proposal with `status:"failed"` and a safe code;
  disabled configuration or consent failures return 503 without reserving a call.
- `GET /api/outreach/reviews`: `{reviews:[...]}`, latest 100, with `id,draft_id,revision,mode,status,
  body,error_code,created_at,updated_at,events`. Each event contains only status and timestamp.
  Proposal bodies are private content in the existing protected local database, not diagnostic logs.
- `POST /api/outreach/reviews/{id}/decide`: `{revision:1,action:"apply"}` or `action:"discard"`.
  Applying requires a ready proposal tied to the exact current source revision and a nonsuppressed,
  nonrejected draft. Apply atomically creates a new **unapproved** revision, even for identical output.
  Separate exact-revision approval is still required before `.eml` export. No apply action sends.

States: `pending → ready|failed|stale`, then `applied|discarded` as applicable. Draft edits, rejection
and suppression make outstanding proposals stale on completion or the next queue read. Stale
proposals cannot apply even before that read. One pending/ready proposal per draft is allowed.
Double application and stale approvals fail with 409. The HTTP request performs generation
synchronously outside a SQLite write transaction. On process interruption the durable pending row
remains visible with an interrupted-request warning; explicitly discard it to unlock a new attempt.
There is no automatic recovery/retry. Discarding an in-flight proposal does not cancel billing,
but the late response cannot resurrect or apply it. Events are local review-workflow history, not
a complete mail audit log or tamper-proof ledger.

References: [Gemini generateContent REST](https://ai.google.dev/api/generate-content),
[structured JSON output](https://ai.google.dev/gemini-api/docs/structured-output),
[model deprecations](https://ai.google.dev/gemini-api/docs/deprecations).
The [Humanizer reference](https://github.com/blader/humanizer/blob/main/SKILL.md) informed neutral
wording and fact preservation only; no remote skill or code was installed or executed.

Validation: `python -m unittest discover -s tests -v`, `node --check cold_mailer/web/app.js`,
`git diff --check`; optional `python -m cold_mailer.check_ui` uses temporary synthetic storage and
a short-lived, automatically stopped loopback test server. Do not run it against private storage.

## Product boundary

Run `python -m cold_mailer.main --port 8021` from the `cold-mailing-bot` checkout. It serves its own UI at `http://127.0.0.1:8021/`, uses its own profile and SQLite database, and never imports the inherited root launcher or job-agent server. The only shared-looking Python namespaces are local implementation modules, `engine.outreach` and `api.outreach`; no job-site integration is mounted.

The ignored private profile contains the user's explicitly supplied sender identity and known facts: B.Tech ECE 2025, six months full-time, at least six months internship separately, immediate availability, and supplied GenAI/Python/RAG/FastAPI skills. The public example uses Candidate Name / candidate@example.com; its professional facts are illustrative and must be reviewed for another candidate. Unknown claims are omitted. Editing text is permitted, but edited claims are not fact-checked automatically.

The sender identity was confirmed through the parent's connected Codex Gmail tool. That confirms the Codex connector account only: this standalone backend still has no OAuth grant or reusable Gmail credential.

This is a **local draft workflow**, not an authenticated sending service. A Gmail-looking address selects `provider: gmail`, `provider_status: not_connected`. Unknown providers remain `unconfigured`. `sending_enabled` is always false. The Codex Gmail connector does not authenticate this backend. There is no OAuth callback, Gmail API call, SMTP client, scheduled job, retry queue, bulk action, email-guessing or contact-fetching code here.

## Configure and test

```python
from cold_mailer.server import create_app

app = create_app(base_dir="/private/local-workspace", profile_loader=lambda: profile_dict,
                 db_path="/private/local-workspace/outreach.db")
```

Optional lower-level router factory:

```python
from api.outreach import create_outreach_router

router = create_outreach_router(base_dir=base, profile_loader=load_profile, db_path=database)
```

The standalone entrypoint loads `cold_mailer/config/profile.yaml` if present, otherwise `cold_mailer/config/profile.example.yaml`. It does **not** read the inherited root profile. `COLD_MAILER_PROFILE` overrides the file, `COLD_MAILER_BASE_DIR` changes the private product storage base, and `OUTREACH_DB_PATH` overrides the database. An explicitly configured missing profile returns a friendly configuration error, not a silent fallback. An injected `profile_loader` is useful for tests. The router separately supports `OUTREACH_BASE_DIR` when used directly, and an optional `default_sender_email` argument, empty by default; source code never supplies a real sender identity.

SQLite stores contact provenance, drafts/revisions, approval timestamps, export counts and suppression records. The file is chmod `0600`; newly created storage directories use `0700`. This is not encryption. The database, its journals, private profile override and `.eml` exports are excluded by `.gitignore`. A local backup is the user's responsibility.

## JSON conventions

All endpoints below have prefix `/api/outreach`. Requests are JSON objects. Unknown fields, malformed JSON, invalid enum values and wrong types are rejected. Request bodies are capped at 100 KB. Mutations return the created/updated row directly; creates return HTTP 201. Successful responses and local server error responses use `Cache-Control: no-store`.

Defined domain errors use:

```json
{"detail":{"code":"approval_required","message":"Preview and explicitly approve this draft's current revision before downloading."}}
```

HTTP 422 means validation, 404 an unknown row, 409 a duplicate/suppression/revision conflict or missing approval, 413 an oversized request, 503 an unreadable profile. Shape errors use `code: invalid_request` and a `fields` array of `{field,message}` without echoing request values. Invalid JSON uses `invalid_json`.

## Contacts

`GET /contacts` → `{"contacts":[contact,...]}`. Rows contain `id,email,company,contact_kind,source_type,source_url,source_note,address_type,consent_note,permission_url,created_at,suppressed`; `suppressed` is SQLite 0/1. Create responses omit this derived flag because new contacts cannot be suppressed.

`POST /contacts`:

```json
{
  "email":"careers@company.example",
  "company":"Company",
  "address_type":"corporate_recruiting",
  "contact_kind":"recruiting",
  "source_type":"published",
  "source_url":"https://company.example/careers",
  "source_note":"Listed as the recruiting contact"
}
```

- `address_type`: `corporate_recruiting` (default), or `consented_personal`.
- `contact_kind`: `recruiting` (default), or `team`; no general/private prospect category.
- `source_type`: required `published` or `supplied`. No guessed/scraped option.
- `source_url`: always required; a public-looking HTTP(S) URL without credentials. No URL is fetched.
- `source_note`: optional, single-line, max 1000 characters.
- Personal contacts additionally require nonempty `consent_note` and a `permission_url` documenting explicit permission for **career enquiries**. Common personal-email providers cannot be relabelled corporate to skip this requirement.
- No network lookup verifies an address, source, employment, permission, DNS or deliverability. Treat supplied data as an attestation requiring your manual review. A public email address alone is not consent.
- Email addresses must be single ASCII dot-atom addresses with a dotted domain; Unicode addresses, quoted local parts, recipient lists and display-name syntax are intentionally unsupported. Emails are normalized to lowercase for dedupe/suppression; case-sensitive local-part distinctions are not supported.

## Drafts

`POST /drafts` → new draft in `status: draft`, `revision: 1`:

```json
{"contact_id":"contact-id","role":"Generative AI Engineer","role_url":"https://company.example/careers/ai"}
```

`role_url` is optional. `company` is optional but, if supplied, must match the contact's company. One draft per normalized contact + role is permitted, including rejected/suppressed drafts. Edit the existing draft instead of creating duplicates; there is no repeated-outreach or sequence feature.

`GET /drafts` → `{"drafts":[draft,...]}`. Optional `?status=draft|approved|rejected|suppressed` filters the list. `GET /drafts/{id}` returns the exact current preview.

Draft fields: `id,contact_id,company,role,role_url,dedupe_key,subject,body,sender_email,sender_name,status,revision,created_at,updated_at,approved_at,exported_at,export_count,recipient_email,source_url,source_type,contact_kind,address_type,consent_note,permission_url`.

`POST /drafts/{id}/update` (also `PATCH /drafts/{id}`):

```json
{"revision":1,"subject":"A reviewed introduction","body":"Hello recruiting team, ..."}
```

Editable fields are `subject,body,sender_email,sender_name`. Recipient, role/company and provenance are immutable. A changed field increments the content revision, clears approval and sets status to `draft`, including previously rejected drafts. Identical normalized content is a no-op and does not invalidate an exact existing approval. A stale revision returns `revision_conflict`. Suppressed drafts cannot be edited.

`POST /drafts/{id}/approve`:

```json
{"revision":2}
```

Approval is an explicit **per-draft, per-current-content-revision** action. A sender email is required; headers and body are revalidated. Rejected drafts require an edit before approval. Approval never sends or exports.

`POST /drafts/{id}/reject` takes the same revision payload. Rejection clears approval, increments the revision on status transition, and blocks downloads. There is no `sent` status.

`GET /drafts/{id}/eml` returns `message/rfc822`, an attachment named `outreach-{id}.eml`. It requires current approval and a nonsuppressed recipient, revalidates headers, and increments `export_count`. It includes `X-Unsent: 1` and `X-Outreach-Status: approved-draft-not-sent`. UTF-8 content is MIME-encoded; CRLF/control-character header injection is rejected. Body text cannot create extra MIME headers. No attachments or tracking pixels are added. Mail-client support for editable `.eml` drafts varies; downloading is not delivery or proof of submission.

## Suppression

`POST /suppress` takes `{"email":"person@company.example","reason":"Unsubscribe / do not contact"}`. Reason is optional, defaulting to that value. It upserts a suppression even without an existing contact, revokes existing draft approvals, marks associated drafts `suppressed`, increments their revisions, and blocks new contact/draft creation, edits, approval and export. `GET /suppressions` → `{"suppressions":[{"email","reason","created_at"},...]}`. No automatic or UI unsuppress action exists.

Writes, duplicate checks, approvals and exports use short SQLite `BEGIN IMMEDIATE` transactions. Suppression and export checks are serialized: suppression committed before an export starts prevents that export. Already returned/downloaded `.eml` files cannot be recalled or prevented from being used manually elsewhere.

## Status and standalone endpoints

`GET /stats`:

```json
{
  "provider":"gmail",
  "provider_status":"not_connected",
  "sender_email":"candidate@gmail.com",
  "delivery_mode":"local_drafts_only",
  "sending_enabled":false,
  "contacts":0,
  "suppressions":0,
  "drafts":0,
  "statuses":{"draft":0,"approved":0,"rejected":0,"suppressed":0},
  "eml_exports":0
}
```

`GET /api/health` identifies the standalone product and reports no sending capability. `GET /api/profile` returns only sender identity and whitelisted professional facts, not phone, address, passwords or inherited job-agent settings.

`GET /api/recruiting-sources` returns `{reviewed_at,scope,sources}` from a bundled, manually researched reference file. Each source has `id,company,email,address_type,contact_kind,source_type,source_url,source_note,invitation_summary,role_context,fit_warnings`. No contact is imported or fetched. The UI's **Review & add** opens a prefilled contact form with its attestation still unchecked; only the user's confirmed save can add it. No personal addresses are preloaded.

### Initial official recruiting-source references

- [XRISE AI careers](https://www.xriseai.com/career) explicitly invites resumes at `career@xriseai.com` and lists a Jammu engineering role. Exact experience, work arrangement, salary and company-size fit still require review.
- [Live2.ai careers](https://live2.ai/careers) explicitly welcomes recruitment email at `careers@live2.ai`, including enquiries when a relevant role is not listed. Hybrid versus remote availability, junior eligibility, company size and pay are not verified.
- [Nexshift.ai careers](https://nexshift.ai/careers/) explicitly invites resumes/general career introductions at `hr@nexshift.ai`. Its listed hybrid AI Voice Engineer opening requires 3+ years and is **not** a six-month-experience match; the reference is only useful for a transparent junior-opportunity enquiry if appropriate.

These are verified publication/invitation references, not independent endorsements of the companies, deliverability checks, validated vacancies or guaranteed profile matches. The bundled file records the evidence-review timestamp. Websites can change: re-open the official source before approving outreach.

The launcher binds only `127.0.0.1` or `localhost`; the app validates Host and rejects cross-origin/cross-site mutations. UI assets are self-hosted with a restrictive CSP, no external font/CDN dependencies, no analytics, and no automatic remote requests. Local source/evidence links open only when you click them. The application has no login and is not designed for public hosting or untrusted local users. Do not reverse-proxy or publicly expose it without a separate authentication/security design.

The cold branch's inherited Pages deploy job has a `github.ref` guard permitting only `refs/heads/main` or `refs/heads/master`, including `workflow_dispatch`. Dispatching it on `cold-mailing-bot` skips deployment. No Correspond publishing is configured; publishing needs separate explicit approval and a privacy review. Inherited legacy job-agent files are not part of this product and should also be reviewed before any future public branch push.
