# Discovery-first implementation — 30 November 2026

## Delivered

- Mixed-location requisitions stay intact and review-only when at least one confirmed Indian state is allowed. The excluded states and uncertainty are prominent. Excluded-only locations and remote-only work remain excluded. A location-boundary bug that interpreted Patna inside Visakhapatnam is fixed. Assessment version 16 re-evaluates cached decisions without replacing saved IDs.
- The replaceable search-provider interface has a Gemini grounded-search adapter. Actual search metadata and cited URLs are required. Generated descriptions and uncited links never become verified job evidence. Google citation wrappers are resolved without following the final employer URL before ownership verification.
- Durable orchestration executes queries, imports candidates, verifies public official pages, deduplicates, updates alerts and plans follow-up rounds. Unknown owners, JavaScript shells and access restrictions enter a retained coverage queue, not an invented vacancy or a claim of no jobs.
- Limits: three rounds, twelve attempted provider requests per run and per IST day, thirty distinct candidates. Reservations precede provider calls; quota errors stop that day. Received responses can replay after interruption without another provider call; interrupted requests with unknown outcomes are counted and not repeated.
- Existing six-hour feeds and twenty-employer gap batches remain separate. Adaptive research is daily, sequential, charger/network gated and uses the existing discovery lease. Sleep does not generate a backlog burst. Pause takes effect after the current bounded operation.
- Source activity exposes configuration, Start/Resume, Pause, current action/employer, last success, quota, next run, unresolved coverage, duplicates and explicit closed outcomes. Browser-local previous-visit timestamps label discovery, never publication recency.
- Observation records actual feed scans/provider responses and failures, even while API search is blocked. Seven calendar days must elapse before the pilot is marked ready for review; this does not claim seven successful autonomous days.

## Deliberate activation gate

API research is **off by default**, with no model selected and no billing confirmation. Existing model settings and credentials are not overwritten. Only an explicitly identified Gemini credential can be inherited; other providers' keys are not sent to Google.

The local reviewed eligibility manifest currently lists `gemini-2.5-flash-lite`, reviewed against Google's pricing on 30 November 2026 and expiring on 7 December 2026. Unsupported, retired or expired model entries block research rather than selecting an alternative. The project owner must separately confirm that billing is disabled. This confirmation is an attestation: RoleAtlas cannot independently establish the project's Google billing configuration. Request caps are not monetary guarantees. If that assurance cannot be supplied, keep the model path disabled; public feed discovery continues.

Setup: **Source activity → Adaptive research → Automated search**. Save the chosen model first; a changed model clears billing confirmation. Only then provide the project-owner confirmation and enable research. Credentials stay in the service environment, never in these settings or browser storage. No paid fallback, billing enablement or automatic model upgrade is implemented.

References: [Google search grounding](https://ai.google.dev/gemini-api/docs/google-search), [generateContent API](https://ai.google.dev/api/generate-content), [pricing](https://ai.google.dev/gemini-api/docs/pricing).

## Additive interfaces and private storage

- Existing `/api/research/status` adds automation readiness/progress/quota/settings/pilot and a bounded unresolved coverage queue. Existing manual run/import/verify routes remain available.
- `POST /api/research/settings` accepts only enabled/provider/model/billing-confirmation settings; credentials and unknown fields are rejected.
- `POST /api/research/start` starts or resumes a specified run; `POST /api/research/pause` disables adaptive research without disabling feeds.
- `GET /api/research/pilot` reports retained observation days. Research attempts, quota stops, runs and observations live in the existing ignored private database. No database reset is required.
- Candidate outcomes add `duplicate` and `closed`; query outcomes add `failed` and `deferred`. Neither is presented as a successfully executed search. Saved-job identity and application history remain independent.

## Verification and remaining gates

The research loop is integration-tested with synthetic providers, including request reservation, twelve-request caps, three-round completion, thirty-candidate stops, persisted-response recovery, ambiguous in-flight recovery, quota exhaustion, missing credentials, retired models, model substitution, false citations, charger checks, pause and shared leases. No real provider generation/search calls were made for this release.

Live/static browser regressions cover the new settings gate, manual bridge, safe candidate rendering, mixed-location warning, responsive themes, maps/gestures, overlays, reduced motion, alerts and logs. Extension filling and separate submission approval are regression-tested against synthetic pages only. No application or email was sent.

See `docs/relevance-review-2026-11-30.json` for the twenty-record cached-content relevance review. It is not a fresh external verification of vacancy availability, compensation or all eligibility conditions. No vacancy quota is promised.

Local rollout stays on `gemini`; no push, merge or deployment. A seven-day observation cannot be completed in this development session. Application-agent changes and the separate cold-mail product remain gated behind discovery quality and user review.

## Resume/CV agent plan

The parallel read-only planning agent recommends a small job-bound tailoring workspace, not another autonomous product:

1. Import the original locally into an immutable, hashed source and propose a private verified-fact inventory. Keep employment, internships, projects, skills and education separate. Resolve conflicting source facts explicitly; do not rewrite the profile from legacy resume-sync AI.
2. Map each selected job requirement to supported, partial, missing or unknown candidate evidence. Reorder relevant facts and rephrase only within their supported meaning. No invented metrics, skill tenure, qualifications or employment.
3. Generate one structured document into ATS-safe DOCX and PDF: single column, conventional headings, real text, one page by default and two only when verified content needs it. Deterministic/manual wording comes first; optional Gemini generation needs its own disclosure and free-generation gate, not the search gate.
4. Show source-linked wording changes, gaps and both previews. Approval binds job/inventory/template revisions and exact output hashes. Changes make old approvals stale; the original stays untouched.
5. Start with approved downloads and manual attachment. A later separately approved extension attachment flow must bind the job/tab/field/file bytes, disclose autosave risks and invalidate any previous final-submission approval.

Use a private local `/api/documents` router and content-addressed artifacts outside the web root. No arbitrary filesystem-path inputs, resume contents in logs, broad extension permissions, unsolicited academic CV, cover letters or automatic submission. In v1, resume and CV are the same one/two-page application document. Only unresolved candidate facts and optional provider consent need later user input. This is a plan, not an implemented document generator; discovery stays first.
