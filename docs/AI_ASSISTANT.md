# Supervised AI assistant

This increment adds optional Gemini reasoning for unresolved field-to-profile-key mappings. It is not unattended auto-apply. Deterministic matching, profile import and manual mapping still work when AI is disabled or unavailable. No live provider calls or employer submissions are part of the fixture tests.

## Data boundary

After an explicit request, the extension sends only selected unresolved field labels, field names, autocomplete hints, placeholders, control types and limited section context, plus the names of available profile keys. It does not send candidate values, filled controls, page URLs, cookies, resumes, complete page bodies or the private profile to the provider. Labels/context are still employer-page content and can themselves contain personal information; review them before consenting. Obvious email, URL and phone-like substrings are additionally redacted server-side, not guaranteed anonymised.

The model returns IDs and allowed key names only. Server validation discards unknown keys, nonexistent IDs, duplicate/conflicting IDs, extra answer values, sensitive contexts and incompatible experience/notice units. The model's explanation is not trusted or displayed. A fixed explanation accompanies accepted suggestions. They are proposals, not calibrated confidence or a guarantee of correctness. Browser-side guards and the user's preview approval remain the execution boundary. The model cannot call browser or mail tools.

## Configuration

AI defaults off. The application reads process environment variables; it does not automatically load `.env` files. Do not put secrets in command arguments, tracked files, screenshots or this chat. Set credentials through a private environment or local secret manager and launch the server in that environment. An installed LaunchAgent does not inherit a terminal's later `export` commands. Stop the installed service before running a foreground server on its port; restore it afterward if desired. Do not expose the local API publicly.

Required for Gemini:

- `ROLEATLAS_AGENT_ENABLED=1`: opt in to provider requests.
- `GEMINI_API_KEY`: server-side credential (or the key environment variable named by `ai.gemini.api_key_env` in settings).
- `ROLEATLAS_AGENT_MODEL`: explicitly choose an available model in your project. `gemini-2.5-flash-lite` is one documented option as of this review, not an automatically selected upgrade or a promise of free access. The inherited `gemini-2.0-flash` setting is retired and rejected for this assistant.
- `ROLEATLAS_AGENT_EXTENSION_ID`: the exact installed Chrome/Edge extension ID shown in the popup/extensions page. Only this extension's origin can POST to the AI mapping route. Its origin gets no access to other private API routes through this exception.

Optional limits:

- `ROLEATLAS_AGENT_DAILY_CALLS`: 1–100, default 10. Counts attempted provider requests, including failed/interrupted attempts, across restarts and providers. Resets at midnight Asia/Kolkata. Reservations are atomic in the local discovery database.
- `ROLEATLAS_AGENT_OUTPUT_TOKENS`: 1–2048, default 1024.
- Up to 30 fields and 12 KB sanitised model-input data per request. HTTP provider timeout is 25 seconds, connection timeout 5 seconds. No retries, redirected credential requests, implicit proxy inheritance, automatic failover or model upgrades.

These are request/output limits, **not a guaranteed monetary spending cap**. Model pricing, reasoning tokens and account billing remain provider-specific. No unattended requests run. Until you approve account/budget configuration, keep AI disabled and use local matching.

For a future-compatible/local model, set `ROLEATLAS_AGENT_PROVIDER=compatible`, explicitly set `ROLEATLAS_AGENT_MODEL` and `ROLEATLAS_AGENT_BASE_URL` (the API base ending in `/v1`), and use `ROLEATLAS_AGENT_API_KEY` for a non-loopback HTTPS service. Loopback HTTP, e.g. `http://127.0.0.1:11434/v1`, is allowed for a local server; remote HTTP and URLs with credentials, queries or fragments are rejected. Compatible providers must support Chat Completions and JSON object output; schema compatibility is validated in fixtures, not certified for every provider. There is no automatic cross-provider fallback.

## Interfaces and review

`GET /api/agent/status` reports enabled/configured state, model/provider, limits and disabled submission state. It never returns a credential. “Configured” means locally complete settings, not a live credential/model check.

`POST /api/agent/field-matches` accepts `{approved:true, fields:[{id,label,context,name,autocomplete,type,placeholder}], available_keys:[...]}`. Extra data is rejected without echoing it in errors. Responses are `suggestions`, `disabled` or `unavailable`; none fills a form. A blocked or failed provider call remains charged against the attempt cap to prevent retry loops. The event log stores outcome/count only, never model prompts, candidate values, raw provider error bodies or credentials.

Select suggested mappings, update the preview, and give a fresh approval before filling. Review employer widgets and all remaining fields yourself. The separate supervised final-submission gate, when offered, requires its own short-lived approval; AI never authorises submission.

Tests: `python -m unittest discover -s tests -p test_agent_assistant.py`, existing JavaScript tests and synthetic extension browser fixtures. Provider transport is mocked; a real paid call must be a separately approved smoke test after configuration.

References: [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output), [GenerateContent REST API](https://ai.google.dev/api/generate-content), [model lifecycle](https://ai.google.dev/gemini-api/docs/deprecations), [Ollama compatible API](https://docs.ollama.com/api/openai-compatibility).
