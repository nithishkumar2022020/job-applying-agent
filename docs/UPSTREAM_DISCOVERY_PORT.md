# CareerAgent discovery port — local review

## Scope and ownership

This change adds upstream catalogue/provider tooling to RoleAtlas's existing
Python service and database. It does not replace the stack. Extension UX and
known-fields-first filling are being handled separately in the other active
chat; this discovery port must not overwrite that work. No cold-mail changes,
real applications, provider/model billing, deployment or main merge occur here.

## Reproducible source and licensing

`third_party/career_agent/PROVENANCE.json` pins upstream commit
`1d5f668f2465a46534deb952a9ae9613b9f58cc3` and the SHA-256 of the original source
archive. The archive retains original catalogues, provider/detail modules,
configuration, extension source/tests, bridge and licences.

The seeder is AGPL-3.0, not MIT. Extension/bridge components are MIT. Notices and
the original AGPL text are retained; the import makes no claim to relicense
upstream. Any distribution or network-service release requires reviewing and
fulfilling the applicable source/licence obligations. This is a personal-use,
local integration, not a statement that licensing obligations disappear.

Prepare or rebuild without contacting an LLM:

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build:upstream
```

Runtime provider dependencies are pinned separately from optional build tools.
The provider subprocess receives only basic runtime environment variables—not
Gemini keys, the candidate profile, account cookies, proxy configuration or
application documents.

## What the catalogue means

The four original catalogues contain 62,908 rows. Identity-based consolidation
produces 62,889 source candidates and 62,868 distinct company-name strings across
188 declared provider families. The pinned source contains 236 provider module
files. These are **not** 62,868 verified employers, India employers, working
feeds or relevant vacancies. Many entries are inferred/global hostnames.

Each candidate retains original file/index/commit/licence provenance. Existing
catalogued employers are prioritised; established/product classifications are
preserved, including their existing salary exceptions. Importing names never
activates feeds or creates suitable-job records.

## Local workflow

Restart the local backend after reviewing this code. Open **Sources → Expanded
employer/source catalogue**, enter an employer/provider and search. The first
search imports the pinned catalogue into the private database; it does not scan
all employers. Results are paginated in batches of 50.

1. Review the candidate's HTTPS careers/API links and provenance.
2. Probe a selected public source. This shares the existing discovery lease and
   records start/result events in persistent discovery logs.
3. Read the actual result: India metadata count, detail completeness, exact vs
   partial coverage, access failures and last check. Retrieval is not proof of
   ownership or eligibility.
4. Only after a successful probe and explicit employer-ownership review, choose
   **Activate after ownership review**. This adds one enabled source to the
   existing scheduler registry. Activation itself does not run a scan or submit
   an application. Ordinary discovery/relevance/alert processing applies on the
   next scan.

Hosted/static snapshots explicitly require the local dashboard for these
operations. Mutating APIs require the same-origin local dashboard, not an
employer page or the paired extension.

## Provider boundaries

- Public HTTPS only, exact allowlisted hosts and DNS/address guard.
- Robots rules and host courtesy delays; robots failure is not permission.
- Default eight listing requests, two provider pages and a 55-second subprocess
  deadline. Robots requests are additional, bounded by contacted hosts. A
  provider that ignores its page hint still cannot exceed the request/deadline
  guards.
- No authenticated cookies/headers, browser fallback, arbitrary parser command,
  stealth, proxy rotation, blocker bypass or retry after 401/403/429.
- Dependencies that require a browser or alternate transport stay review-only.
  This is a compatibility policy for pinned trusted source, not an OS sandbox
  for arbitrary third-party code.
- Completeness requires an exact reported count, or a nonempty board explicitly
  declared complete by its connector. An unexplained empty board, malformed
  record, unknown geography, truncated result or failed request cannot retire
  cached vacancies.
- India metadata is retained even without descriptions. Dates, employment type,
  pay and office arrangement are not inferred from company reputation or a
  generated summary. Structured description sections are preserved for the
  existing relevance rules. Full upstream detailer execution is not enabled yet.

## Validation and limitations

Public smoke probes on 2 December 2026 IST, without activation:

- Razorpay / Greenhouse: 17 India metadata records, complete listing response
  and descriptions. This is not a claim of 17 eligible fresher roles.
- Freshworks / SmartRecruiters: robots restriction; not bypassed.
- Sarvam AI / Ashby: access stop; no source activation or repeated live probing.

Python tests cover provenance/import idempotency, inactive defaults, existing MNC
classification, distinct requisitions, unknown facts, India filtering, malformed
envelopes and local-origin/activation guards. Node fixtures cover robots,
private/unreviewed hosts, auth headers, rate-limit stopping, count completeness
and unsafe browser dependencies. Isolated browser tests cover catalogue search,
ownership links, persistent failure display and static-page limitations.

An offline comparison of four numeric edge cases rejects wholesale adoption of
upstream `pickOption`: it floors 0.5 years to a zero-year option, chooses between
overlapping ranges and guesses large monetary units. RoleAtlas retains its
stricter rules. Bundled MIT question/widget/submission components and the
network-disabled reference orchestrator are comparison artifacts, **not an
enabled replacement autofill engine**. Repeated Workday histories/custom-widget
comparisons, grounded AI prose generation and approved correction workflows
remain future application-agent work; this release does not claim them complete.
