# RoleAtlas — employer-first career workspace

Discovery is separate from application automation. Search reads public employer/ATS feeds, persists listings in SQLite and shows them immediately through the local API, even when no application has been started. No browser session, portal login, API key, resume upload or application submission is involved.

## Run locally

**Private Gemini setup:** Run `.venv/bin/python main.py credentials setup` in your Terminal for hidden, one-time local key entry. Existing backends need one restart; subsequent launches load it automatically. No key is committed or exposed to the extension. See [local Gemini setup](docs/LOCAL_GEMINI_SETUP.md).

**Supervised Playwright runner:** Known-fields-first filling, bounded navigation, reviewed answer reuse, approved PDF uploads and separately approved final clicks are available locally. See [setup and safety scopes](docs/PLAYWRIGHT_APPLICATION.md). Pairs retain the supplied LaTeX and archive privately by company; broad employer compatibility is still being verified.

**Diagnostics and extension updates:** Source activity now includes persistent, filterable activity/error logs, history, live following and redacted NDJSON downloads. Apply assistant displays the local unpacked-extension path/version so you can load it once and reload changed files instead of downloading ZIPs repeatedly. See `docs/LOGGING_AND_EXTENSION_UPDATES.md` for limits and store-versus-local update options.

**Continuous-search release:** six-hour searches on charger, daily employer-feed research, browser notifications and a private alerts inbox are available through the lightweight login service. No native app or Web Push infrastructure. See `docs/CONTINUOUS_SEARCH.md` for installation, limits and tests. After installing, use **Alerts & engine → Enable browser alerts** and leave the tab open. The initial scheduled scan is discovery-only; alerts never auto-apply.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
test -f config/profile.yaml || cp config/profile.example.yaml config/profile.yaml
.venv/bin/python main.py gui --port 8011
```

Open http://127.0.0.1:8011. **Discovery activity → Refresh job discovery** refreshes employer feeds. Existing saved listings load immediately. **Apply filters** commits your selections; state/UT filters offer select-all and individual deselection. A listing title or **Quick view** opens a centred modal overlay with the full description, source, fetch time, stack evidence, eligibility warnings and official application link. Escape, the close button and backdrop clicks dismiss it; background scrolling is locked and focus returns to the invoking control. Saved jobs are browser-local.

**Company outreach:** active listings also offer **Draft company outreach** in quick view. This opens the separate local Correspond product with public job metadata previewed—no profile export, automatic research or sending. See `docs/OUTREACH_HANDOFF.md` for setup, explicit review and privacy boundaries.

The search-desk UI uses horizontal navigation, open divided job rows, graphite/terracotta actions, padded soft surfaces and self-hosted Public Sans. Experience appears first; centred details and direct company application links keep review accessible without a side panel. Dark mode uses coordinated surfaces, legible controls and matching geographic layers. The current visual system applies reviewed Impeccable guidance without installing its hooks/live automation; see `DESIGN.md` and `PRODUCT.md`. There are no remote fonts, analytics or employer-logo tracking requests. Font licences are included under `web/fonts/`.

The local **Softer design, stronger discovery** release adds source-backed evidence, role tracks, partial-source completeness, archived/legacy saved-ID lookup and explicit freshness. **Experience + office fit confirmed** checks those two facts only; it does not verify salary, degree or all eligibility. Uncertain leads remain visible by default. See `docs/SOFT_DISCOVERY_RELEASE.md`, `docs/discovery-coverage-audit.json` and `docs/candidate-comparison.json` for contracts, audit gaps and the baseline comparison. No automatic submission or deployment is part of this release.

Click anywhere on a listing's plain content or padding to open its overlay; Save and Apply remain independent, and selecting text does not open it. The dimensional compass masthead, row hover treatment, brief view/filter transitions, saved feedback and overlay entrance add character without repeatedly animating polling updates. Reduced-motion preferences disable both scripted animation and dialog/backdrop effects.

## Jobs on a map

Choose **Map view** beside List view. Both use the same explicitly applied experience, state, salary, company and work-mode filters. Select a city pin or the accessible city buttons to inspect jobs there; nearby cities group at lower zoom. **Fit locations** restores the overview. Job details, saving and official application links remain available in map results.

Both map modes support wheel/trackpad scrolling, two-finger pinch, double-click and their zoom controls. Gestures zoom the map when the pointer/fingers are over it; ordinary page scrolling works outside it. Theme changes recolour existing local layers without resetting the camera. An enabled live street layer switches between OpenFreeMap's Liberty and Dark styles; it is never enabled merely by changing theme.

Pins are approximate city centres derived only from the listing location text, **not verified employer office addresses**. Multi-city jobs can appear in multiple cities; the mapped-job total counts distinct listings. Unknown/unsupported city locations remain accessible through **Unpinned** rather than being guessed at a state/India centroid. Remote jobs have no office pin. Location lookup uses curated city coordinates, with no browser geolocation or external geocoder.

The map includes 36 state/UT polygons and names from geoBoundaries/DataMeet, bundled locally with Leaflet 1.9.4 and Natural Earth land geometry. Source metadata reports reference year 2011 and a November 2026 build; this is geographic context, not an authoritative boundary statement. Licence, source hash and transformations are in `web/data/india-states-provenance.json` and `web/vendor/README.md`.

**3D city view** lazy-loads bundled MapLibre GL JS 6.20.0 for a tilted/rotatable scene. Columns encode distinct job counts, not buildings/elevation. Default 2D/3D scenes make no third-party requests. In **Map detail & sources**, explicit opt-in loads live roads, neighbourhood labels and available close-zoom buildings from OpenFreeMap/OpenStreetMap. This reveals IP/viewed area, but sends no profile/resume. Turn it off or return to 2D to restore local-only sources. If 3D/library loading fails, the 2D map and city list remain usable.

StartupArena is a **manual-only** source: its [terms section 6](https://startuparena.gg/terms) prohibit scraping and automated access, and no API/reuse permission was supplied. No catalogue, job data, coordinates, login or paid content was scraped or imported from it; no automation is disguised as human activity. The map includes a direct link for manual exploration. A future integration requires authorised data access and attribution, followed by verification against original employer listings.

All job-platform work stays on `gemini`. The separate **Correspond** cold-mailing product lives in an isolated checkout on `cold-mailing-bot`; it is not mounted in this API or bundled into this site. Main/production are not changed by this work.

CLI:
```sh
.venv/bin/python main.py search
.venv/bin/python main.py status
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
node --check web/app.js
node --test tests/*.test.cjs
```

## Profile and eligibility

The local profile is in `config/profile.yaml` and is editable in the Profile tab. Verified facts: B.Tech ECE, 2025; six months full-time experience, separately tracked internship experience; immediate joining; GenAI/Python/RAG deployment stack; India authorization; hybrid/on-site; exclude Telangana and Andhra Pradesh. The ₹500,000 annual salary target applies to other employers: MNC/product-company roles below that target and listings with undisclosed pay are included for review.

Unverified salary, employer scale, degree/batch eligibility, experience or work arrangement is flagged **review**, never represented as a confirmed shortlist. The default maximum required experience is one year. A one-year minimum is explicitly a stretch against six months verified full-time experience; requirements above one year are excluded. A 0–2 range has a minimum of zero and is eligible for review. Education durations do not count as work experience. The UI permits narrower or broader filters; include excluded listings to inspect roles outside the profile policy. Matching uses explainable keyword/requirement heuristics, not a guarantee of eligibility. Inspect the full employer description before applying.

The default employer order is product-based companies, MNCs, fintech, private equity, mid-sized, small, startups. Category and size metadata is curated and may need re-verification; it is not a legal employer classification.

## Sources and limitations

The pinned CareerAgent provider/catalogue integration is documented in
[the local discovery port guide](docs/UPSTREAM_DISCOVERY_PORT.md). Its bulk
catalogue entries remain unverified candidates until individually probed and
reviewed; they are never presented as a count of relevant vacancies.

### Employer research universe

`config/employers.json` contains 622 curated research entries across product software, IT services, banking/insurance, fintech, private markets, industrial/semiconductor, established global capability centres, AI-focused firms, digital engineering, consumer platforms, growth startups and public-sector/research organisations. This is deliberately **not** presented as every company in existence, a verified headcount database, or a list of current vacancies. Employee scale and startup compensation stay unverified unless sourced.

The latest bounded expansion adds QAD, Eurofins, NEC Software Solutions, BETSOL and Konecranes India ATS feeds. They fetched 165 real listings; a concurrent Bosch refresh timed out and retained explicitly labelled cached jobs. Final screening yields 36 review leads from 5,457 active raw listings, with 133 enabled feeds, 97 successful checks and 36 source errors. This is not complete India coverage. An expandable screening breakdown explains why overseas, senior, high-experience and nonmatching roles do not appear by default. Diploma-only field-service roles without stack evidence are excluded; apprenticeships and local-residency conditions are labelled for review.

The Companies tab distinguishes checked feeds, ready-to-scan feeds, source failures and manual-only coverage. It offers industry/coverage filters, company search and CSV export. Feed counts and distinct-employer counts are tracked separately. Public career-page research respects robots/access failures; no account or blocker bypass is used. Only named or employer-linked ATS boards are promoted, not guessed company-name slugs.

```sh
.venv/bin/python scripts/expand_employers.py --limit 40
.venv/bin/python main.py search
.venv/bin/python scripts/export_snapshots.py
```

Research uses two workers and at most three candidate pages per employer. Unsupported/private/blocked platforms remain clearly manual. The catalogue can grow by adding reviewed official website entries, then rerunning research. Existing enabled feeds are maintained in `config/discovery_sources.json`; canonical identities prevent URL/token duplicates, and multi-board labels are unique so one subsidiary board cannot erase another's listings. The activity view preserves recent full/scoped scan history.

`config/discovery_sources.json` declares the bounded search universe. Public Greenhouse, Lever, Ashby and SmartRecruiters feeds plus selected employer pages and Openroles connectors are supported. Employer feeds are fetched before optional portal connectors. HTTP failures, robots restrictions and missing descriptions are visible in Source health. No CAPTCHA, login or access-control bypass is attempted.

- TCS, Infosys, Wipro, Cognizant, HCLTech, KKR and Blackstone have official manual entry points where no tested automated connector is available. These links are **not** counted as discovered vacancies.
- Apollo's public Workday board is linked from its official India career page. If robots/access cannot be confirmed, the connector reports failure instead of bypassing it.
- LinkedIn/Wellfound are supplemental manual India directories. Indeed/Naukri JobSpy connectors are optional and disabled by default; install `python-jobspy==1.4.1` before enabling them. Public feeds do not require those accounts.
- Feeds have request/detail limits; this is not an exhaustive internet search or a promise to find every opening.
- Accenture and Qualcomm have explicit official-position watchlists, not complete board coverage. Accenture pages are verified against their requisition IDs; Qualcomm uses its public, robots-allowed position-detail endpoint. Closed listings are retired, and blocked/rate-limited requests are reported without bypass. Add verified URLs/position IDs to the registry to expand these watchlists.
- Company pages, salaries and policies can change. A fetched listing is not proof that a vacancy remains open or that an application was submitted.

Every successful source response is stored transactionally and retires listings absent from that response. A failed source retains its cache, with an explicit latest-check failure warning. Stop requests finish the in-flight source before exiting, rather than pretending a running HTTP worker was cancelled. Duplicate source/ATS IDs are upserted; distinct employer requisitions remain separate.

## Static hosting

GitHub Pages/Cloudflare Pages serve only `web/`; they cannot run Python, perform live scans or host the private API.

A completed local search generates `web/data/jobs.json` and `web/data/employers.json`, containing public job data, source health, non-contact search preferences, the employer directory and aggregate counts—not candidate contact details or the resume. Publishing `web/` shows that dated snapshot. A hosted page does not silently connect to localhost. For live operations use the local dashboard; remote connection is explicit and requires adding its exact origin to `DASHBOARD_ORIGINS` on the backend. HTTPS pages may block HTTP localhost mixed-content requests, so the local dashboard is preferred.

The Pages workflow builds a new snapshot before publishing and is restricted to main/master. This branch does not deploy over the stable site. There is no background scheduler in this patch; run a fresh scan explicitly or configure a separate trusted scheduled runner later.

## Application safety

Legacy browser automation and automatic submission entry points remain paused pending separate approval-safety fixes. Opening or draft-filling a listing never marks it submitted. Application history stays distinct from discovered jobs. Discovery does not parse or upload the resume and does not run the old automatic Gemini resume sync.

### Supervised browser extension

The private provider-independent [candidate knowledge graph](docs/CANDIDATE_KNOWLEDGE.md)
shares confirmed facts with the existing answer pipeline. Its local JSON graph
and evidence queries retain provenance, unknowns, country scope and approval
boundaries; swapping LLM providers does not replace the candidate's knowledge.

Open the local dashboard's **Apply assistant** tab. Download/unzip the extension ZIP, then load the extracted `review-and-fill` folder using Chrome/Edge's **Extensions → Developer mode → Load unpacked**. Alternatively load the repository's `extension/` folder directly. This is an unpacked development extension, not a Chrome Web Store release; it is not installed automatically.

Save your details in the website's **Profile** tab, then use **Apply assistant → Connect extension** and enter its one-time code in extension Settings. Paired extensions refresh the website profile automatically—no repeated JSON export/import. Offline profile import remains an optional fallback. Profile values use session storage, not browser sync; the private pairing connection persists until disconnected or revoked.

On browser-granted HTTPS careers/application sites, the on-page launcher makes the assistant available without hunting for the toolbar icon. Known-fields-first mode fills eligible high-confidence saved details before asking about missing information; it never overwrites employer answers. **Scan remaining fields** supports review/correction of uncertain mappings. Previews are one-use, expire after five minutes and bind to the exact page/tab. Stop and rescan when dependent fields change. Updating extension files does not itself grant website access; your browser controls that permission.

Matching is site-independent, not a guarantee that every form works. Supported native and explicitly owned custom controls require unique choices; six months is never rounded to zero or one year. Confirmed history entries remain separate, including internships. Remaining-answer panels provide factual drafts and separately reviewed compensation/work-authorisation choices. Cross-origin/shadow forms, unsupported controls and sensitive attestations still require manual handling. See `docs/APPLICATION_WIZARD.md` and `docs/FIELD_MATCHING.md`.

Optional cloud field classification remains off unless explicitly configured and approved; it suggests known profile-key mappings rather than inventing qualifications. A separate **Active Codex assistance** development bridge can select confirmed fact blocks for actual text-answer proposals or ask for missing information, with no provider API call. It requires an active chat and fresh candidate review, not a permanent background model. See `docs/ACTIVE_ASSISTANT_BRIDGE.md` and `docs/AI_ASSISTANT.md`.

Approved PDF retrieval/attachment, bounded Next-step assistance and final submission each retain separate scopes; they are not authorised by ordinary filling or an assistant recipe. Unknown facts, consent, demographics and passwords are not invented or inferred. The employer may autosave entered values/files before submission. A native form-submit guard is not a sandbox for arbitrary employer JavaScript or a guarantee of no network side effects. See `docs/APPROVED_PDF_SYNC.md`.

Visible CAPTCHA, verification, password login, access-denied or rate-limit signals cause handoff, not CAPTCHA solving, fingerprint spoofing, proxy rotation or blocker bypass. Pacing is for manageable interaction, not an undetectability guarantee. Unknown blockers cannot be guaranteed detectable. For supported native forms only, **Final submission — separate approval** previews one final button and requires a new 60-second approval before one click. Form/answer changes invalidate it; there is no retry, unattended submission or inferred success. Unsupported pages remain manual. See `docs/SUPERVISED_SUBMISSION.md`. The popup does not falsely record an attempted click as a submitted application in the dashboard.

Fixture-only browser regression (requires an installed Playwright Chromium):
```sh
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/check_apply_browser.py
```
These tests intercept all employer URLs with synthetic forms. They do not prove compatibility with every live employer page; verify one real application manually before relying on the extension.

Reference: [Chrome scripting / activeTab](https://developer.chrome.com/docs/extensions/reference/api/scripting), [session storage](https://developer.chrome.com/docs/extensions/reference/api/storage).

The backend binds to loopback only. It restricts Host/Origin access and CORS; do not expose it to the internet without authentication. Existing tracked private files from earlier versions should be removed from public Git history separately if appropriate; new local resume/profile artifacts are ignored.
