# Application-agent goal audit — active, not complete

Objective: an independent application agent that fills the candidate's actual
details and either performs a separately approved final submission or leaves a
complete application ready for the candidate to submit. Codex may provide model
reasoning during development. The separate cold-mail product must find a
same-company recruiting contact or actual job poster and prepare a factual mail
draft ready for review/sending. Missing facts must be asked, not invented.

## Current evidence

- Actual-DOM fixtures prove compatible known-field filling, independently bound
  repeated employment/education records, explicit correction/answer approvals,
  and a bounded contact → experience → education wizard reaching final review.
- The wizard refreshes the paired profile before each step, caps Next clicks,
  refuses ambiguous/final/cross-origin actions and stops rather than retrying a
  stalled step. Required answers, consent, files and missing history rows pause it.
- Distinct approved text answers can fill repeated fields. Indistinguishable
  repeated question metadata is not saved as one reusable answer for every row.
- Existing attachment/submission fixture regression proves reviewed PDFs and
  one separately approved final fixture click. This is not a real submission.
- Website history-editor fixtures prove confirmation, order, save/sync and
  concurrent-edit protection without JSON exports. Record durations never
  increase full-time years or combine internships.
- Current validation: 341 Python tests and 33 Node tests pass; targeted browser
  fixtures cover history, wizard/refresh controller, text-answer approvals,
  ordinary native/Workday-style fields and the existing attachment journey.
  One earlier research-background assertion failed transiently; isolated and
  subsequent complete reruns passed. No research code was changed to mask it.
- Read-only inspection of the public Live2.ai careers page found a combined
  GitHub/portfolio URL field and a short "why this role" question. Those patterns
  now have grounded handling. The role list failed to resolve in a subsequent
  deadline-bounded inspection. No candidate data, files or application was sent.
- The cold-mail branch separately has same-company public recruitment-invitation
  research, source excerpts, evidence approval and unapproved role-specific
  drafting. Its 55 Python tests and UI fixture passed in the preceding stage.
  This has not established the identity of a named real HR poster or sent mail.

## Still required for completion

1. More independent control of employer repeaters/custom widgets, including
   adding missing history rows without changing existing answers.
2. Integrated retrieval/attachment of approved per-job PDFs, with source/job
   bindings intact and without requiring manual receipt/file exports.
3. Full-navigation recovery and broader actual employer/ATS verification, beyond
   same-document wizard fixtures. Preserve login/CAPTCHA/manual handoffs.
4. Grounded model-assisted interpretation for remaining fields. The current
   composer is local deterministic code, not a permanent live Codex or paid
   Gemini endpoint. Do not label it an autonomous LLM service.
5. Real supervised trials using the user's approved counter-target 3+ year roles
   only as tests. Do not silently weaken India/full-time/location/experience
   discovery preferences or submit unreviewed applications.
6. Verify an actual same-company recruiting contact/poster and a candidate-bound
   mail draft, not just synthetic email fixtures. Never infer an HR email or
   treat a general careers mailbox as a verified named poster. Sending remains
   individually approved and outside unattended execution.

Code stays local on `gemini`; cold outreach stays on `cold-mailing-bot`. No main
merge, deployment, remote push, real submission or email sending is authorised
by these test results. The goal must remain active until the requested end state
has authoritative real-workflow evidence.
