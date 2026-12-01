# Adaptive employer research

**Update:** The daily execution engine and zero-paid-usage gate are now implemented. The manual bridge below remains supported. See `docs/RESEARCH_RELEASE.md` for activation requirements, limits, current validation and the seven-day observation status. The historical trial below predates the revised mixed-location preference.

## What is live locally

Source activity now includes an **Adaptive research** workspace. It separates a query plan, actual imported search results, official-page verification and follow-up planning. It is not an unattended web-search agent yet. Existing scheduled connector discovery continues independently.

1. Open the local dashboard, then **Source activity → Adaptive research**.
2. Create a plan. Four varied queries cover north-India GenAI, pan-India Python/API work, WITCH graduate hiring and product/MNC alternatives. Queries intentionally do not require every result to mention full-time, office mode or salary; verification applies the profile boundaries.
3. Open each search and add actual results using the employer, exact title and official URL. Opening a search does not mark it executed. Use **I searched this · complete query** when finished, including zero-result searches.
4. **Verify next 3 candidates** reads public, reviewed employer pages. The task runs in the background; progress and decisions remain visible. Repeat for remaining pending candidates.
5. Inspect the inclusion/exclusion reason and official-page evidence. Verified review leads enter the regular jobs database with the normal assessments, warnings, canonical deduplication and saved-ID aliases. Verification is not confirmation of every eligibility condition.
6. After all searches and candidates are resolved, plan a follow-up round. Outcomes change the queries. Each run is capped at three rounds and twelve queries.

The development bridge allows Codex to perform real research using its available search tools and import the results without pretending a Gemini call happened. Configured Gemini field-matching behaviour and credentials are unchanged. No model credentials, resumes or contact information are placed in search queries.

## Verification and safety boundaries

- Employer catalogue identity must match the selected company. The reader accepts reviewed employer domains or an already configured ATS tenant, not arbitrary imported URLs.
- Public HTTPS only; employer-host redirects and robots/access restrictions remain enforced. Redirects to career homepages, missing details, JavaScript shells and title mismatches are unresolved—not accepted vacancies or proof of closure.
- Structured JobPosting data is preferred. Semantic role blocks support Wipro and Amazon plus explicitly marked job-description/location fields. Navigation, scripts, forms and footer text are not role evidence. Search snippets and discovery notes never become eligibility evidence.
- Existing hard exclusions still apply: non-full-time roles, support/sales, senior requirements, remote work and excluded states. Unknown facts remain review warnings. Recruiting-team suffixes no longer turn an actual software engineering title into a recruiting job.
- Research runs and candidate decisions persist privately in SQLite. Import validation is transactional, canonical URLs preserve query provenance, and a changed profile requires a new run. Failed checks do not delete cached jobs.
- Only three candidates are fetched per verification request. The existing discovery lease prevents concurrent scan/research workers. Interrupted checks remain pending and can be retried.
- Research itself does not automatically register every verified position for future checks. A reviewed Wipro position watch is registered in the normal scheduler; it declares only that position, not full-company coverage. Future source promotions should be reviewed for ownership, scope and completeness.
- No applications, emails, anti-bot bypass or paid model requests occur in this workflow. The inherited local API origin protections apply. Do not expose the API publicly without authentication.

## Real development trial — 30 November 2026

Four plan queries and supplemental targeted searches were executed using Codex search, then five candidates were checked by the local verifier:

| Employer | Decision | Explanation |
| --- | --- | --- |
| Wipro | Verified for review | Developer L1 has a specific AI Native Agentic Commerce requirement in the role body. Experience minimum, office arrangement, employment type and pay remain unconfirmed. Added one review lead and a scheduled position watch. |
| Haptik | Verified for review | Voice AI Engineer (Hybrid), Mumbai, structured full-time evidence. Experience/pay/scale still require review. Existing canonical listing, not an extra unique vacancy. |
| Amazon | Excluded | Graduate software requisition is real, but the same posting includes an excluded Telangana location. Recruiting-team wording is no longer the exclusion reason. No invented location-specific requisitions were created. |
| Accenture | Needs review | The searched requisition redirected to general job search. No vacancy imported; not labelled closed solely from that redirect. |
| Ericsson | Needs review | Public response did not expose a single verifiable listing title/body. Search snippets were not substituted for missing official details. |

During this bounded trial the database changed from 8,002 active raw listings / 36 review leads to 8,004 / 37. The two additional raw records were Wipro and the excluded Amazon record. Raw job count is not eligible-job count. These counts describe this trial, not full employer-market coverage or permanent totals.

## Remaining work

The next step is a budgeted search-provider adapter that executes these same persisted queries, records real result provenance, verifies candidates and requests follow-up rounds. It must report outages/cost limits honestly and must not turn a planned query into an executed one. The current bridge is intentionally manual; it does not claim 24/7 autonomous LLM research. Application automation and cold outreach remain lower priority.

## Validation

- 187 Python unit tests and 13 JavaScript tests pass.
- Isolated research browser test covers planning, importing, safe rendering, background verification, light/dark and mobile/tablet/desktop widths.
- Existing isolated live/static workspace, maps (wheel/pinch), overlays, reduced motion, alerts, logs and release regressions pass.
- No live employer applications, messages, model calls or personal browser sessions were used for tests.

Run the isolated browser suite with:

```sh
.venv/bin/python tests/check_research_browser.py --regressions --executable '/path/to/Chrome for Testing'
```

Changes remain local on `gemini`; nothing in this release is pushed, merged or deployed.
