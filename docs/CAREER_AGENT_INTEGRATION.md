# Selective CareerAgent integration — 1 December 2026

## Decision

Keep RoleAtlas's Python/SQLite service, profile policies, private documents, history and approval gates. Do not import a second React/Postgres/Redis product or the AGPL crawler wholesale. Source reviewed: https://github.com/koteshrv/career-agent at commit `1d5f668f2465a46534deb952a9ae9613b9f58cc3`.

## Shipped components

- Extension **0.5.0** includes platform identification adapted from the upstream MIT `extension/src/lib/autofill/platform.ts`. Attribution and the complete upstream MIT licence ship inside the downloaded extension. Platform identification is diagnostic only, not a compatibility guarantee.
- Independently implemented native radio groups and explicitly linked custom button/listbox menus. Both are unchecked in the preview until the user selects them. Scanning does not open menus or choose answers. One unique existing profile option is required after explicit approval. Ambiguous options, changed controls, populated controls, disabled choices, shared-name radio groups across sections, missing linkage and unsupported widgets hand off safely.
- Local scan diagnostics distinguish `matched`, `needs_user`, `unsupported_control`, `missing_profile_value`, `value_mismatch` and `unmatched_label`. These are displayed only in the popup; no hosted field reporting or anonymous telemetry was added.
- Existing native inputs, selects, guarded comboboxes, optional key-only Gemini mapping, receipt-bound PDF attachments and separate final submission approval remain. No model/provider calls were enabled.
- Consent, demographics, pay, work authorisation and screening essays remain manual. No upstream fractional-experience flooring, inferred numeric units, automatic sensitive answers, broad host permissions or automatic submitted-state detection was adopted. Final submission of custom-widget forms still requires manual handling.

## Employer discovery

Catalogue hints were independently validated against public employer pages; no AGPL provider code or bulk catalogue was copied.

1. Nagarro's official India page (`https://www.nagarro.com/en/careers/india`) links `join.smartrecruiters.com/Nagarro1`. Its public native API reported **196 India postings**. Registered the board using our existing SmartRecruiters connector with bounded pagination and detail budgets. The first scan retained all 196 metadata records, deferred details because the current native titles/locations did not pass our detail-priority gate, and reported partial detail coverage. Remote/senior/excluded-state requirements were not relaxed.
2. Neysa's official page (`https://neysa.ai/careers/job-openings/`) supplied **38 native requisition cards**. A new independent HTML parser extracts only exact employer-linked IDs, native titles and locations; bounded per-job detail requests require matching URL ID and title. Full-time type, office wording and qualifications come from native detail fields, not company marketing. Five detail pages were read in the first scan and 33 deferred. Undisclosed pay and company size remain unknown. Two-second shared-host request pacing and the existing robots/redirect guard apply.

Neysa is explicitly page-bounded/incomplete and never closes absent cached records. Missing card markup is a source error, not proof of an empty board. Nagarro retains its per-scan India listing/detail completeness metadata. Fetch failures retain metadata and cached records.

**Observed result:** 234 additional raw catalogue records, **zero additional relevant review leads** in this scan. This expands verified source coverage, not the number of suitable vacancies. No vacancy quota, shortlist inflation or employer-wide completeness claim is made.

## Use

Reload the reviewed unpacked extension folder and refresh the employer page. For ZIP installations, download the fresh extension from the local Apply assistant and reload that extracted copy. Check popup version **0.5.0**. Import the reviewed private profile, scan, inspect the platform/report and mappings, explicitly select radio/menu proposals, approve filling and inspect the actual employer page. Complete unsupported controls manually. Documents and final submission keep their separate approvals; attempts remain unconfirmed until the user personally observes success.

No push, merge, deployment, paid usage, email sending or real application submission is included. The cold-mail product remains separate. Broader ATS widgets, shadow-root filling, an approved answer bank and more source adapters remain future increments, not silently enabled features.

## Validation

304 Python tests and 19 JavaScript tests passed. Isolated browser fixtures passed for the new controls, existing deterministic/AI-fallback filling, the combined fill/two-PDF/final-approval journey, popup privacy, 42 attachment checks, 93 final-submission checks, application workspaces including the wired parent UI/API, and live/static research/map/theme regressions. Fixtures do not certify every real ATS. The download archive contains only 16 allowlisted extension assets including upstream notices; browser permissions were not expanded.
