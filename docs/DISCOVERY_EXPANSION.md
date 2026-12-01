# Discovery-first checkpoint — 29 November 2026

## Delivered

The primary work is employer discovery, source evidence and relevance. No new model credential, paid AI request, application submission, email sending or cold-mail-product change is involved. Development remains local on `gemini`; this checkpoint is not a main merge or deployment.

- Added Glean's employer-backed `gleanwork` Greenhouse feed. Its 121 public listings produced **zero** review leads for this profile in the bounded refresh; a working feed is not a promise of junior vacancies.
- Added Sopra Steria's official India careers sitemap as an explicitly **partial window**, not a complete employer scan. Known pages are skipped while unseen pages remain; valid cached records are retained. Generic structured-page extraction cannot guarantee access to every vacancy.
- Added one exact Haptik Voice AI Engineer position watch, linked from its official careers page and verified against public JobPosting data. This is **not full Haptik coverage**. Same-position Freshteam title slugs are treated as aliases, never as different requisitions.
- Audited ten established employers and ten AI/stack employers; imported reviewed career routes/manual gaps into the local company directory. Closed programmes, inappropriate degree tracks, stale downstream links and unverified snippets are not turned into eligible jobs.

## Root-cause improvements

1. SmartRecruiters and applicable OpenRoles boards now prioritise unseen relevant India roles for detail budgets rather than repeatedly retrieving the same top listings. Recently verified, unchanged-title descriptions can be retained for 24 hours by default (`detail_refresh_hours`, 0–168). Older records remain eligible for refresh; new candidates take priority. This is not a freshness SLA.
2. Known support/commercial/non-full-time titles, excluded mapped states, remote-only locations and clearly senior titles no longer consume these limited detail requests. Their observed listing metadata is retained for explicit excluded/coverage views, not admitted as candidate matches.
3. Source health separates newly fetched details, retained cached descriptions and deferred checks. Cache reuse does not create a new successful verification timestamp or imply a complete scan.
4. Employer research recognises supported native SmartRecruiters board links, reuses previously verified career routes, prefers India paths and avoids repeatedly fetching tracking/language URL variants. Unrestricted older inspections can receive one version-3 recheck; restricted pages keep their cooldowns.
5. Structured employment type, expiry and location-applicable compensation from the pinned OpenRoles package are preserved rather than discarded. SmartRecruiters listing-only records retain published employment/date fields even when detail budgets are exhausted. Placeholder dates such as year 0001 are unknown, not closure evidence.
6. Explicit profile AI-role titles do not require the literal word “engineer”. Unrelated title-family exclusions still take precedence. Exact arrangement suffixes such as `(Hybrid)` are evidence; “hybrid cloud” alone is not.

## Measured refresh

See `discovery-expansion-results.json` for per-source results and eligibility warnings.

- Ten selected public employer sources refreshed, not every configured employer.
- 175 descriptions retrieved in this run, including full-board Glean content; 363 previously cached descriptions retained in the SmartRecruiters passes.
- Stored active records: 7,859 → 7,992. These are raw records, not eligible opportunities.
- Default review feed: **28 → 28**; zero fully shortlisted jobs. Two additional review entries appeared while other entries left the candidate set. No claim that 28 jobs are new or fully verified.
- New review entries: Bosch **AI/ML Expert** (one-year stretch; office arrangement/pay unconfirmed) and Haptik **Voice AI Engineer (Hybrid)** (Mumbai, published full-time; numerical experience, salary and suitable scale unconfirmed).
- Eight sources remain partial in this pass; two completed their declared scopes. The Haptik completed scope is only its configured single position. Sopra Steria reported one unavailable page and one without verifiable JobPosting data.

The official Amazon and Wipro requisitions found during research remain manual leads because their fetched pages did not expose verifiable structured job details to this reader. No inferred/marketing description was substituted. A closed TCS NQT programme and the current Cognizant three-year-degree Analyst Trainee route are not advertised as matching BTech ECE openings.

## Compatibility and validation

Existing IDs, aliases, saved jobs and application history are preserved. Whole-listing opening, overlays, filters, map gestures and both live/static views remain unchanged. Full-time/role-family fixes from the preceding local work remain in this checkout; unknown employment type is review-only, not confirmed permanent employment. API source-completeness fields are additive.

Validation: 159 Python tests, 13 JavaScript tests, and isolated live/static/map/gesture/overlay/filter/notification/log browser regressions. Live discovery used public read-only employer sources and existing permission/cooldown checks. No real applications were submitted. No paid model calls ran.

## Remaining work

Expand official-page coverage where usable public evidence exists, add tests from manually adjudicated false positives/negatives, and verify full-time/experience facts before improving ranking. Unsupported portals, access restrictions and thin job descriptions stay explicit gaps. LLM-assisted applications and cold outreach remain lower-priority follow-on work; this chat is not a continuously running model backend.

References: [Glean careers](https://www.glean.com/careers), [Sopra Steria India jobs](https://careers.soprasteria.in/jobs), [Haptik careers](https://www.haptik.ai/careers), [SmartRecruiters posting objects](https://developers.smartrecruiters.com/docs/objects). Detailed employer observations and proof links are in the two employer audit JSON files.
