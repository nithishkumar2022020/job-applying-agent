# Grounded application text answers

This adds a local text-answer drafting path alongside known-fields-first filling.
It is not an unattended application agent or proof that arbitrary employer
widgets and every Workday form are supported.

## Use

1. Start the backend, reload the extension and refresh the employer tab. Connect
   the extension to your saved website profile once using Settings.
2. Under the questions section expand **Draft remaining text answers** and click
   **Draft unanswered text fields** after the known-field pass.
3. Read each proposal and its supporting facts. Missing project facts or
   skill-specific tenure become explicit questions. Enter factual answers.
4. Confirm and approve each answer. It is remembered only for that exact
   application/question and unchanged profile/job/inventory context. Editing it
   invalidates approval until you approve the correction.
5. Give the separate **enter these fields** approval, then click **Fill reviewed
   text answers**. Review the employer page afterwards. This path never clicks
   Apply, Next or Submit. Final submission remains separately approved/manual.

**Forget this application's text answers** removes local remembered rules and
drafts. It cannot erase values already entered on an employer site. Employers
can autosave before final submission.

## Evidence boundaries

- The current engine is labelled `local_grounded_composer`, with zero external
  model calls. Codex supplies development/test reasoning, not a silently running
  permanent LLM endpoint. No hosted-model availability or billing is assumed.
- Saved education/skills/full-time months are used without adding internship
  duration or inventing skill-specific years. Project/history prose needs
  explicitly confirmed, nonsuperseded inventory facts. Stale profile-derived
  facts are excluded; confirmed projects survive unrelated contact edits.
- Optional job evidence requires an existing active non-excluded job ID and
  explicit form/job binding. Company boilerplate is excluded from alignment.
  The initial extension UI uses profile/fact context, not guessed job ownership.
- Edited text is user-attested, not independently verified. Changed wording
  clears inherited citations instead of misattributing the correction.
- Salary, sensitive screening, declarations, consent, passwords, CAPTCHA, files
  and unsupported/structured controls remain separate/manual workflows.
- This adapter supports visible top-level native text inputs/textareas. Custom,
  framed and shadow-root text controls still need explicit handling.

## Interfaces and tests

- `POST /api/agent/answers/draft`: `{form_url,fields,job_id?,binding_confirmed?}`.
- `POST /api/agent/answers/approve`: `{draft_id,revision,field_id,answer?,truth_confirmed}`.
- `GET /api/agent/answers/draft/{id}`: rejects changed context and expired drafts.
- `POST /api/agent/answers/forget`: `{form_url}`.

Access requires a same-origin local dashboard or paired extension. Drafts expire
after 30 minutes; browser plans after 5 minutes. Private answers are stored only
in the existing local DB, not diagnostic logs/public snapshots. No credentials,
model configuration, executable plan or submission command is accepted.

Tests cover factuality, corrections, scope/revision/expiry, real pairing/CORS,
and an actual DOM journey using a deliberately unsuitable 3+ year senior sales
fixture. Repeated company fields receive distinct explicitly supplied answers;
existing values and consent stay untouched, with zero submissions. A separate
UI regression uses the real answer API and mocked Chrome injection. These do
not prove autonomous record selection, all Workday controls, or live employer
submission. Those remain active goal work.
