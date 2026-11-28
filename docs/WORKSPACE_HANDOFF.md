# RoleAtlas and Correspond handoff

**Newest release:** `CONTINUOUS_SEARCH.md` describes the lightweight login service, six-hour searches, daily staged employer-feed discovery, browser notifications and durable private inbox. This supersedes the earlier "no scheduler" limitation, but real browser notification delivery requires user permission and a short local test is not a 24-hour soak result. Native apps, true Web Push, paid services and auto-submission remain excluded.

**Current local release, 28 November 2026:** review `SOFT_DISCOVERY_RELEASE.md`, `candidate-comparison.json` and `discovery-coverage-audit.json` first. Graphite/terracotta styling, assessment version 10 and source-completeness contracts supersede the historical checkpoints below. Candidate reassessment: 36 → 39 review leads, 34 retained, five added from cached role evidence and two excluded. No push, main merge, deployment, application submission or cold-mail changes.

Status recorded on 28 November 2026, India time. Neither product has been committed, pushed or deployed by this work. Main and the production GitHub Pages site remain untouched.

## RoleAtlas — jobs product

- Checkout: `/Users/nithishkumarreddy/Documents/Codex/2026-11-17/bu/work/job-applying-agent`
- Branch: `gemini`
- Local preview: `http://127.0.0.1:8011/`
- Start: `.venv/bin/python main.py gui --port 8011 --no-browser`

The redesigned professional workspace follows the portfolio's charcoal/mint language, with self-hosted variable fonts and a selective serif accent. It includes explicit selectable filters, state/UT selection, job detail drawers, browser-local saved jobs, company research filters/CSV export, scan activity/history, a profile form/advanced editor, appearance switching and responsive mobile navigation.

### Verified research outcome

| Measure | Observed outcome |
| --- | ---: |
| Curated employer research entries | 617 |
| Entries processed by bounded career-page research | 617 |
| Distinct configured automated feeds after alias repair | 126 |
| Successfully checked feeds | 91 |
| Feeds reporting access/source errors | 35 |
| Distinct employers represented by successful feeds | 74 |
| Companies remaining manual/research-only | 509 |
| Active stored listings across the bounded feeds | 5,289 |
| Profile-relevant leads needing review | 28 |
| Fully verified shortlist matches | 0 |

These figures are not claims that every feed is complete, every employer is currently hiring in India, every startup meets a headcount threshold, or every review lead satisfies salary/experience/work-mode requirements. Public career pages and boards can change. Many Workday checks returned robots/access errors; those were recorded rather than bypassed. Company cards distinguish observed India listings from unconfirmed India hiring.

The initial expanded pass checked 127 configured feeds. One canonical URL/token alias was removed, and 20 affected multi-board feeds were rechecked after unique source-name migration. This fixes the failure mode where a later subsidiary board could hide an earlier board's saved jobs. Full and scoped run metadata remain in the activity history.

### Relevant scope and safeguards

The profile retains B.Tech ECE, 2025, six months full-time experience tracked separately from internships, immediate joining, India authorization, GenAI/Python deployment stack and a minimum ₹5 LPA target. Telangana, Andhra Pradesh and remote roles are excluded by default. Unknown salary, office arrangement, employer size or eligibility stays under review. No applications were submitted.

Discovery uses public employer sources without portal logins. The supervised browser extension still requires per-preview approval and manual submission. It does not guess answers or bypass verification challenges. Private profile exports and resumes are not bundled into public snapshots or extension ZIPs.

### Maintenance and validation

```sh
.venv/bin/python scripts/expand_employers.py --limit 40
.venv/bin/python main.py search
.venv/bin/python scripts/export_snapshots.py
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/apply_rules.test.cjs
```

33 Python tests and 3 JavaScript rule tests passed, along with isolated live/static desktop/mobile workspace checks and synthetic-form extension checks. Browser tests do not submit real applications. CI uses a dedicated synthetic database, not the product database, and never needs employer network access for its browser regression.

Live preview changes are local. Review the legacy tracked private files and source diff before any public branch push or deployment.

## November 28 revision — distinct job board and early-career policy

The jobs UI now uses a light, horizontal-navigation jobs-board layout with compact search, white cards, forest-green accents, Inter typography, desktop quick view and direct application links. The portfolio-style sidebar, large marketing hero and serif styling have been removed. Mobile uses responsive navigation and expandable filters.

Experience is the first filter and defaults to a maximum required minimum of one year. A 0–2-year range remains reviewable because its lower bound is zero; one-year minimums are explicitly stretch against six months verified full-time experience. Education-duration numbers no longer masquerade as experience. Requirements above one year are excluded by default. Assessments are versioned to invalidate stale persisted results after policy changes.

The ₹5 LPA target now exempts curated MNC/product-company categories. Unpublished/unparsed salary remains reviewable for all employer categories; no salary is assumed. Other employer categories with verified below-target published salary remain excluded. The UI includes selectable experience, unknown-pay and salary-exception controls, committed with Apply filters.

Verified official-position watchlists were added for Accenture AIOC-S01665346 and Qualcomm 446721997186 / 446721778413. The supplied Accenture listing is Pune, with 0–1 years in the detailed requirements; office arrangement is not confirmed. Qualcomm's supplied Associate Engineer is Bangalore/on-site, with numeric experience unstated. Its related WLAN Firmware associate role is included with stack/eligibility review, not treated as a confirmed GenAI match. These readers check robots/access restrictions and retire closed links; they are not full-company search coverage. Qualcomm's broader search returned 429 and was not bypassed.

After the bounded three-position refresh: 128 enabled feeds, 93 successful feed checks across 76 employers, 35 source errors, 5,292 active raw listings and 22 review leads; zero fully verified shortlist matches. The 617-company catalogue is a research universe, not complete automated coverage or a vacancy count. Earlier expansion counts above are historical.

Validation: 42 Python tests and 3 JavaScript tests, isolated live/static desktop/mobile workspace regression and synthetic extension regression passed. Local preview remains on port 8011; no commits, public push, main deployment, applications or emails were performed for this revision.

## November 28 follow-up — map and Impeccable-guided simplification

The user requested a StartupArena-inspired map and then rejected the generic card/colour/font styling. Reviewed `pbakaus/impeccable` Codex skill v4.11.1 guidance (Operate, typography, simplification, craft). No third-party installer, hooks, binary or live-agent automation was run. `DESIGN.md` / `PRODUCT.md` capture the brief. Public Sans, restrained slate-blue, divided listing rows, smaller inline statistics and flatter panels replace the last card/Inter/green treatment. `web/workbench.css` owns the current visual system; do not stack a new skin over it.

List/Map toggles share applied filters. City pins group when close on screen, select city results, and have accessible button alternatives. Counts are distinct listings, even for multi-city roles. Unpinned jobs remain visible, and unknown city coordinates are never invented. All coordinates are curated approximate city centres, not office addresses. Remote jobs do not receive office pins. Assessment version 4 invalidates old cached assessments to add `map_locations` and known city/state evidence.

Leaflet 1.9.4, its licence and unmodified Natural Earth v5.1.2 public-domain land geometry are bundled locally. No tiles, geocoding, location permission, remote fonts or external runtime map data are used. Failed map assets retain city-list fallback. Sources/provenance are documented under `web/vendor/README.md`.

StartupArena terms section 6 explicitly prohibit scraping/automated access. User confirmed no reuse permission and requested simulated manual scraping; that evasion was not implemented. Registry/source UI and map explain manual-only access. No StartupArena job records, coordinates or catalogue were imported; employer-direct discovery remains the data source.

Current 22 review leads map to four cities (Bengaluru, Hosur, Pune, Sanand). This is the profile-filtered result, not a claim that there are only 22 jobs in India. Existing source coverage remains 128 enabled feeds, not complete employer coverage. Main and the cold-mailing product remain untouched.

Validation: 47 Python tests, 7 JavaScript tests, isolated live/static map/list and extension regressions pass. Map checks include staged versus applied filters, city selection, unpinned jobs, missing-library fallback, font loading, zero external requests and mobile overflow. Preview remains local at port 8011. No commit, push or production deployment performed.

## November 28 — state detail, real 3D and additional India feeds

Preserved the approved Public Sans/divided-row design and added restrained depth to search actions/map. The local 2D map now draws 36 state/UT polygons and names. Boundary source: geoBoundaries gbOpen/DataMeet, CC BY 2.5 IN; provenance and hash in `web/data/india-states-provenance.json`. Metadata reference year 2011 / build November 2026 is disclosed, not represented as a legal boundary guarantee.

`web/map-3d.js` lazy-loads pinned local MapLibre GL JS 6.20.0 and its worker for actual WebGL pitch/rotation. Columns encode counts, not buildings/elevation. Both default modes remain local-only. An explicit checkbox loads OpenFreeMap Liberty roads/neighbourhoods and available close-zoom 3D buildings, with IP/viewed-area disclosure, retained provider attribution and no candidate data transfer. Returning to 2D or disabling details restores local-only sources. Real public live-style/building loading was verified; a style-load timing defect found during QA was fixed and receives mocked-provider regression coverage. WebGL/library failure falls back to 2D/city results.

Five new verified employer ATS feeds: QAD, Eurofins, NEC Software Solutions, BETSOL and Konecranes. A six-source bounded scan fetched 165 listings; Bosch timed out and its cache was retained/labelled, not silently removed or reconfirmed. A source page-cap guard now refuses incomplete pagination rather than retiring unseen records.

Matching now recognises product/application support and test-analyst titles; explicit fresher eligibility and explicit hybrid/on-site/remote statements are parsed conservatively. Apprenticeships and local-residency requirements have review warnings. Diploma-only field-service tracks without stack evidence are excluded. A geography fix stops 'Hosur Road Bangalore' from becoming a fabricated second city. Assessment version 6 invalidates earlier cached results.

Final snapshot: 622 employer research entries; 133 enabled feeds; 97 successful checks across 80 employers; 36 current source errors; 5,457 active raw listings; 36 review leads (previously 22); zero fully verified matches. Five mapped cities: Bengaluru, Pune, Mumbai, Coimbatore and Sanand. Counts are not claims of exhaustive coverage, fresher eligibility or verified compensation. Expandable screening reasons explain the raw-to-review reduction.

Validation: 53 Python tests, 8 JavaScript tests, live/static desktop/mobile UI, actual local WebGL, default-no-external-request checks, state geometry, mocked opt-in style switching and failure fallbacks. No applications, emails, commits, pushes or main deployment. The discovery/review workspace is usable; unattended auto-apply, complete employer coverage and a verified always-on schedule are not delivered or claimed ready.

## November 28 — dark maps, gestures and centred job overlays

Rebalanced the dark palette and themed map geography/labels/markers/controls/attribution. `RoleAtlasMap.themePalette` supplies actual 2D/3D layer colours; changing theme preserves camera/filter state. Optional live detail switches Liberty/Dark provider styles only if the visitor already opted in. The public dark-style JSON was verified. Default theme changes cause no external requests.

Removed the side Quick view panel. Listing titles and Quick view consistently open a centred native `<dialog>` across desktop/mobile, with full details/application link, focus containment, body-scroll lock, Escape/close/backdrop dismissal and visible focus restoration. Existing list layout remains flat and now has two columns (filters + results).

Explicit disabled-zoom settings were the gesture root cause. Enabled Leaflet wheel/touch/double-click zoom and MapLibre scroll/touch zoom/rotate/pitch. Map-only touch-action and overscroll capture prevent the page/browser from stealing gestures. Isolated two-touch CDP events increased 2D zoom from 4 to 6 and 3D zoom from about 3.38 to 4.97; real wheel events also change both map cameras.

Validation: 53 Python tests, 9 JavaScript tests; expanded live/static workspace regression covers dark/light layers and mocked live provider styles, real wheel/two-finger zoom, centred overlays, focus/Escape/backdrop, mobile layout and fallback/privacy controls. Dark 2D/3D and overlay screenshots were visually inspected. Job data/policy unchanged; 36 review leads remain. No main deployment, push, applications or emails.

## November 28 — character, purposeful motion and whole-row opening

Added a geometric dimensional compass masthead with copper/slate needle, hover-led movement and a colour accent on India. Preserved Public Sans, flat divided rows, dark mode and all map behaviour; no marketing hero, gradients, fake office data or new external assets. Row hover/focus, theme colours, explicit tab/view/filter changes, save feedback and overlay entrance use short transitions. Polling does not call the entry-animation helper. Reduced motion suppresses scripted effects and CSS effects including the dialog backdrop; the new test found and fixed the backdrop exception.

Blank row padding, company names, metadata and other non-interactive content open the existing centred job overlay. Title and Quick view still work; Save/Apply controls are excluded from row activation. Selected text is protected. Keyboard access stays with native title buttons instead of adding an invalid nested article/button role; row-origin overlays return focus to their title.

Validated 53 Python tests, 9 JavaScript tests and expanded isolated live/static browser checks for whole-row opening, independent Save/Apply, text selection, zero reduced-motion animations, centred overlays, dark/local/live map styles, wheel/touch zoom, mobile and privacy/fallbacks. Light/dark/mobile screenshots were inspected; mobile overflow is absent. The stopped local preview was restarted on port 8011. Job data remains 36 review leads; no production deployment, commits/pushes, applications or emails.

## Correspond — separate cold-mailing product

- Checkout: `/Users/nithishkumarreddy/.codex/worktrees/cold-mailing-bot/job-applying-agent`
- Branch: `cold-mailing-bot`
- Local preview: `http://127.0.0.1:8021/`
- Start from that checkout using the jobs runtime: `/Users/nithishkumarreddy/Documents/Codex/2026-11-17/bu/work/job-applying-agent/.venv/bin/python -m cold_mailer.main --port 8021`

It is a standalone product, not mounted inside the jobs API. It provides source-backed recruiting contacts, explicit permission evidence for personal addresses, factual role-specific drafts, exact-revision approval, suppression/do-not-contact controls and approved `.eml` downloads. Edits invalidate approval. Three official recruiting-source references are provided separately, with fit warnings; no contacts are silently imported.

34 focused tests and isolated desktop/mobile browser checks passed. Zero emails were sent and no real contacts were imported. The private sender profile is ignored by Git; the sample uses generic identity details. The inherited legacy files require a separate privacy review before public publication.

The connected Codex Gmail identity was verified as the user-requested account. This connector grant is **not** an OAuth credential for the standalone application: direct in-app Gmail sending is not implemented or represented as connected. It needs a separately designed OAuth integration and an explicit sending/review policy before moving beyond drafts.
# Current release review — 28 November 2026

Local branch `gemini`; no push, merge or deployment. See `SOFT_DISCOVERY_RELEASE.md` for the current graphite/terracotta design, discovery contracts, compatibility and validation, `candidate-comparison.json` for reassessment changes and `discovery-coverage-audit.json` for the 20-employer gap audit. The figures and visual descriptions below are historical checkpoints, not the current contract. The separate cold-mailing branch is untouched.
