# Application release checkpoints — 14 December 2026

The release target is supervised filling through final review, not unattended submission.
An employer form opened, a field filled, an upload attempted and a submission confirmed are separate outcomes.

| Module | Evidence so far | Next observable exit check |
| --- | --- | --- |
| Discovery | Feeds, relevance assessment and a local review queue exist. Today's freshness and alert delivery are not established by the application tests. | Trace one scheduled scan from official source to a relevant full-time India office/hybrid listing visible in the dashboard and an alert; record failures separately. |
| Form entry and deterministic filling | Real Neo4j contact-only trial; offline Workday contact and repeated history checks; approved adjacent dropdown selection tested. | On two employer platforms record expected, correctly filled, preserved, missing and unsupported fields separately. Do not count a CAPTCHA handoff as a completed trial. |
| Ambiguous answers | A live Gemini call with synthetic facts produced reviewable proposals; approved answer reuse tested in the mock journey. | On an approved live trial, distinguish factual suggestions from questions for the candidate. No automatic claims, consent or sensitive choices. |
| Documents | Supplied LaTeX, evidence-based bullet ordering, company-local archive and stale-pair rejection tested. Haptik resume and cover letter each compiled to one page. | Candidate reviews the exact pair for the role; only after separate approval test the matching employer upload and report whether processing was confirmed. |
| Submission and release | Mock journey stops at final review and requires a separate one-use approval. Prior assisted Sarvam submission is not proof of this runner end to end. | First collect a real final-review report. Only for a wanted role and separate explicit approval, attempt submission once and capture the employer confirmation or mark unconfirmed. No automatic retry. |

## Current experiment

Haptik: entry opened, then stopped before contact entry for manual CAPTCHA completion.
Approved scope: saved contact fields only. No next step, document upload, sensitive answers or submit.
After the candidate reported completing verification, the same browser session resumed on
the approved URL. The contact preview returned a token, but filling returned `handoff`,
zero reported fills and zero selected files. No submission was attempted. The session
closed without recording the precise fill-stage reason; this is not a successful trial
or evidence that the CAPTCHA failed. Capture eligible field counts, a redacted handoff
reason and actual value-match counts before closing a future trial session.

Priority: finish the contact trial, compare a second platform, then validate documents and final review.
Discovery verification can run independently. Keep cold outreach outside this release.

**Contact checkpoint passed (14 December):** a subsequent retry exposed a trial-script
bug: an empty profile preview was used as a readiness probe. A profile-free preflight
now checks readiness, while the actual preview and fill still enforce their own
guards. The fresh Haptik trial reported ready, matched all four approved contact
keys, filled four fields and independently read back four matching values. Stopped
for review; no documents or submission. This proves contact filling, not the rest
of the application.

**Whole-form checklist:** adapted the rescan-before-advance workflow from
[Career-Ops](https://github.com/career-ops-hq/career-ops/blob/main/modes/apply.md).
The Haptik-shaped regression confirms that four successful contact fills do
not clear relocation, gender, résumé or privacy consent. On 20 December the
original and alternate Haptik URLs both returned a Freshteam tenant-not-found
page in Edge, despite HTTP 200. No further live fields were entered.

## Celonis trial handoff

Posting: https://job-boards.greenhouse.io/celonis/jobs/7784391003?gh_jid=7784391003

- First trial reported nine fills, but readback later showed only first name,
  last name, email and LinkedIn verified; phone was present but mismatched;
  school, degree and discipline remained empty.
- A later RoleAtlas-run trial again reported nine fields. Readback then
  verified first name, last name, email and LinkedIn, while phone was
  unverified and education fields were empty. Do not count the fill counter
  as proof of persistence.
- Current blocker: phone widget/React state and Greenhouse education controls
  need investigation. The new readback API marks duplicate profile keys
  ambiguous and does not expose field values.
- Checklist remains not ready: country, school, degree, discipline, recent
  employer/title, work authorization, sponsorship, salary, privacy/truth
  declarations, AI-screen consent and Resume/CV need attention. User was asked
  to provide a truthful 60–80 word stakeholder disagreement example and
  approve India/work authorization, no sponsorship and negotiable salary.
  No such answers have been supplied in this chat.
- No document upload, wizard advancement or submission occurred. Current
  browser availability after this handoff is unknown; re-open the role only
  after checking whether the existing tab is still open.
