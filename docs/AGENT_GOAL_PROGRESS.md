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

### Approved-PDF and real outreach follow-up

- Direct approved-PDF delivery now works through the paired backend and actual
  popup, without PDF/receipt downloads or file pickers. Different form URLs need
  explicit same-job binding; current bindings survive popup reopening for two
  hours. Revocation, changed facts/history/job and tampered bytes block use.
- The integrated regression transfers a genuine generated PDF to an actual
  native synthetic employer field, then proves revocation blocks the second
  upload. The expanded attachment regression has 48 checks, including standard
  label-linked CSS-hidden inputs and unrelated off-form frames/shadow widgets.
- Current full regressions: 349 Python tests and 33 Node tests pass. This extends,
  rather than replaces, the preceding wizard/history/answer evidence.
- One actual official-source contact lookup and private draft preparation
  succeeded using a published recruiting invitation. Recipient, target role,
  source excerpt and draft body stay only in the private outreach database, not
  these public code artifacts. The draft uses existing professional facts and
  portfolio, remains unapproved and was not sent. Employer fit remains unconfirmed;
  this does not verify a named HR poster or recommend the vacancy.

### Approved history-row follow-up

- Bounded step assistance now has a separate opt-in for adding up to five
  confirmed employment/education rows across the whole popup run. Existing
  known fields fill first. Added rows must appear with exactly the next
  supported numbered identity; rows are never deleted and existing values
  remain untouched.
- The new 13-scenario synthetic repeater regression passes, including two
  record types, initially empty sections, separate internships, existing-value
  preservation, shared row budgets, unknown/ambiguous scopes, unconfirmed
  preceding records, submit-type Add controls, stalled additions, Stop and
  changed application URLs. No live employer request or submission occurs.
- Existing actual-DOM wizard and popup-controller regressions also pass. The
  controller refreshes profile facts between steps and shares the five-row
  budget instead of resetting it on every step. Native history fixtures are
  representative, not evidence that every live Workday layout is supported.
- The local backend exposes the approved-PDF sync routes; an unpaired catalogue
  request is refused with HTTP 403. No real profile was modified for this check.
- Final rerun: 349 Python tests and 33 Node tests pass. The existing background
  research status/count assertion intermittently reported two rather than three
  decisions on the preceding full run; its five-test isolated suite and the
  subsequent full rerun passed. This unrelated research code was not changed.
  Browser repeater, wizard/controller, 48 attachment checks and integrated PDF
  sync passed separately. The local ZIP contains 29 assets and no private files.

### Reload-safe execution and real-form inspection

- Optional background assistance now persists a private navigation checkpoint
  before each Next attempt. The same five-click/five-row budget spans page
  reloads and the approval expires after 15 minutes. It checks profile revision,
  granted site access, active tab/window and expected step before continuing.
- A native POST continuation needs the exact declared same-origin action URL
  and expected accessible next-step label. Unknown redirects/JS URL changes
  remain manual. No arbitrary-origin or same-domain-only continuation is used.
- Both the bridged actual-navigation fixture and installed MV3 extension
  fixture pass: contact/history fill survives two native POST reloads to a
  visible final Submit, with consent and Submit untouched. A wrong-step arrival
  stops before more facts are entered. Fixtures use synthetic permissions,
  profiles, API responses and employer documents, not real employer accounts.
- 22 worker tests cover quotas, permission/focus/profile changes, Stop during
  awaits, concurrent starts, forged checkpoints, interrupted execution without
  replay, expiry and hashed storage. Full regressions pass: 349 Python and
  55 Node tests. No hosted-model request or paid API use was introduced.
- Read-only inspection of the official LaunchDarkly senior sales application
  (5+ years, deliberately outside the candidate target) revealed ARIA-only
  required controls. Required text, file, checkbox and unsupported combobox
  handling is now tested before Next. A CAPTCHA was present: no candidate
  details were entered, no files uploaded and no blocker bypass attempted.
- The separate cold-mail scanner now excludes accommodation/accessibility,
  fraud-reporting and privacy-purpose invitations even when the address is a
  generic careers mailbox. A fraud-engineering role's genuine resume invitation
  remains eligible. Its 8 recruiter tests and 34 outreach tests pass; no mail was
  sent. The scanner changes are confined to the cold-mail worktree.
- Installed launcher/known-first and actual toolbar sizing regressions also pass;
  the separate chat's 390px popup fix is preserved. The local backend was refreshed
  only while discovery was idle; its extension download now contains all 30
  assets, including the new runner, at manifest version 0.8.1. No remote push,
  merge or deployment was performed.

### Approved-answer learning in the independent runner

- A separate, off-by-default answer-reuse scope now connects background step
  assistance to the paired private answer service. It fills known profile/history
  facts first, then reuses only explicit candidate-approved, unique questions for
  the exact application and unchanged profile/confirmed facts/job evidence.
  Newly composed drafts, unknown answers and sensitive decisions are not approved
  by this setting. Existing API clients keep review-required behaviour by default.
- The installed-extension regression uses a genuine temporary paired API and
  synthetic senior-sales form. One approved project answer fills while a new
  background proposal stays empty; explicit candidate approval then lets the
  next run fill all mandatory fixture fields, leaving consent and Submit alone.
  Reuse disabled leaves both essays empty. No real employer or model calls occur.
- Final draft refresh, profile/document/URL checks, Stop, forgotten/stale answers
  and changed widgets prevent stale filling. Plain-text drafting no longer treats
  custom comboboxes/autocomplete/datalist controls as ordinary answer inputs.
  The assistant links directly to remaining text questions for explicit review.
- Finding a final Submit is not reported as complete required-field readiness:
  status includes `ready_for_manual_review` and remaining required labels.
  ARIA-invalid employer answers also block Next without overwriting them.
- Original approval time and new reuse time are distinguished. Checkpoints store
  counters/scopes rather than essay text or candidate values. The composer is
  still deterministic; this is not a permanently connected Codex model.
- Validation: 361 Python and 65 Node tests pass, including 30 runner tests and
  opt-in answer-service validation. Actual installed answer/API, native reload,
  known-first launcher and remaining-question UI regressions pass. Grounded
  answer/widget-change and native/ARIA-invalid wizard fixtures also pass.
- Installed testing exposed a real concurrent startup registration race. Site
  reconciliation is now serialized per Chrome API instance; concurrent startup
  and later revocation/failure-recovery tests pass. The installed fixture also
  now allows its own bundled extension resources while blocking unexpected
  external destinations; no external-traffic assertion was removed.

### Approved PDFs joined to the application run

- Background assistance now supports a separate exact-field PDF preview and
  upload consent. It uses the existing approved-document selector and explicit
  same-job binding when necessary, then fills known details/approved answers and
  attaches the selected genuine PDFs before continuing supported steps.
- Each preview is bound to the current document, URL, profile revision, native
  element references, form/labels and page heading; it expires in two minutes.
  It does not authorise future-page uploads. Existing files, ambiguous or
  cross-form fields and unsupported controls are never overwritten/guessed.
- Each upload rechecks current private-backend approval and exact PDF integrity.
  Attempts are reserved before insertion, capped at two and never silently
  retried. Worker restart loses the in-memory preview rather than replaying it.
  Checkpoints contain counters/opaque references, not bytes, filenames or receipts.
- The installed extension/private API fixture now proves a whole supported form:
  saved facts, two candidate-approved essays, genuine resume and cover-letter
  PDFs, all mandatory fixture fields filled and final Submit untouched. Revoking
  the second PDF preserves the first upload and pauses before the second.
  This is still a synthetic employer, not proof of a real application submission.
- 73 native-bundle checks pass, including a cross-variant attachment-token defect
  caught during testing and fixed with per-field token/variant/hash checks.
  The 37 runner unit tests cover opt-in upload consent, expiry, URL/profile/document
  changes, partial revocation and Stop during download. Existing 48 attachment,
  direct-PDF-sync, manual-consent/approved-fixture-submission and installed native
  reload regressions also pass. Full suites: 361 Python and 72 Node tests pass.
- The actual popup binding/selection handoff and separate upload-consent controls
  pass; changing the selected documents clears that consent. The idle local
  backend now serves the complete 31-asset extension ZIP. No remote push, main
  merge, deployment, real application or email sending occurred.

### Saved-profile widgets and actual public-form evidence

- An off-by-default per-run scope now selects high-confidence saved profile and
  confirmed-history values in supported linked dropdowns/autocomplete. Dynamic
  popup associations created by approved focus/input are handled without broad
  page-text searches. Required widgets use confirmed selection evidence, not
  merely typed text or an option click.
- Existing React-style single-value and multiselect displays are preserved.
  Company/school identity guards now read rendered selections even with empty
  underlying inputs, so another employer/school's row is not silently mixed with
  the candidate's history. Sensitive/radio choices remain outside this scope.
- Duplicate/disabled/nested options, unrelated or ambiguous list IDs, changed
  links/labels/roles, multiselect menus and submission/reset/navigation controls
  are refused. Delayed rendering has a bounded wait and no repeated option click.
- A committed button selection may leave its menu open. Its true filled count is
  retained, but navigation and downstream answer/PDF tools pause rather than
  clicking through the popup. The regression verifies this safety boundary
  instead of pretending a selected ARIA value is an unfilled field.
- Normal options-only inspection of the official counter-target LaunchDarkly
  senior sales form revealed country/dial labels and an unrelated second country
  list. No personal value was typed, answer chosen, file uploaded or CAPTCHA
  bypass attempted. Compound matching now requires both separately saved country
  and phone-country-code facts, uniquely within the field-owned listbox.
- 26 actual-DOM methods with subcases pass. The installed profile/answer/document
  API fixture includes dynamic country/dial and degree controls alongside known
  facts, approved essays and both genuine PDFs, reaching final review without
  Submit. Python suites pass 361 tests; Node suites pass 75 tests.
- The actual saved profile still lacks confirmed history/current employment and
  salary answers. The saved resume was inspected before asking, avoiding requests
  to retype available company/date evidence. Salary, current/history confirmation
  and India visa-sponsorship questions were queued; no personal facts were guessed
  or canonical profile/approval hashes changed while awaiting confirmation.
- The candidate subsequently supplied compensation preferences and no India visa
  sponsorship. Those facts are saved only in the ignored private profile with
  explicit annual-INR negotiable/range semantics and India-only authorization
  scope. The job-search salary floor is unchanged; no single expected amount is
  invented from a range. Strict validation rejects conflicting fixed/range values,
  invalid currency/period/bounds, invalid country-scope lists and non-boolean
  sponsorship values.
  These facts do not silently bypass per-field sensitive-answer approval.
  Full-time versus internship classifications were clarified; current employment
  still awaits clarification, so existing canonical employment status is preserved.
  After this validation addition, 362 Python and 75 Node tests pass. The idle local
  backend was refreshed; its 31-asset download is current. Private profile changes
  remain ignored by Git, and no remote push or real submission/sending occurred.

## Reviewed compensation answers

- An explicit, default-off scope in the remaining-answer panel now includes
  supported compensation fields. Saved CTC, negotiable preferences and exact
  annual INR ranges produce proposals, not automatic financial decisions.
- Numeric fields require known currency/period. CTC is not treated as monthly,
  base, gross or take-home pay. A negotiable/range preference never invents a
  single expected amount; that field asks the candidate instead.
- Every monetary field requires fresh candidate review, including after a prior
  approval. Salary answers stay in private drafts and are not stored as reusable
  question rules. Changing the scope cancels the scan and clears approvals.
- Native select choices must uniquely match the approved employer option.
  Changed constraints/options, occupied fields and cancelled scans refuse filling.
  No consent, visa, banking answer or final submission is inferred.
- Employer-side execution receives only approved field answers and application
  URL, never the private evidence/context inventory. Background generic-answer
  reuse explicitly excludes fresh-review financial fields.
- Validation: 390 Python tests and 76 Node tests pass. Actual private API/popup
  transport tests and a synthetic employer salary-control browser test pass.
  The installed-extension whole-run fixture also passes through known facts,
  approved essays and two genuine PDF uploads to final manual review; revoked
  second-document approval preserves the first upload and blocks the second.
  These are synthetic applications, not proof of a live employer submission.
  Existing resource-cleanup warnings remain in the Python suite.

## Reviewed country-scoped screening

- A separate default-off work-authorisation scope now proposes supported native
  Yes/No text, select and radio answers from explicitly country-scoped saved
  booleans. India permission does not imply permission elsewhere. Missing
  country/facts and conflicting now/future sponsorship answers remain unresolved.
- Every screening answer requires fresh review and separate entry approval.
  Salary/authorisation compounds and sensitive declarations remain manual;
  there is no sensitive-answer rule storage or background automatic reuse.
- Native radio groups require an explicit shared group label, a unique group
  identity and unchanged members/options. Existing choices, disabled/hidden
  members and replaced controls are not silently filled. Scope withdrawal clears
  pending approvals. Consent and final Submit remain untouched.
- A synthetic browser journey now proves required screening pauses the wizard,
  reviewed India authorisation/sponsorship fills, and bounded assistance resumes
  to the final manual-review page. Private API/popup tests exercise both scopes;
  the installed profile/essay/PDF whole-run regression still passes.
- Final validation: 422 Python and 76 Node tests pass. One full-suite run hit an
  existing flaky research privacy assertion because a random UUID contained the
  graduation-year digits; the unchanged suite passed on rerun. Existing cleanup
  warnings remain. No hosted model, employer submission or email send was used.

## Live structure audit and reviewed custom dropdowns

- Read-only browser inspection of the official Neo4j India outbound-business-
  development application confirmed a counter-target 3+ year sales role and
  modern text-input/listbox screening widgets. The current employer page differed
  from the older search snippet's experience requirement, reinforcing direct
  verification rather than snippet-based eligibility. Source:
  https://job-boards.greenhouse.io/neo4j/jobs/4714409006
- No candidate profile was passed into that live page. A safety review blocked
  the proposed real-profile preview because it could expose private information;
  explicit permission was requested before any real-profile live test. No live
  employer values, documents, consent or applications were entered/submitted.
- Supported scoped screening/compensation comboboxes can now read a finite,
  uniquely owned menu without typing, then enter one exact separately approved
  option. Plans remain isolated-world memory; changes, duplicate/unowned menus,
  partial commits and cancellation do not trigger guesses or repeated clicks.
  Unsupported controls remain distinct from missing candidate knowledge.
- Synthetic private-service integration proves reviewed sponsorship and negotiable
  compensation selections, scan cancellation and zero query typing/submission.
  The dedicated adapter passes 19 synthetic Chrome tests. All 29 profile-choice
  browser tests pass, including required proxy labels and retained invalidity.
  The installed profile/essay/PDF whole-run and actual private-API popup tests pass.
  Python/Node regression totals remain 422/76. The extension archive now includes
  32 code/assets; it does not contain candidate profiles, databases or PDFs.

## Selected-job handoff to the separate cold-mail product

- Active, non-excluded listings now offer **Draft company outreach** in quick
  view. The link transfers exactly six public job-selection fields in a URL
  fragment to local Correspond, not candidate profile/answers/documents or real
  application state. Content-derived selection/revision identifiers do not claim
  an application was opened, filled or submitted.
- Correspond previews and clears the fragment without importing or researching.
  Explicit selection import and separate official-source confirmation remain
  required. Dirty editors and existing selections are protected. Research and
  reviewed evidence bind durably to drafts without overwriting contact provenance.
- Both isolated product tests pass. A real static RoleAtlas quick view also opened
  the running local Correspond UI and produced the exact preview with every cold
  write blocked: no import, research, new draft, email or external employer request.
  The refreshed cold server retains its existing private draft and reports sending
  disabled/provider not connected. No branches were merged, pushed or deployed.
- Main regressions: 422 Python tests and 82 Node tests pass. The existing static
  workspace regression also passes overlays, filters, Save/Apply independence,
  map gestures, themes and mobile controls against temporary synthetic data.
  Correspond passes 73 Python tests and 40 incoming-fragment browser cases.
  See `OUTREACH_HANDOFF.md` for the public contract and actual limitations.

## Active Codex fact-planning bridge

- An explicit expiring request now makes remaining ordinary questions and
  confirmed evidence available to the active assistant through the private API.
  It is a development bridge, not an always-on hosted model. No Gemini/OpenAI
  provider request is made by the backend, and no API key or paid usage is enabled.
- The assistant selects existing fact blocks or asks for missing information.
  Arbitrary generated prose/new qualifications, sensitive controls, unknown IDs,
  stale contexts and partial/duplicate recipes are rejected. All changes become
  unapproved proposals; the assistant cannot grant entry or submission approval.
- A live interactive **synthetic** trial used this chat as the actual planner:
  the retrieval-evaluation project was selected instead of an unrelated portfolio
  project, and unknown shift availability became a candidate question. Separate
  fixture-user review then filled native fields, retaining six months as 0.5 years
  and leaving consent/final Submit untouched. No real employer or candidate data
  was involved. The default CI variant is labelled as a scripted fixture planner.
- Real private-API/popup tests verify consent, proposal review, edit preservation,
  cancellation and a late task-creation response after scope withdrawal. Tasks
  expire with the five-minute scan; forgetting the application physically removes
  copied bridge packets. Both pending and completed task cleanup are tested.
- Validation: 452 Python and 82 Node tests pass. Installed-extension profile,
  approved-answer and two-PDF flow plus reviewed authorisation regressions pass.
  The package adds the bridge UI as its 33rd code/asset. Documentation now removes
  obsolete mandatory-export/v0.3 instructions. See `ACTIVE_ASSISTANT_BRIDGE.md`.

## Upload identity hardening and fresh outreach binding

- A read-only public careers DOM audit exposed an explicit native application
  dialog without a form. Supported native PDF inputs now work within that single
  explicit dialog scope; closed, occupied, ambiguous and challenge-protected
  controls still hand off. No private profile or PDF was placed on the live site.
- An authoritative synthetic reproduction showed the old adapter attaching a PDF
  after the selected role changed outside its unchanged native form. The revised
  adapter binds visible role/requisition metadata, hidden requisition IDs and
  scope identity across preview and attachment. Trusted company/title fields are
  added to private document receipts and approval checks; legacy receipts remain
  compatible. Benign filled values and first-upload status do not block the
  second approved PDF.
- Fresh bounded official-source research for XRISE AI found its published careers
  recruiting mailbox. This is not a verified named HR/poster, and missing salary,
  company-size, experience and office facts are not confirmed eligibility.
- The actual selected-job-to-draft trial exposed a duplicate-draft conflict.
  Correspond now offers a separately confirmed, exact-revision evidence link
  instead of silently replacing or regenerating saved wording. The live private
  trial successfully linked the fresh research and selected snapshot to the
  existing unapproved draft, and repeated reuse returned the same receipt.
  Wording, sender, original research context, contact provenance and history were
  unchanged. Nothing was exported, approved or sent.
- Main validation: 457 Python and 82 Node tests pass. Existing 48 attachment and
  73 bundle checks pass, as do the actual private-API/popup PDF sync and installed
  known-facts/approved-answers/two-PDF-to-final-review regressions. Correspond
  passes 97 Python tests and nine explicit-reuse UI cases. All employer uploads
  in those browser regressions are synthetic, not real submissions.
- Twenty-three new upload-context browser tests also pass, including initial
  outside-form role mismatch, conflicting captions and exclusion of candidate
  job-title labels. The idle private backend was refreshed under its discovery
  lease and the code-only 33-asset ZIP regenerated; installed browser reload or
  a new browser permission grant is not implied.

## Delayed validation and known-field continuation

- A synthetic baseline reproduction caught an actual early-navigation failure:
  the old wizard clicked Next while the form declared itself busy, before a
  delayed required question appeared. That question was left on the hidden
  previous step. This was not a live employer trial.
- Wizard API 10 now waits for a bounded non-busy, mutation-quiet application
  scope before checking readiness. Relevant ancestor busy states and native
  value/validity changes without events are included. The guard remains active
  across checkpoint acceptance; changed fields, silent values and new busy
  states prevent the click without replaying its reserved attempt.
- Newly revealed known fields can be filled in up to three bounded same-step
  passes. Unknown questions still pause, existing values remain intact and
  previously attempted mappings are not blindly retried. Regenerating controls,
  persistent processing, visibility loss, Stop and URL changes stop safely.
- Twenty independent synthetic browser cases pass, including the original race,
  late known/unknown fields, no-busy delayed rendering, failed-widget no-retry,
  checkpoint changes and observer cleanup. Unrelated sibling animation does not
  prevent a valid form from settling. The existing 29 profile-choice browser
  tests, numbered repeaters, native POST/reload tests and installed approved
  known-facts/answers/PDF-to-final-review flow also pass. Main unit regressions
  remain 457 Python and 82 Node tests.
- This does not prove arbitrary employer network work has completed: a site
  with no busy signal can render controls after any finite quiet window. Final
  manual review and broader supervised real-site evidence remain necessary.

## Saved-profile trial and explicit missing-history questions

- The actual saved profile was exercised only in a completely intercepted mock
  counter-target application. Sixteen saved contact/education/experience fields
  filled exactly, with experience preserved rather than inflated to match the
  senior sales role. No private values were logged, no outside traffic was
  allowed, no consent/Submit was clicked and profile source bytes stayed intact.
- The trial confirmed a real data gap: no confirmed numbered work/education
  history is saved. Six corresponding required fields correctly stayed blank,
  as did unknown motivation/screening answers. This is not a completed real
  employer application or proof that all personal facts are sufficient.
- Missing numbered history now has explicit grouped questions and a Profile
  review link, including when learning is disabled/disconnected. Optional
  records remain separate, and unsupported format/widget reasons are retained.
- History scope is carried to the private learning service. It cannot be saved
  as a generic current-job/contact mapping, reusable answer or unrelated scalar
  profile value; record kind/index are strict and affect question identity.
  Existing unscoped contracts remain additive and compatible.
- The synthetic and private-profile mock trials pass, as do expanded browser
  checks for learning on/off, explicit profile save/resync and grouped history
  review. Installed known-facts/approved-answers/PDF flow, assistant detection and
  numbered repeater regressions pass. Unit totals are 460 Python and 82 Node.
- The candidate was asked whether to prepare unconfirmed resume-history drafts
  for one-time review. No history was invented, imported or confirmed while
  awaiting that answer.

## Actual installed-browser update

- The user's actual Edge extension-management UI showed the old **India Jobs —
  Review & Fill 0.3.0**, enabled and loaded from this checkout's `extension`
  directory. The tested local code therefore had not actually replaced the
  installed browser runtime, despite the source directory being correct.
- Reloaded that existing unpacked extension through Edge's own management UI.
  The resulting installed entry visibly shows **RoleAtlas — Application
  Assistant 0.8.1**, enabled, with the current description and service worker.
  No extension was removed/reinstalled and no website permission was granted.
- The private API has an existing pairing registration for this installed
  extension ID. Registration alone does not prove the browser still has its
  matching token, nor that a particular employer granted access. Neither live
  filling nor transmission of candidate data was attempted in this UI check.
- The known side chat is idle and reports no competing code edits. Its UI work
  was not reimplemented. Confirmed work/education history is still absent and
  the candidate's one-time history-draft question remains unanswered.

## Current completion audit and required candidate input

- The actual installed Edge assistant was opened on its own extension-origin
  page, not an employer form. It visibly loaded the saved website profile and
  reported that the latest website details were loaded. This proves the installed
  pairing works, beyond merely finding a server registration. Its automatic
  fill-when-forms-appear option is off; it was not enabled silently, and no
  additional website permission was granted.
- Both private services are reachable. There are no pending active-assistant
  tasks to wait for. The existing company outreach draft still has subject/body,
  an exact-revision selected-source evidence link and unapproved draft status;
  sending remains disabled. This is not a verified named-HR identity or a sent
  message.
- The application's completion gate remains unmet: there are still zero
  confirmed work and education history records, and no successful actual-employer
  application trial filling all required details. Six missing history controls
  were exposed by the actual-profile mock. Guessing those records, confirming
  them for the candidate or transmitting private contact details to an employer
  without the requested specific permission would not establish completion.
- The same missing candidate confirmation has persisted through the history
  prompt, installed-extension update and installed-profile-sync checks. Those
  checks made real progress but do not remove the data/approval gate. The
  remaining next action requires the candidate's answer, not another synthetic
  form or an unrelated feature. The goal is blocked pending that input, not
  achieved. No profile/history facts or consent were manufactured.

## Candidate-confirmed history saved

- The candidate explicitly confirmed the resume work/education records and
  authorised their use. Checked the original supplied PDF and saved three
  confirmed work records (one full-time, two internships) and one confirmed
  education record through the private profile API with its current ETag.
- Employer/title and month-level dates follow the confirmed resume. The two
  internships retain their overlapping dates and separate internship types;
  total full-time experience remains six months, not combined tenure. Previous
  remote employment does not change the search's onsite/hybrid requirement.
- Only `application_history` changed. Contact details, compensation, search
  preferences, current employment status and all other profile data were
  preserved. The paired-profile export now contains all four confirmed records
  and has a new sync revision; no repeated export/import is needed.
- The education start date is absent from the resume, so it remains unknown.
  The candidate was asked for its month/year; no four-year back-calculation or
  exact day was invented. Unverified project placeholders were not imported.
- This clears the missing-history-confirmation gate, but does not establish a
  completed real-employer application or authorise new third-party transmission,
  final submission or mail sending. Those review boundaries remain unchanged.

## Authorised Neo4j contact-field trial

- The candidate authorised entering saved details into the specified Neo4j test
  application, with no documents or submission. Opened the original public
  counter-target requisition in Edge, verified its actual 3+ year outbound sales
  requirement and invoked the installed RoleAtlas assistant, not another
  installed autofill product or manual field typing.
- The first attempt entered nothing: an overly broad detector mistook the
  passive invisible reCAPTCHA Enterprise badge for an interactive challenge.
  Added a narrow trusted-HTTPS anchor/`size=invisible` distinction for ordinary
  known-fact filling, reviewed text answers and step inspection. Active/unknown
  verification frames and explicit human-verification prompts still hand off.
  No CAPTCHA was solved, removed, hidden, clicked or programmatically completed;
  document/submission guards were not relaxed.
- After reinjecting the corrected adapters through the normal extension flow,
  its status reported four fields filled. Independent native page observation
  confirmed First Name, Last Name, Email and Phone were populated. Actual values
  were not copied into this progress record. Other required questions and
  custom controls were left for review; this is partial filling, not a completed
  application or proof of arbitrary employer support.
- No document picker/upload, final Submit, demographic choice, employer-history
  inference or persistent website-access grant occurred. The trial tab was kept
  as a handoff for candidate inspection. The installed extension uses temporary
  click-granted access here; automatic form-appearance filling remains off.
- Existing 460 Python and 82 Node tests pass, as do installed approved-answer/
  PDF and deterministic autofill browser regressions. A new isolated browser
  suite covers passive badges versus active/unknown verification without any
  live provider or employer traffic.
- The candidate attested that the future Gemini key is free tier with no billing
  and prefers the active Codex chat as the development LLM for now. The correct
  server environment name is `GEMINI_API_KEY`. Current tracked files have no
  Google-key-shaped value and local settings contain no literal Gemini key.
  GitHub repository secrets are not automatically laptop-service environment
  variables. No key was requested in chat, stored, enabled or used in a call.

## Provider-independent candidate knowledge graph

- Added a private derived JSON graph over the existing canonical profile,
  confirmed history and current confirmed document inventory. It needs no
  separate graph database, embedding service or model. No new candidate copy
  is placed into static/public snapshots.
- Typed candidate/record/organisation/skill/evidence relationships preserve
  assertion provenance, candidate confirmation, record scope and review flags.
  A source revision invalidates changed knowledge. Missing, stale, unconfirmed
  and conflicting facts do not become generated answers. No prior-employer
  negative, skill-specific tenure or salary midpoint is inferred.
- The graph and existing form-answer/active-assistant pipeline now share one
  provider-independent fact builder with existing IDs/text/order/contracts
  preserved. Application-specific answer memory remains scoped in its existing
  store rather than being turned into universal candidate facts.
- Added protected local graph/query APIs. Contact/address and structured
  compensation/screening assertions are withheld by default; explicit private
  retrieval still creates a proposal, not field-entry or submission approval.
  No model API, key, credential or automatic outbound export is involved.
- Live local verification found 112 nodes, 111 edges, 55 structured assertions
  and 27 answer-evidence blocks. The candidate's saved education start month,
  six-month full-time tenure and city were retrievable with provenance; Neo4j
  prior employment remained unknown rather than fabricated. Profile bytes were
  unchanged. These are knowledge counts, not extra vacancies or applications.
- Twelve graph/API tests cover provenance, privacy, scoped authorisation,
  conflicts, duplicate record IDs, unconfirmed facts, unknowns, revision changes
  and pairing/revocation. The full suite passes 472 Python and 82 Node tests;
  installed approved-answer/PDF and active-assistant browser regressions pass.
  See `CANDIDATE_KNOWLEDGE.md` for the provider-neutral contract and limits.

### Live counter-target trial and honest remaining-field progress

- The explicitly approved Neo4j counter-target trial is a 3+ year sales role,
  not a suitable discovery recommendation. On the current live trial, the
  installed RoleAtlas extension filled four saved contact fields. Independent
  UI inspection verified those values and preservation of existing answers.
- Codex browser interaction, not the autonomous extension, selected the four
  explicitly confirmed screening choices. The relocation choice was held
  until the candidate confirmed its additional independent-relocation condition.
  No document was attached, no demographic answer was supplied and Submit was
  untouched. This is partial real-workflow evidence, not end-to-end completion.
- The trial exposed misleading progress: zero missing learnable profile answers
  hid unresolved manual controls. Both popup and on-page progress now count all
  scanned required manual/proposed fields and explicitly separate documents and
  final review. Counts are scan coverage, not proof of readiness or eligibility.
- The exact regional legal-work wording is classified as protected screening,
  including in generic learning. Missing country remains unknown, and a fresh
  explicit answer is required rather than reusing a generic Yes. The current
  candidate-city lookup no longer conflicts with past employment locations.
- The latest complete unit run passes 481 Python and 83 JavaScript tests.
  These results do not authorise uploads, real submission, sending or deployment.

### Reviewed notice-period follow-up

- The generic employer-details guard rejected the live form's exact official
  notice-period wording despite a saved notice value. A narrowly recognised
  current-employer notice question now proposes that saved value at individual-
  review confidence. It does not infer current employment, contractual terms,
  permission to contact an employer or historical notice periods. Sensitive and
  third-party metadata still block matching; unstated nonzero units and month/day
  conversions still require manual handling.
- The installed extension's live review UI proposed the saved zero-day value
  unchecked. Only that field was selected and approved for entry; independent
  page inspection verified zero in the notice field and preserved screening
  choices. The city choice remains unresolved. Documents, demographics and final
  submission remain untouched, so this is not a submission-ready application.
- The live review also exposed a counter bug: only known-first fills incremented
  progress. Reviewed fills now increment it too and rescan remaining fields even
  when optional learning/profile pairing is unavailable. This count remains
  popup-session progress, not a persistent application-completion receipt.
- Thirty intercepted profile-choice browser tests pass, including the new
  notice review, no automatic entry, no overwrite and unit-conflict cases. The
  installed-extension regression also passes with reviewed-fill count coverage.
- Read-only verification of the separate private outreach service confirmed the
  existing source-linked draft still has a subject/body, one research link and
  draft (unapproved) status. No recipient/body was logged or email sent; a named
  HR poster is still not established by that general recruiting invitation.

### Unexpected employer-restored attachment

- During the next supervised city-widget inspection, a MyGreenhouse autofill
  notice appeared and a saved resume unexpectedly appeared on the employer form.
  Codex did not invoke an upload. The attachment was removed immediately through
  the employer's Remove file button, and the restored Attach controls verified
  that no file remained selected. This does not prove that an employer autosave
  was retroactively erased. Submit was untouched.
- The city now displays the saved city/state/country, but this is not evidence of
  autonomous extension selection: the change occurred during Codex interaction
  and the employer's autofill activity. The earlier all-documents-untouched
  evidence describes the preceding stage, not this unexpected restoration.
- Profile and reviewed-answer filling now detect new native File identities or
  an increased count of explicit visible Remove file/resume/cover-letter controls
  during the pass. They hand off instead of advancing or removing candidate
  documents. The wizard respects the profile-fill handoff before Next. Existing
  attachments are preserved. Responses do not contain filenames or file bytes.
- Nine synthetic cases cover native and visible-widget restoration, delayed
  restoration, unchanged preexisting attachments, unrelated Remove controls,
  reviewed-answer interruption and wizard pause without Next or submission.
  This is bounded detection during a pass plus a short settling period, not a
  guarantee against every custom widget or a later third-party background event.

### Explicit geographic choice follow-up

- Current-city choices formatted as City, State, Country now require a unique
  match for all three saved components. The adapter carries only those scoped
  profile facts into option matching and committed-choice verification. Missing
  components, different countries/states, duplicate choices and similar city
  names do not authorise a selection. Custom-menu review remains required.
- Thirty-one intercepted profile-choice browser tests and 85 JavaScript tests
  pass. The nine unexpected-attachment browser cases still pass. This adds
  synthetic adapter evidence, not a claim of another autonomous live fill; the
  already-selected live city was deliberately not cleared or overwritten.
- A read-only next-trial check found the saved Commvault requisition's official
  URL returning Job not found. The saved Accenture URL redirected to general job
  search, which does not verify that requisition or establish closure. Neither
  was used to enter candidate data or treated as a currently suitable trial.
  These observations do not retire any other employer requisitions or change
  the production database by themselves.

### Installed orchestration handoff and combined history/document trial

- Integration inspection found that the worker counted approved-answer results
  but discarded their manual/handoff status. It now preserves partial fill
  counts and pauses before further document work or navigation on a handoff,
  unexpected attachment, unknown status or missing status. A successful field
  count is not treated as permission to continue.
- The installed-extension/private-backend regression now demonstrates an
  employer-restored attachment during the final approved answer. Even when
  required answer values are populated, the worker pauses rather than declaring
  the application ready. The test retains the attachment for review and makes
  no removal, Next or Submit request.
- The same installed workflow now combines two independently bound employment
  records (full-time and internship), one education record, native month dates,
  employment-type selects, custom country/degree controls, approved essays and
  two generated fixture PDFs. Twenty fields fill in one run; an existing
  employer value is preserved and the six-month summary is not inflated. Exact
  PDF hashes match the separately approved artifacts at final manual review.
- This proves the combined intercepted fixture through genuine paired local
  APIs, not a complete live employer application. Upload-consent rejection,
  artifact revocation between uploads, off-by-default answer reuse, untouched
  consent and zero submission remain covered. All 86 JavaScript tests pass.

### Suitable-trial screening and lost qualification headings

- Read-only checks did not promote US-only, remote or postgraduate-only results
  to suitable application trials. The official Bosch AI/ML control-research
  listing explicitly specifies postgraduate study. Its preserved paragraphs had
  generic Role details headings, masking the original qualification heading.
- Generic role paragraphs now recover a heading only when their literal text
  aligns with exactly one original-description context. Explicit company or
  preferred classifications are preserved; repeated/conflicting contexts and
  partial-word coincidences do not supply an inferred heading. Bare experience
  numbers remain unit-unknown rather than being manufactured into years.
- Comparing the 37 saved dashboard candidates against the candidate's current
  profile changed one decision: that Bosch role is excluded for its explicit
  postgraduate qualification. This is a bounded comparison, not a complete
  quality audit of every stored record. Assessment version 20 invalidates older
  cached decisions. All 484 Python and 86 JavaScript tests pass.
- The idle local service was refreshed under the discovery lease. Initial
  bulk re-evaluation exceeded the verification client's timeout; the server was
  not restarted or given a duplicate scan. Read-only database inspection then
  confirmed all 9,249 stored records at version 20. The subsequent live detail
  request returned the expected exclusion in 1.11 seconds. This updated local
  cached assessments, not the remote GitHub Pages snapshot.
- Amazon's official SDE I listing (job 10611128) currently states 2025/2026
  graduation eligibility, related-degree acceptance and Python among accepted
  languages. It includes both allowed locations and Hyderabad. It is a potential
  supervised trial, not fully verified eligibility: ECE acceptance, office
  arrangement and selectable location remain unresolved. Specific permission
  for saved-detail entry was requested; no Amazon data or files were entered.

### Final-approval attachment identity and fresh company-contact research

- A new synthetic regression reproduced a final-approval gap: replacing a
  selected file silently with different bytes but identical name, size, type
  and modification time left the metadata snapshot unchanged. The old runtime
  allowed its mock final click. No live employer was involved.
- Submission API 3 now binds each input's exact File objects at preview and
  verifies them again before the one separately approved click. Silent same-
  metadata replacement, identical-content replacement and cross-field swaps
  invalidate approval. Unchanged attachments still permit the approved fixture
  action; file bytes are not read or exposed by the identity check. Existing
  changed-value, consent, target, expiry and one-click/no-retry guards remain.
- All 97 synthetic submission checks, the final-submission popup regression and
  86 JavaScript tests pass. This strengthens supervised submission; it does not
  enable unattended submissions or prove a live submitted application.
- The separate cold-mail service's previous process was authoritatively absent
  and was restarted on loopback using its existing private profile/database.
  No cold-mail source files or branch were changed. A fresh bounded Amazon role
  contact scan fetched the exact posting with zero evidenced recruiting emails;
  the careers-root fetch failed. That is an unresolved contact search, not proof
  that Amazon has no recruiters. No guessed address, new draft or email resulted.

### Approved Sarvam saved-field trial and private draft review

- The user skipped Amazon because login was not working. No further Amazon
  login/application work is authorised by the earlier pending question. This
  does not close the vacancy or exclude the employer from general discovery.
- Read-only browser inspection found Sarvam's direct Backend Engineer–API Team
  form: full-time, on-site Bengaluru, no login gate shown, experience/pay unknown.
  The user explicitly authorised five saved identity/contact/link fields plus
  draft preparation only, with no upload or Submit permission.
- The installed RoleAtlas extension filled email, phone, LinkedIn and GitHub.
  Generic Name initially stayed unresolved. Actual DOM inspection showed an
  explicitly linked selected Application tabpanel rather than an HTML form.
  Application-scoped Name matching now requires unique candidate Name plus
  recognised email/phone and a file input; tabpanels additionally require unique
  reciprocal selected Application-tab links. References, duplicate names,
  history groups, inactive/forged panels and existing answers remain guarded.
- After synthetic validation, a fresh installed-extension pass filled the saved
  full name. Independent UI inspection verified all five fields. The resume
  upload control and motivation textarea remained empty; Submit was untouched.
  Site access was not broadened and other visible autofill extensions were not
  used. This is actual profile filling, not a complete live application.
- Prepared private, unapproved one-page resume/cover-letter PDFs through the
  product's local API. Only saved facts and confirmed work/education records
  were selected; unverified projects and an overlapping-internship aggregate
  were excluded. Visual review exposed duplicated education and internal labels:
  the generator now retains dated confirmed education once when its institution,
  degree, field and year agree, records the omitted summary, and preserves
  distinct degrees/years. Record facts themselves remain unchanged.
- The corrected PDFs were regenerated and visually inspected. A factual
  motivation draft remains local for review, not on the employer form. No PDF
  approval, upload or submission was performed. Private outputs are git-ignored.
- Current validation passes 486 Python tests, 86 JavaScript tests, all 32
  profile-choice browser cases and six additional broad integration suites:
  installed reload recovery, settling, history repeaters, upload context,
  document bundles and the scripted grounded-answer loop. These do not replace
  the remaining real full-flow approval/document/submission evidence.

### Same-company Sarvam contact coverage

- The separate cold-mail service completed bounded public-source research of
  Sarvam's careers page and a second explicit check of the exact employer-hosted
  Backend Engineer–API Team posting. The exact posting was fetched successfully;
  no eligible recruiting-email invitation was extracted. Sending remains off.
- A secondary search surfaced an aggregator's claimed hiring address, but the
  official careers, selected-role and contact pages inspected did not establish
  its current recruiting invitation. It was not imported, guessed, used as a
  named HR/poster identity or turned into a sendable draft. This remains an
  explicit contact-coverage gap, not a claim that no company recruiter exists.
- The candidate's approval is now requested for the next real step: upload only
  the reviewed Sarvam resume and fill the reviewed motivation answer, leaving
  Submit untouched. The prior authorisation remains draft/details-only until
  that new approval is actually received. No upload/submission is inferred from
  the ongoing goal or from successful synthetic tests.

### Installed active-assistant bridge verified

- The real paired-extension request exposed an outer-server origin allowlist
  omission that router-only tests missed. Exact request/cancel/task routes now
  work through the full application while packet/respond remain outside the
  extension-origin CORS allowlist. Pairing and revocation checks remain enforced.
- A real expired-request recovery exposed an undefined Chrome injection argument
  during Stop/rescan. The transport now supplies null; regression transport
  rejects undefined arguments and verifies rescan after Stop.
- A fresh installed-popup request completed through the active Codex assistant.
  The popup displayed confirmed tenure, employer work and relevant saved skills
  as an unapproved proposal. No provider API was called. Both approval checkboxes
  remained unchecked and the answer was not filled.
- Independent employer-page inspection confirmed all five previously filled
  contact fields remained intact, the motivation textarea was empty, the resume
  control still said No file chosen, and Submit was untouched. The application
  remains preserved for the pending upload/answer approval, not submitted.
- Full-server bridge regressions pass alongside the 487 Python and 86 JavaScript
  checks; the added Stop/rescan UI transport fixture also passes. The current
  live evidence proves draft preparation, not full application readiness.

### Failed Stop recovery

- Follow-up inspection found that a failed cancellation transport, or changing
  tabs before Stop, could leave a rejected cancellation promise blocking every
  later scan. Cancellation errors are now reported honestly while their handled
  completion allows an explicit fresh scan. Existing answer approvals are still
  cleared; cancellation failure never authorises filling or navigation.
- The private-API popup fixture verifies transport failure, application-tab
  changes, disabled filling, fresh rescans and subsequent individually approved
  answers. It passes in isolated headless Edge without an employer connection
  or access to the user's installed-browser profile.

### Approved Sarvam upload and motivation attempt

- The user explicitly approved uploading the reviewed Sarvam resume and entering
  the reviewed motivation, with Submit forbidden. The active assistant entered
  that exact motivation through native browser UI and independently observed it
  on the employer form. This is assisted computer use, not proof that the
  installed extension autonomously generated or filled the answer.
- The reviewed PDF was available and its temporary local copy had an identical
  SHA-256. The native picker could preview it but kept Open disabled. A subsequent
  supported visible-button chooser reached file selection and explicitly failed
  because the ChatGPT browser extension lacks Allow access to file URLs.
- No browser permission was changed or inferred from upload approval. Final page
  inspection still showed an empty resume upload area, the approved motivation
  present, and the application unsubmitted. The tab remains available for the
  one-time user browser permission and a later verified attachment attempt.

### Sarvam attachment confirmed after browser permission

- After the user enabled the ChatGPT browser file-URL permission, the supported
  file chooser accepted the reviewed resume. Initial native input filename
  selection did not yet prove employer-side processing: Sarvam updated later.
  The final authoritative page displayed the exact PDF filename with Delete file
  and Replace controls. The approved motivation and five contact fields remained
  present; Submit Application was left untouched.
- A private final-review screenshot records the employer-recognised attachment
  and unsubmitted form. This completes this approved supervised fill/upload
  request. It does not establish independent installed-extension end-to-end
  completion: the active assistant performed upload/motivation through supported
  browser/native UI rather than the RoleAtlas automatic runner. No cover-letter
  upload, application submission, cold email or remote deployment occurred.

### User-selected resume format and editable master

- The candidate rejected the generic resume layout and supplied a preferred PDF,
  then its editable LaTeX source. Both are retained privately, outside Git, with
  a private format contract. The source was preserved byte-for-byte and compiled
  locally with Tectonic's untrusted-input protections. Required public TeX assets
  were downloaded; no candidate source was sent to a model or document service.
- Both rendered A4 pages were visually reviewed. The expanded supplied source
  produces two pages, unlike the earlier one-page reference; no sections, facts,
  fonts or margins were silently changed to force a page count. A one-page
  application version still needs a content-selection decision.
- This is a source-faithful baseline, not yet integration of the private format
  into the generic application-document renderer. Source claims remain
  candidate-provided, not silently promoted to confirmed profile/knowledge facts.
  The existing Sarvam attachment has not been replaced or submitted.

### Native uploads in selected Application tab panels

- The observed Sarvam structure uses an explicit Application tab panel rather
  than a native form. The extension's linked-hidden-file adapter previously
  recognised only native forms, role=form and dialogs. It now supports a visible
  uniquely identified Application panel and its visible, selected, reciprocally
  linked tab; arbitrary/inactive/ambiguous panels remain unsupported.
- Upload previews bind the exact panel and tab identities. Switching selection,
  changing the control linkage/name, hiding/removing a tab, or introducing
  duplicate IDs invalidates prior upload approval. An inner native form does not
  bypass invalid outer tab selection.
- All 66 synthetic attachment checks pass, including successful linked-hidden
  native transfer, 14 initial/stale tab-state refusal checks, inactive nested-form
  refusal and same-ID tab/panel replacement invalidation. The 23 upload-context,
  73 document-bundle and 86 JavaScript regressions also pass. No real employer
  upload, document replacement, broad site-access grant or submission occurred
  during this change. Actual installed-runner verification remains outstanding.

### Persisted employer attachments are not empty fields

- Inspection of the preserved real Sarvam form showed the resume filename and
  Delete file/Replace controls while its native input had already returned to
  No file chosen. The employer attachment remained present; native input state
  alone cannot prove a safe empty upload target.
- The extension now withholds fields with visible Remove/Delete attachment
  controls in their associated upload group, including server-stored files with
  empty native inputs. Independent empty upload groups remain available;
  ambiguous shared groups require manual handling. Attachment availability is
  rechecked after preview, so newly restored attachments cannot be overwritten.
- The ordinary-fill watcher now recognises Delete file as well as Remove file.
  Synthetic regressions verify initial persisted files, stale previews,
  independent cover-letter fields, unrelated employment controls and new versus
  preexisting Delete file states. All 71 attachment and 86 JavaScript checks pass.
- The installed review attempt was interrupted by concurrent browser use; no
  claim of a completed live wizard run follows from inspecting the employer page.
  No existing file was removed/replaced, form answer changed or Submit clicked.

### Sarvam same-company cold-mail draft, recipient still needs review

- A directly opened public hiring post contains an explicit invitation to email
  Sarvam's careers mailbox. It is displayed as two years old; it establishes a
  historical published recruiting invitation, not current deliverability or a
  verified named HR employee/exact requisition poster. The current official API
  Team role was separately reopened and its ML-serving/Python work checked.
- The separate running cold-mail service saved this published contact with the
  age and identity limitations in its provenance note, then created an unapproved
  role-specific draft. The active assistant edited its body to use confirmed
  six-month full-time and speech-inference/cloud facts, omit the uncertain summed
  internship duration, and ask whether an early-career candidate is suitable.
  It does not claim an application has been submitted or a resume attached.
- A private review copy includes an explicit not-ready-for-sending flag and the
  historical-contact warning. The service confirms draft status, null approval,
  zero exports, sending disabled and Gmail disconnected. No email was sent, no
  recipient was guessed, and no contact was labelled a verified individual HR
  employee or exact poster. Fresh recipient verification and individual sending
  approval remain outstanding; this is useful drafting, not completed outreach.

### Preserved resume master integrated with private drafting

- New document pairs now honour the private pinned-source preference instead of
  redrawing the candidate's resume in the generic Public Sans layout. The exact
  already-rendered master PDF enters the existing artifact/approval pipeline;
  runtime drafting executes no supplied TeX and performs no compiler/network call.
  The existing confirmed-fact cover-letter generation remains separate.
- Source/PDF/configuration pins and private path bounds are rechecked for
  approval/delivery. Missing or changed sources cannot silently fall back to a
  different layout. Format changes stale older automatic approvals while keeping
  archived bytes accessible for review. Settings are scoped to the discovery DB
  directory, so synthetic/alternate DBs do not inherit personal candidate PDFs.
- The UI and draft metadata explicitly say the supplied resume is unchanged,
  not role-tailored or reconciled into confirmed facts. Inventory omissions and
  alignment are not misrepresented as an audit of the supplied resume. The
  candidate's unresolved one-page content choice is not treated as permission to
  remove sections or shrink text. This is preservation, not finished tailoring.
- A fresh unapproved Sarvam pair was generated and verified against the master
  PDF byte-for-byte: two resume pages, one cover-letter page. The idle backend
  was refreshed under the shared discovery lease; its live API returned the exact
  pinned PDF with draft status and no approval. The existing employer attachment
  was not replaced and no application/email was submitted.
- All 491 Python checks pass. The synthetic document-workspace browser regression
  passes the source-scope warning, prior correction/reconfirmation, stale history,
  preview/approval/revocation and responsive-theme flows. Live installed-extension
  acceptance remains outstanding and is not inferred from this document work.

### Available-browser trial and one-page resume preference

- The user explicitly made Edge available for the no-submit test and authorised
  relevant one-page content selection, allowing two pages only when genuinely
  necessary. The installed extension was exercised on the already-filled Sarvam
  form without upload consent, extra site access or automatic-mode opt-in.
- The real first run stopped at final review with zero fields changed, zero
  history rows added and zero Next clicks. It incorrectly labelled the saved
  resume missing. Direct DOM-backed inspection showed Sarvam's icon-only removal
  button exposes Delete file through its title, not aria-label or text content.
  Shared persisted-attachment detection now recognises that accessible title.
- The installed extension was rerun after the fix. It explicitly reported an
  employer-saved resume requiring manual verification, again with zero changes
  and zero Next clicks. Native validity is not waived for navigation or final
  submission. Independent page checks retained the prior motivation and old
  attached resume. A private screenshot records the actual extension result.
  This proves stopping/review on an already-completed live form, not a fresh
  independent end-to-end application or a real submission.
- A separate one-page draft was derived from the supplied LaTeX, retaining its
  entire preamble, geometry, font sizes and five-section outline. It prioritises
  the Python/cloud work, Synqra and MCP; omits Offline RAG/Verilog and redundant or
  less relevant material; and keeps the original master intact. The final PDF
  was visually inspected with one A4 page and no overfull lines. No font/margin
  shrinking was used. Two-page use remains a relevance-driven fallback.
- The private drafting snapshot now points to that reviewed-layout one-page
  source/PDF, not a new layout. The live local API generated an unapproved pair
  whose resume bytes exactly match it. The existing Sarvam attachment was not
  replaced, no source claims were promoted to confirmed facts, and no sending or
  submission approval was inferred from the user's testing permission.
- The 72 attachment cases, expanded wizard fixture and 86 JavaScript regressions
  pass. The remaining fresh-form, approved document/answer orchestration and
  current-recipient outreach evidence are still required for the full goal.

## Still required for completion

1. Broader live employer repeater/custom-widget coverage beyond the narrowly
   supported numbered sections, without changing existing answers.
2. Broader custom upload layouts and later-page approvals beyond the now-working
   current-step exact-native-field whole-run integration. Preserve upload consent,
   source/job bindings, no exports and no replay of ambiguous partial uploads.
3. Broader actual employer/ATS verification and additional navigation patterns
   beyond the now-tested exact native POST and same-document steps. Preserve
   login/CAPTCHA/manual handoffs and never replay ambiguous interrupted clicks.
4. Exercise approved answer filling and final review beyond the now-proven real
   installed-extension draft preparation. The current fact-planning
   bridge is not a permanent live Codex/Gemini endpoint. A future standalone
   provider must retain the zero-paid-usage and fact/approval safeguards; it is
   not silently enabled by this development bridge.
5. Real supervised trials using the user's approved counter-target 3+ year roles
   only as tests. Do not silently weaken India/full-time/location/experience
   discovery preferences or submit unreviewed applications.
6. Expand actual same-company outreach trials beyond the now-proven fresh
   selected-job/research/existing-draft binding; identify an actual poster only
   where published evidence allows it. Never infer an HR email or call a general
   careers mailbox a verified named poster. Sending remains individually approved
   and outside unattended execution.

Code stays local on `gemini`; cold outreach stays on `cold-mailing-bot`. No main
merge, deployment, remote push, real submission or email sending is authorised
by these test results. The goal must remain active until the requested end state
has authoritative real-workflow evidence.

## 2026-12-04: Playwright orchestration and company document archives

The current goal is deterministic Playwright execution with optional grounded
reasoning, plus the supplied LaTeX resume/cover-letter workflow and company folders.
The earlier unrelated outreach checklist above is historical, not a dependency
for this implementation. Cold outreach remains isolated and unchanged.

- Added a dedicated browser runner reusing existing extension adapters. Known
  fields fill before questions. Exact URL/profile guards, bounded Next/history
  budgets, no silent overwrites and interruption handoffs remain enforced.
- Integrated the actual private answer/document services and optional Gemini
  evidence-selection adapter. Reasoning defaults off; explicit fact-sharing and
  billing-disabled attestation plus server credentials/model are required.
  One attempted call per process, no retry, no invented answers or self-approval.
- Supported empty document fields can trigger draft preparation with explicit
  saved-job binding. Approved artifact upload remains a separate scope.
- Resume recompilation uses the pinned supplied source and preserves wording;
  it is not silently advertised as automatic job-specific resume tailoring.
  Cover letters use the same LaTeX typography and confirmed role-specific facts.
- Both PDFs and editable sources are atomically archived in the private local
  `job application documents/<Company>/<role-and-draft-version>/draft/` tree.
  Fresh unapproved Sarvam pairs were generated and rendered locally; both are
  one page. These are archive demonstrations, not new Sarvam applications.
- Final submission has a separate, expiring one-use preview/approval path. The
  filling loop never submits; a click remains unconfirmed absent portal evidence.
- The integrated intercepted-browser fixture passes: known entry, SPA Next,
  missing-question handoff, document preparation, two explicitly approved native
  uploads, mocked Gemini proposals, approved-answer reuse, unchanged consent,
  stale-preview rejection and exactly one separately approved synthetic click.
  No new real application, email, provider request, push or deployment occurred.

Remaining verification: fresh supervised real-employer operation of this Python
runner, additional portal widgets/navigation patterns and actual configured
provider availability. Do not infer those from synthetic browser tests. The
already-submitted Sarvam application must not be repeated.

Validation after integration: 542 Python tests and 86 JavaScript tests pass;
the integrated Playwright fixture and live synthetic document-workspace browser
regression pass. The latter checks both themes, mobile widths, source warnings
and long local archive paths. Both freshly compiled candidate PDFs were rendered
and visually inspected. The idle local service was refreshed under its discovery
lease, and an actual local API request returned a new unapproved pair with
`fresh_latex_compilation`, one page per PDF and a saved company archive. No
employer request/upload/submission was part of that API verification.

Gemini proposals now persist in the private answer draft only after evidence IDs
are revalidated and answer text is locally re-rendered; they remain unapproved.
The dedicated browser CLI supports explicit in-session ordinary-answer review
without recreating the browser. Sensitive questions remain manual. A final-click
preview remains separately approved, expiring and non-replayable. Provider
availability and broad real-portal support are still not proven by these tests.

## 2026-12-04: Native Playwright navigation and real contact-field evidence

- Added explicit same-origin step URL approvals. The Playwright driver now uses
  the existing wizard pre-click checkpoint contract through a callback, not a
  fake browser-extension runtime. Existing extension transport remains supported.
  A native POST continues only after one observed request, a new document,
  unchanged profile/approved URL and the announced next-step label. Same-URL
  reloads work; wrong steps and interrupted attempts stop without replay.
- Added eight intercepted full-document browser cases. They cover no destination
  approval, exact native POST, wrong-step handoff, unapproved redirect handoff,
  interrupted POST, same-URL reload, preserved existing values and rejected
  cross-origin URL approval. Browser redirects are not advertised as network
  isolation; unapproved destinations are never automatically filled.
- Fixed the real-world listing/application URL mismatch for approved PDFs. The
  CLI now uses the existing expiring document-binding service only with explicit
  same-job confirmation and an exact matching saved job ID. It refuses to rebind
  another role's documents. Upload checks use the actual current form URL.
- A fresh Playwright session inspected the previously authorised Neo4j 3+ year
  sales counter-target and filled only its four saved contact fields. Independent
  DOM observation confirmed first name, last name, email and phone nonempty;
  both file inputs remained empty, no checkbox was checked and no form submit or
  final-button click occurred. Receipt: private
  `outputs/private-playwright-review/neo4j-contact-trial.json`. This is partial
  real operation, not a suitable lead, complete application or submission.
- `final_review` explicitly means stop for review, not ready to submit. Required
  gaps stay reported and submission readiness remains unverified.
- 543 Python and 86 JavaScript tests pass. The integrated application browser
  fixture, extension native-navigation regression and twenty settling cases pass.
  The new eight-case Python native-navigation fixture also passes. Everything
  remains local on `gemini`; no push, real submission or provider call occurred.

Still unproven: live provider availability and broader real-employer execution
of document/answer/navigation integration beyond the verified contact-field
trial. A successful mock or a visible final control is not end-to-end evidence.

Provider readiness checked without exposing credentials: the running local
`/api/agent/status` reports disabled and unconfigured with saved model
`gemini-2.0-flash`; the current CLI process also has no configured key. No API
call was attempted. The runner now reuses the existing Gemini key-variable name
and model settings, supports explicit model overrides and never reuses a
compatible provider's key for Google. Four configuration tests cover this.
The candidate was asked asynchronously to configure the key locally and confirm
the desired model. This is a live-provider verification gap, not proof that
the already-tested deterministic runner or document compiler is unavailable.

## 2026-12-04: Same-session document review and reasoning privacy correction

- Added interactive `d` review: display both local PDFs, their exact hashes,
  warnings and archive path, then obtain explicit pair approval and a separate
  choice of upload variants. The driver can continue in the same browser;
  there is no export/restart requirement. Missing/changed artifacts or changed
  facts during human review prevent approval.
- Unchanged document drafts are reused during rescans only while current and
  hash-valid. Revoked/stale drafts cause a fresh unapproved pair, not silent
  attachment with the old receipt. Browser fixtures cover reuse and revocation.
- Expired answer review no longer crashes the CLI. Invalid menu choices or a
  blocked final preview do not immediately close the browser or cause a click.
- The expanded fixture exposed a real intermittent provider refusal: the
  previous privacy regex scanned serialized JSON and treated numeric UUID
  segments as phone numbers. Privacy checks now inspect normalized semantic
  strings, distinguish UUIDs in structural ID fields and validate ISO dates.
  Actual contacts/URLs/address text remain blocked, including phone numbers in
  ID metadata; model IDs/recipes and review requirements are unchanged.
- Focused tests cover numeric UUIDs, employment dates, contact-bearing metadata
  and normalized evidence sequences. The integrated mock browser flow passes
  with in-session pair approval, two chosen uploads, reviewed answer reuse,
  revocation regeneration and no unapproved final clicks.

The local agent status was rechecked: still disabled/unconfigured, with no live
provider call attempted. The key/model question remains pending; do not claim
live Gemini or an autonomous completed real application from these results.

## Live Gemini configuration and combined application verification

The former credential blocker is resolved. The candidate privately configured
the key/model, the idle backend was reloaded under its discovery lease and the
actual local status now reports `configured:true` for `gemini-3.5-flash-lite`.
General field-agent AI remains disabled by default; this does not grant blanket
browser activity or unattended submission.

The initial live smoke failed strict response validation; another diagnostic
attempt failed at the provider boundary. Neither was treated as success or
retried automatically. Compatibility handling now accepts Google's documented
opaque signature metadata on one JSON text part, without returning signatures
or thought text. Safe status codes distinguish provider/HTTP, timeout, envelope
and evidence-recipe failures; no key or provider error body is logged.

A subsequent bounded synthetic-only live call passed: an evidenced project
answer remained review-required and the unknown employer question correctly
returned missing/ask-user. The accepted response contained opaque signature
metadata. Receipt: private
`outputs/private-playwright-review/gemini-live-compatibility.json`.

The combined intercepted browser integration also passed with one live Gemini
request and actual LaTeX compilation: known fields first, reviewed answer reuse,
one-page resume and cover letter, private company archive containing PDFs and
editable sources, two selected uploads, cached/revoked draft handling, final
review stop and a separate one-use synthetic final-click approval. No real
employer submission or candidate resume/profile disclosure to Gemini occurred.
The default fixture still mocks the provider; live mode requires explicit flags.

Full regression at this checkpoint: 632 Python cases (two skipped) and 94
JavaScript tests pass. A fresh Haptik pair was compiled, archived and visually
reviewed locally, but remains unapproved/unuploaded. A read-only browser check
confirmed its public Voice AI Engineer (Hybrid), Mumbai, full-time page and
native application fields. Email is a text input on that site, not type=email;
the first read-only selector timeout was not a login or vacancy-closure signal.
The role requires strong voice/telephony experience; exact years and pay remain
unknown. No eligibility or relocation answer was assumed.

Next gate: candidate permission for the fresh real Haptik supervised trial and
separate document/upload/final approvals. This is not yet evidence that the
entire new Python driver completed a real employer application. The goal stays
active; the previously submitted Sarvam role must not be repeated.

## Historical verification handoff: before local provider setup

Latest full regression: 553 Python tests and 86 JavaScript tests pass. The
expanded intercepted browser journey passes, including same-session review,
chosen native uploads, cached/revoked drafts and one-use final approval.

Completion is not claimed. The remaining live reasoning gate was revalidated
across three consecutive goal turns: the current runner process has no Gemini
credential, and the actual local backend reports `enabled:false` and
`configured:false`, with saved model `gemini-2.0-flash`. No paid call, model
substitution or credential recovery from history was attempted. The candidate
must configure the key locally and confirm the intended model before live
provider verification can proceed. Fresh real document/submission trials also
retain their existing per-artifact/per-application approval boundaries.

At that checkpoint the goal was blocked on external configuration, not complete.
The later live Gemini verification above resolved this credential blocker;
current remaining work is the separately approved fresh real-employer trial.

## Opt-in application entry and observed verification boundary

A read-only adapter scan found that Haptik keeps the native application section
hidden until its declared `Apply Now` fragment link is opened. The driver did
not previously automate that entry step. Added `--approve-open-application`:
one empty same-document application section can be opened only after an exact
preview/approval, with a unique enabled link, identifiable name/email controls
and separate final control. It refuses existing hidden answers, role/link changes,
disabled controls, duplicate targets, new-tab/download links and replay after an
uncertain attempt. A narrowly proven fragment remains bound to the same document,
target and heading; arbitrary fragment changes do not become approved URLs.

The real Haptik empty section opened successfully in the read-only probe. An
active CAPTCHA then caused the existing field/upload/wizard guards to hand off.
Observed input/change/submit event counts were all zero, all contact inputs were
empty and no file was selected. No CAPTCHA was solved, hidden, modified or
bypassed, and no candidate profile was injected into the employer page.
Private evidence: `outputs/private-playwright-review/haptik-opened-readonly-scan.json`.

Validation: 22 intercepted entry-safety cases, eight native-document navigation
cases and the existing mock application journey pass. Latest full Python suite:
636 cases pass; JavaScript: 99 pass. The new entry cases are included in CI.
The driver changes stay local on `gemini`. Fresh real filling still requires the
pending candidate approval; Haptik also requires manual verification before the
agent may proceed. Its resume/cover-letter drafts remain unapproved/unuploaded.
Deterministic Playwright operation, local document compilation/archiving and
the recorded Neo4j contact-only trial remain available on local `gemini`.
No new application was submitted and nothing was pushed or deployed.
