# Approval-only agent checkpoint

## Branch and scope

RoleAtlas development remains on `gemini`; Correspond remains on `cold-mailing-bot` in its isolated checkout. Neither product is merged into main or deployed to GitHub Pages. Initial existing changes were pushed as `42b98a6` and `d868430` before this increment. Later reviewed commits contain the features below. Private profile, database, credentials, downloaded JSON and resume files are excluded from current branch tips; deleting a tracked file does not erase historical Git copies. History was not rewritten.

## RoleAtlas

- Extension 0.3.0: deterministic matching remains local. Optional AI suggests profile keys for unresolved field metadata only, with disclosure consent, exact extension-origin allowlisting and optional loopback permission.
- Gemini is primary; a configurable compatible/local endpoint is available without automatic fallback. AI defaults off. The current process has no Gemini key and no project `.env`; the inherited Gemini 2.0 setting is retired. Activation requires a locally configured supported model/key and an explicitly enabled service environment. Configuration status does not test a key or prove model access.
- Atomic daily request-attempt limits survive restarts. Limits are not a monetary billing guarantee; no paid call was run. Failures/timeouts do not trigger automatic retries or generated fallback answers.
- A separate final preview permits one individually approved click on strictly supported native forms. Approval expires after 60 seconds; changes invalidate it. No automatic Next/Apply sequence, attestation selection, upload, CAPTCHA/login bypass or overnight submission occurs. Clicks remain unconfirmed, with session-only last-activity status; dashboard submission history is not fabricated.
- Dynamic/custom/embedded forms frequently require manual completion/submission. No real employer compatibility or credential test has been performed.

## Correspond

The separate product now supports optional Gemini **ordering/spacing of existing protected fact blocks**, a persistent proposal review queue, before/after comparison, event history, stale-revision protection and mandatory message reapproval after applying changes. This is not freeform humanisation, fact verification, automatic contact research or inbox connection. Local layout is labelled non-AI. A published recruiting-source reference is not automatically imported or verified as a current vacancy.

No Gmail OAuth credential, sending client, real mail send or follow-up scheduler is implemented. The accepted future pilot is up to five individually approved emails/day to appropriate published recruiting contacts, with explicit career-enquiry permission for personal addresses and no automatic follow-ups. That policy is not represented as an active sending service. See Correspond's own `docs/outreach.md` for activation and deferred scope.

## Validation

- RoleAtlas: 123 Python tests; 13 JavaScript tests; mocked-provider AI mapping browser checks; 86 synthetic final-submission checks; popup approval/history checks; profile editing/recovery checks.
- The real unpacked extension also loaded in a fresh, isolated Chrome for Testing profile with no popup errors, automatic network requests or optional host grants. This checks installation, not real-employer compatibility or an authenticated model connection.
- Existing live/static workspace, maps/gestures/3D, overlays, responsive/theme/evidence, notification and logs regressions passed against an isolated temporary database/API.
- Correspond: 49 Python tests and isolated desktop/mobile refinement/review/export/suppression checks. Synthetic contacts only.
- No live model calls, email sends, job submissions, external contact imports or model credential copying during testing.

## Next required decisions/actions

1. Configure the existing Gemini key privately in the actual app/service environment, select an available model and approve an API budget. Do not paste keys into chat or Git. Only then run a tiny, separately approved live smoke test.
2. Reload the unpacked extension and refresh the employer tab. Reimport the private profile if the browser session copy was cleared. Validate one real application under direct supervision before trusting further sites.
3. Review Correspond's protected-block layout and supply one or two professional writing samples before adding freer style rewriting.
4. Implement Gmail OAuth plus an exact-revision send approval/outbox/deduplication/reconciliation design as a separate increment. A connected Codex Gmail tool is not an app OAuth grant. No unattended sends or application submissions are authorised by this checkpoint.

There is no installed overnight coding automation or guaranteed resumption after session/rate limits. The pre-existing local discovery scheduler is separate from the coding session and remains discovery-only.
