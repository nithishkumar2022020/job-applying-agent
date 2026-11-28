# Continuous search and browser alerts

## Small first release

Uses the existing Python backend, SQLite database and website. No native app, Swift helper, service worker, Web Push subscription, cloud hosting or paid API. Searching and employer research do not submit applications, use platform accounts, upload resumes or send mail. Work remains on `gemini`; no push or deployment.

The per-user macOS LaunchAgent runs the local API and scheduler after login, independently of Codex/Terminal/browser tabs. It binds only to `127.0.0.1:8011`. While enabled and plugged in, an AC-only `caffeinate -s` assertion allows the display to sleep but discourages system sleep. It does not change system power settings or guarantee operation through explicit sleep, lid closure, shutdown or logout. Network discovery pauses on battery/offline/unknown power state. An ongoing run receives a cooperative stop request; its current employer fetch may finish before stopping. On return, overdue work runs once rather than replaying every missed interval.

## Use

Open http://127.0.0.1:8011/ and select **Alerts & engine** or **Source activity**. The panel shows service state, last completion, next scheduled search/research and failures. Pause/Resume controls scheduling and the AC assertion; the existing Stop button stops the current job only.

Click **Enable browser alerts** yourself and allow notifications in Chrome/Edge and macOS if prompted. Use **Test notification** to verify actual OS delivery; check macOS Focus and browser notification settings if no banner appears. This explicit test does not represent a real lead and may be requested during quiet hours. Keep this local RoleAtlas tab open. Background, suspended or discarded tabs can delay notifications; closed tabs do not receive them. Closing the tab does not stop searches. Alerts remain in the private SQLite inbox and appear when you return. Published static pages cannot run the engine or access its private alerts.

Permission is never requested on page load. Browser tabs coordinate through Web Locks and backend claims. A notification is marked **requested**, not “seen” or “delivered.” Clicking a notification or explicitly marking an inbox entry read changes its read state. Constructor/notification errors can release a claim; abandoned claims expire after 90 seconds. A crash between OS notification construction and acknowledgement can still cause a retry; this is not an exactly-once OS delivery guarantee. A single catch-up notification represents up to twenty pending alerts per poll rather than opening one popup per listing.

## Discovery and alert policy

- Search enabled public employer feeds every six hours; a completed manual refresh also resets the six-hour timer. Manual API searches, scheduled searches and CLI searches share a cross-process file lock. Direct HTTP connectors use a two-second per-host courtesy gap in background mode; library connectors retain their own access/rate policies. Per-request network timeouts remain bounded by the existing connectors. Background source failures cool down for six hours; access/robots/certificate restrictions cool down for seven days. Cached records are never closed merely because a source failed or cooled down.
- Research up to twenty coverage gaps daily: ten MNC/product targets and ten AI/data/stack targets. Spare slots use remaining catalogue priority. Readable manual gaps rotate after thirty days; restricted gaps after seven. Older unrestricted three-page research can receive one upgraded six-page inspection without waiting thirty days; restricted records still honour their cooldown. Empty research queues are honestly reported, not filled with invented sources.
- Career navigation now favours actual job-search/opening pages over culture pages and permits up to six bounded official-page inspections. Newly linked scheduled feeds stay disabled until a listing retrieval succeeds with complete listing scope. Deferred details may still make source health partial. Failure leaves the candidate feed disabled for later review.
- Existing broad stored listings include technical roles beyond the profile's experience level. The personalised feed and alerts still use the existing profile: India office/hybrid preferences, exclusions, experience ceiling, salary exceptions and explicit uncertainty. No new vacancy quota is promised.
- Existing leads form a silent first baseline. First observations from newly enabled sources are review/backfill entries rather than notification floods. Canonical IDs/aliases suppress rediscovery; later confirmed experience/office fit can produce one additional alert.
- Strong alerts require current verified details, confirmed experience/office fit and a relevant track. Salary can remain undisclosed or covered by the existing exception, explicitly labelled; other eligibility warnings stay review-only.
- Strong alerts are batched with a five-minute delay and held between 10pm and 8am IST. They are revalidated before notification claims. New uncertain/backfill leads enter one 9am IST review digest. If unavailable then, the service creates one catch-up digest when it returns. Digest entries retain their original uncertainty; they are not promises of eligibility.

## Manage the service

Run from the repository with its existing virtual environment:

```sh
.venv/bin/python main.py service install --port 8011
.venv/bin/python main.py service status
.venv/bin/python main.py service stop
.venv/bin/python main.py service start
.venv/bin/python main.py service restart
.venv/bin/python main.py service uninstall
```

Install writes `~/Library/LaunchAgents/dev.roleatlas.discovery.plist` and uses this checkout's Python/code. Keep the checkout and `.venv` in place. Moving them requires reinstalling the service. macOS may require permission for the Python process to access Documents. Logs are in ignored `data/service-logs/`; request access logging is disabled in service mode. Stop/uninstall preserves jobs, alerts, saved aliases and application history. Stop unloads the service for this session; uninstall removes the login registration. Reinstall/start does not reset your persisted Pause setting.

`main.py gui` remains available for ordinary foreground use without automatic scheduling; do not run it on the same port as the installed service. `main.py service run --port 8011` runs the background-enabled API in the foreground for diagnosis. No administrator-level daemon is installed.

## Interfaces and tests

Additive endpoints: `GET /api/engine`, `POST /api/engine/settings` (`enabled`), `GET /api/alerts?before=ID`, `POST /api/alerts/claim`, `POST /api/alerts/ack` (`ids`, `token`, `action`: `read`, `requested`, `release`). Existing Host/Origin checks protect mutations. Read endpoints are private local data and the API must not be exposed publicly. Alert tables are additive; no existing job/profile/history migration deletes records. Clicks use the existing canonical/archive lookup. `#job/ID` deep links open the same listing overlay.

Tests: `test_continuous.py` covers baseline/aliases, fit transitions, claims, quiet hours, digests, battery/offline scheduling, recovery, locking, source rotation/activation and API protection. `check_alerts_browser.py` uses an explicitly mocked Notification API and synthetic jobs to test opt-in, multi-tab suppression, catch-up, click/read/open, HTML escaping, denied permission, constructor failure and responsive layout. It does **not** prove real macOS notification delivery. Existing Python, JavaScript, map/overlay and isolated autofill regressions remain required. A real browser notification still needs user-granted permission and manual verification. No 24-hour reliability claim is made from a short smoke test.

Local activation on 28 November 2026: the per-user service was installed on port 8011, charger/network detection and the AC assertion were observed, and the first scan completed. It attempted 108 feeds, deferred 25 under cooldown, and recorded 16 fetch failures without deleting their cached records. The resulting database held 7,850 active stored records and 52 profile-relevant review leads, zero fully assessed shortlist matches; these are not all fresh verified vacancies. Thirteen new review updates entered the inbox without claiming OS notification delivery. Final regression results: 103 Python tests, nine JavaScript tests, existing live/static map/gesture/overlay checks, responsive/theme fixtures, browser-alert fixtures and isolated autofill checks passed. No main push/merge/deployment or cold-mail changes.
