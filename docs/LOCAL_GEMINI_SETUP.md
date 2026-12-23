# One-time private Gemini setup

GitHub repository secrets are for Actions workflows. They do not configure the
laptop backend, browser extension or GitHub Pages frontend. Keep any Actions
secret there; configure a separate local copy for local execution.

## Configure

From the repository directory, in your own interactive Terminal:

```sh
.venv/bin/python main.py credentials setup
.venv/bin/python main.py service restart
```

Choose the exact Gemini model you want, then paste the key twice into the hidden
prompts. Keys are not echoed, printed, accepted as command-line arguments or
stored in shell history by this setup. If input cannot be hidden, setup refuses
to fall back to visible input. Do not paste a key in chat.

The old saved `gemini-2.0-flash` is retired; setup requires an explicit new model
selection instead of silently upgrading it. Google currently lists
`gemini-3.5-flash-lite` with a free text input/output tier, but project eligibility,
quotas and billing settings still need your confirmation. Search grounding is
separate and is not enabled by configuring a model/key. Sources checked
2026-12-04: [Google model lifecycle](https://ai.google.dev/gemini-api/docs/deprecations),
[Google pricing](https://ai.google.dev/gemini-api/docs/pricing).

If the backend is actively processing a discovery/application task, wait for it
to finish before restarting. Restart is needed once for an already-running
process; future starts automatically load the saved local configuration.

## Storage and precedence

The key/model are saved to `data/private-credentials/gemini.json`, protected by
owner-only file permissions (600) inside a private directory (700), with atomic
replacement. This is a private local file, **not encrypted storage or a system
Keychain**. Keep device and backup access secure. Git ignores the entire folder;
it is not part of website assets or extension packages.

The main CLI, direct API startup and dedicated Playwright runner load it
automatically. Explicit environment variables take precedence, including an
explicitly blank key. The configured custom Gemini key variable still takes
precedence over the standard `GEMINI_API_KEY`. Saved `GEMINI_MODEL` is used for
Gemini configuration unless a more specific model override is set.

An unsafe/symlinked, publicly readable, hard-linked or malformed credential file
is refused. Public status/log output never returns the key. Saving credentials
does **not** enable AI, search grounding, billing, unattended filling or final
submission. Existing consent, budget and per-application approval gates remain.

## Inspect, change or remove

```sh
.venv/bin/python main.py credentials status
.venv/bin/python main.py credentials setup
.venv/bin/python main.py credentials clear
```

Status reports only presence/model, never the key. Setup replaces the stored
value privately. Clear removes the local file; restart running processes to
clear values already loaded in memory. Explicit environment variables and GitHub
secrets are unaffected. Setup itself makes no provider requests, so saving is
not proof the key/model works; live validation is separate.
