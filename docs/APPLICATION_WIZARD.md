# Bounded application-step assistance

Open the extension and expand **Assist through supported application steps**.
Approve the displayed scope and click **Complete supported steps**. This is an
explicitly approved execution loop, not a page that merely lists plans:

1. Refresh the paired saved profile. Changed/unavailable facts pause execution.
2. Fill compatible empty, high-confidence profile and confirmed history fields.
   With the separate row-creation checkbox, then add missing confirmed rows
   only in supported numbered native history sections (at most five per run).
3. Check required/invalid native controls and unsupported required widgets.
4. Advance one unambiguous Next/Continue control only if the current form is
   valid and an accessible progress list proves an upcoming step exists.
5. Wait for a real step-identity change, refresh profile again, then repeat.
6. Stop at final review, missing answers/documents/consent, a record-row gap,
   changed URL, access challenge, ambiguity, repeated/stalled step or five clicks.

The runner never clicks final Submit, does not check consent, never deletes
history rows, and does not convert unknown values into guesses. Employers can
autosave entered facts or receive partial data when Next is clicked. Stop cannot
undo an already completed click or an employer autosave.

## What is supported and tested

The actual-DOM fixture is a deliberately unsuitable senior-role application,
not a discovered vacancy or an attempt to relax discovery filters. It runs through
contact → employment → education and reaches a visible final Submit control
without clicking it or agreeing to consent. Separate cases prove missing-answer
pause/resume, absent progress, cross-origin action refusal, click limit, stalled
step no-retry and missing history rows. No real employer traffic occurs.

The separate repeater fixture tests explicit opt-in creation for employment and
education, including an initially empty employment section. Only uniquely scoped
`workExperienceSection` / `educationSection` containers with native type-button
Add Experience / Add Education controls and contiguous numbered rows are
supported. It preserves existing values, keeps internships separate and refuses
unconfirmed preceding records, duplicate Add controls, unknown scopes,
submit-type controls, unexpected row identities and stalled additions. Stop or
URL changes after a click prevent further filling. It never retries a failed
Add click. These are representative fixtures, not verified live Workday coverage.

The UI controller test mocks Chrome injection while testing explicit approval,
one-step execution, profile refresh before each step and changed-profile pause.
Existing attachment/final-submit regressions remain separate. No fixture result
is evidence of a successful real application.

## Keep assisting through verified page reloads

Connect the local saved profile, grant browser access to the employer site, then
select **Keep assisting across verified same-application page reloads** alongside
the main step-assistance approval. Row creation remains a separate optional scope.
The background runner continues even if a full navigation destroys the on-page
panel. Reopen the launcher or toolbar popup to see progress or Stop. No additional
browser permission is silently granted.

- One active, focused application at a time per tab; tab/window focus loss stops
  the run. Permission loss, disabled sites and changed profile revisions pause it.
- At most five reserved Next attempts and five added history rows across the
  entire run, with a 15-minute approval lifetime. Attempts are reserved before
  clicking, so an interrupted click is never silently replayed.
- A native POST page transition must expose its exact same-origin action URL
  before clicking and land on that URL with the expected accessible progress
  step. A new document alone is not proof of a valid continuation. Unknown
  redirect destinations, JS-driven URL changes and absent/mismatched progress
  remain manual handoffs. Same-document steps must also confirm the next label.
- Only counters, profile revision, origin, document nonce and URL/step hashes are
  checkpointed in private session storage, not profile answers, PDFs or raw
  application URLs. Remaining required question labels may appear in status.
- A worker interruption before the click checkpoint pauses without replay. A
  saved navigation checkpoint can resume only on a verified arrival event.
  Closing the browser clears session approvals; this is not an always-on server.
- Native and ARIA-only required inputs block Next. Typed text alone does not
  prove a required custom combobox selection; unsupported widgets stay manual.

The navigation browser fixture performs actual native POST requests and full
document replacement against intercepted synthetic employer pages. It fills
contact and employment details, resumes across two reloads, reaches final review
and leaves consent/Submit untouched. A wrong-step response stops before entering
further facts. Chrome transport is bridged in that fixture, not an installed
service-worker lifecycle test. Separate Node tests cover budget, approval,
permissions, expiry, focus, stop/concurrent-start races, interrupted execution,
forged checkpoints and hashed storage.

An additional **installed unpacked extension** regression verifies the actual
MV3 worker, isolated-world injection, Chrome runtime checkpoint messages and
`tabs.onUpdated` events across those two native reloads, without manually pumping
the runner. It also rejects a wrong next-step response. Only the profile/API,
employer documents and granted fixture origins are synthetic; it does not grant
permissions or install/update the extension in your normal browser profile.

## Boundaries and next work

### Approved PDFs in the same run

1. Approve the current resume/cover-letter pair on the local website.
2. On the application step with upload fields, click **Preview approved PDF
   uploads for this step**. A single exact matching approved set is selected
   automatically. Multiple sets or a different listing/form URL need your
   explicit choice and same-company/role binding in the existing PDF panel.
3. Review the company, role, exact filenames, byte sizes, hash prefixes and native
   field labels. Previewing does not download-to-disk or upload a file.
4. Check the separate upload approval and normal step-assistance approval, then
   start. The runner fills known details, optionally reuses approved answers,
   privately retrieves/verifies the PDFs and attaches them to those exact fields.
   It continues supported steps but never final Submit.

This preview expires after two minutes and applies only to the current document,
URL, profile revision and visible native fields. It does not authorise future-page
uploads. A later upload step needs a new preview/approval, not a guessed binding.
Only uniquely identified native inputs in one form are bundled. Multiple matches,
combined resume/cover labels, changed fields/forms/headings and existing files
are not guessed or overwritten. Individual upload review remains available.

Each of at most two attempts is checkpointed before file insertion. Approval is
rechecked against the backend for each PDF; revoked/stale/tampered artifacts stop
the run. Stop, expiry and navigation prevent delayed uploads. A lost response or
partially successful pair is never automatically retried. Session storage contains
only an opaque plan reference/counters, not PDF bytes, filenames or receipts.
The preview itself is worker/page memory only, so a worker restart needs a new
preview rather than replaying an upload.

“Attached” means the native FileList was set; employer/server processing is still
unconfirmed. It never means submitted. A full installed-extension/private-API
fixture fills known facts, approved essays and two genuine generated PDFs to
final review, with Submit untouched. Revoking the second PDF preserves the first
and pauses before the second. Native-bundle tests also verify cross-variant token
isolation, changed widgets, no replacement and challenge/manual handoffs.

### Exact saved-profile dropdown/autocomplete choices

The separate **Select exact saved country/city/education and confirmed-history
values** scope is off by default. It enables unique linked options for high-
confidence country, state, city, degree, institution, field-of-study and phone
country-code matches, plus explicitly confirmed structured-history entries.
It does not select radios, salary/visa/consent answers or unknown facts.

Only the field's uniquely associated listbox is searched. A link first created
by the approved focus/input action is supported; subsequent link/label/role
changes stop selection. Disabled, duplicate, nested or unrelated options and
submit/reset/navigation actions are rejected. Multiselect menus/chips are not
treated as one saved value. Existing text or selected displays are not replaced.

Typing a search query or clicking an option is not sufficient success evidence.
The adapter checks committed selected display/ARIA state, allows a short bounded
render wait and never repeatedly clicks an option. React-style single-value
displays are recognised only inside a visible, unambiguous one-combobox control.
History identity guards read these displays even when the text input is empty,
preventing one employer/school's details from filling another row.

Compound country/dial labels such as `India +91` require both separately saved
country and phone-country-code facts, and a unique owned option. No calling code
is invented from residence, and a shared code alone does not choose a country.
The pattern was observed on a public senior-role application during a normal
options-only inspection: no personal values were entered, answer chosen, file
uploaded or verification bypassed.

A committed value can still leave a menu open. Status preserves the real filled
count, but Next and further answer/PDF tools pause until the menu is closed rather
than clicking through it. Unconfirmed query text stays a manual widget issue,
not a missing fact that remembering an answer could magically fix.

26 actual-DOM test methods (with subcases) cover these rules. The installed full
private-API regression now joins native facts, dynamic country/dial autocomplete,
a degree dropdown, approved essays and both genuine PDFs to final review without
clicking Submit. All employers/profile/API data in that regression are synthetic.

### Previously approved text answers

The separate **reuse only text answers I already approved** checkbox enables
background assistance and exact-context answer reuse. It is off by default.
Known profile/history fields fill first, then eligible empty plain text fields
are scanned through the paired private answer API. Only a unique question with
an explicit earlier candidate approval for this exact application and unchanged
profile/confirmed facts/job evidence can be reused. New factual drafts and
unknown answers remain unapproved; sensitive decisions never enter this path.

When required questions remain, **Review remaining text questions** opens the
existing grounded-answer editor. Review or correct each proposed answer and
explicitly approve it, then restart bounded assistance with reuse enabled.
No exported answer files, guessed facts or paid model calls are needed. This
does not make the deterministic composer a permanently connected Codex model.

The worker refreshes the approved draft immediately before filling, verifies
the current tab/document/profile and never overwrites existing employer values.
Forgetting an answer or changing its evidence prevents stale reuse. Custom
comboboxes, autocomplete/datalist controls and widgets that change after scanning
are not treated as plain text answers. They still need a supported widget
adapter or your action.

Status reports reused-answer counts and remaining required labels. Merely
finding Submit does not mean the application is ready: `ready_for_manual_review`
is false while native/ARIA-required answers or confirmations remain. Consent and
final submission remain yours even when every mandatory text field is filled.

An installed-extension regression uses a genuine temporary paired answer API,
candidate-approved fixture memory and a deliberately unsuitable senior-role
form. It first reuses one approved answer while leaving a new proposal empty;
after explicit correction/approval it fills both required essays, with all
mandatory fixture fields complete and final Submit untouched. Disabling reuse
leaves both essays empty. These are synthetic employer/profile facts, not a
successful real application.

Without either background option, same-document/SPA assistance still pauses on URL
changes. The optional background mode supports only the verified native and
same-document transitions described above. Unknown history layouts, required
custom widgets, login, CAPTCHA, uploads without approved
documents and ambiguous controls require user action. Draft remaining text
answers using the grounded-answer panel, fill/review them, then restart bounded
step assistance. Existing nonempty employer answers are never overwritten.

## Reviewed screening answers

Remaining ordinary text questions also offer an optional **Active Codex
assistance** development bridge. It selects confirmed evidence blocks or asks
for missing information; it cannot invent new prose/qualifications or grant
fill/submission approval. An active chat must handle the private expiring task.
It is not a permanent background model connection. See `ACTIVE_ASSISTANT_BRIDGE.md`.

Open **Review remaining answers** after known-field filling. Compensation and
work-authorisation each have a separate default-off inclusion checkbox. These
scopes create proposals only: confirm each factual answer, then separately
approve entering the reviewed answers into the current application.

Work-authorisation and employer-sponsorship proposals require an explicitly named
country in the question and a matching saved country scope. India permission is
never a global answer. Missing or conflicting current/future sponsorship facts
ask for confirmation; compound declarations, citizenship/visa-type questions,
demographics and unsupported controls remain manual. Supported native Yes/No
radio groups and selects use exact unique options. Existing selections stay intact.
Every screening answer needs fresh approval on each scan and is not remembered
as a reusable answer rule. Changing either inclusion scope cancels its preview.

Opted-in screening and compensation also support finite, uniquely owned native
text-input comboboxes. Scanning may focus/open a linked listbox to read its
choices, but never types a search query or chooses an answer. After separate
answer approval, the exact reviewed choice is clicked once and must produce a
confirmed selection with the menu closed. Duplicate, replaced, unowned,
multi-select, nested, actionable or changed options require manual completion.
An unconfirmed click is not success and is never automatically repeated.

Required validation proxies in a uniquely owned select shell report the actual
question label rather than an extra unlabelled question. Their invalidity still
blocks progression even when a selected display is present. Ambiguous proxies
remain separately visible; no native validation is suppressed.

After filling, restart bounded step assistance to continue. A synthetic wizard
regression proves it pauses at required screening, resumes after individually
approved answers, and reaches final review without ticking consent or clicking
Submit. This is not evidence of a live employer submission.

Generic browser/ATS coverage, additional history layouts, broader approved
document controls and real-employer trials remain active goal work. This does
not establish an unrestricted autonomous agent or complete the overall goal.

Approved native PDF bundles also support one explicit open application dialog
without a native form. The same scope and role/requisition identity must survive
preview, preparation and each attachment. A changed role, requisition, replaced
scope or closed/reopened native dialog requires a new preview and approval;
ordinary known-field filling and first-upload status messages do not invalidate
the second file. Upload processing remains unconfirmed and final Submit stays
separately approved or manual.

## Employer validation and dependent fields

Step assistance waits for the current application scope to stop declaring
`aria-busy` and remain mutation-quiet before inspecting readiness. It requires
at least 400 ms of observation and 300 ms without a relevant change, with a
2.5-second bound per check. A busy ancestor also blocks navigation. Changes in
unrelated sibling widgets do not restart a form's quiet window.

Known facts are rechecked after dependent controls render. At most three
additional same-step fill passes may enter newly revealed high-confidence saved
facts (or separately enabled profile choices). Existing employer answers remain
untouched; unknown required answers still require candidate input. Repeatedly
appearing fields, persistent processing and cancellation pause rather than loop.
Already attempted mappings are not retried during these rechecks; ambiguous
same-label follow-up fields require review instead of another blind attempt.

The readiness guard remains active while the background navigation checkpoint
is accepted. A changed scope, busy state, field or control prevents the click;
an already reserved Next attempt is not replayed. Final-review detection also
reports employer processing instead of declaring the page ready.
Native value, checked-state, validity and file metadata changes are checked even
when employer code changes a property without dispatching an event. These
transient snapshots remain in the page runtime and are not logged or persisted.

This bounded observation is not a claim to detect arbitrary pending network
requests or arbitrarily late conditional rendering on an employer site that
provides no busy signal. Review the final employer page; no validation is
suppressed and no submission is performed by this flow.
