# Correspond — private recruitment outreach studio

A **standalone product on the `cold-mailing-bot` branch**, separate from the job-search dashboard. Prepare factual, individual recruitment introductions, review each draft, approve its exact revision, and download an `.eml` draft for manual use.

**No email is sent.** Your sender identity belongs in the ignored private profile; the backend is **not connected** to Gmail. A Codex Gmail connector is not a reusable backend OAuth credential. There are no SMTP, background-send, bulk-mail, contact-harvesting, or automatic follow-up features.

The first optional drafting increment adds **grounded organisation, not freeform humanization**:
Gemini can order unchanged fact blocks, or a labelled non-AI local pass can space them for review.
Proposals and transition history persist locally. Applying a proposal creates an unapproved revision;
approval still only permits a manual `.eml` download, never submission or delivery.
Cloud is **disabled by default**. See `docs/outreach.md` for explicit process-environment activation,
fact-sharing consent and daily request caps. `.env` and inherited model settings are not loaded;
no model is preselected, no credential connection is claimed, and no live Gemini call has been tested.

## Launch the standalone product

From this checkout, using the existing dependency runtime without modifying it:

```sh
/Users/nithishkumarreddy/Documents/Codex/2026-11-17/bu/work/job-applying-agent/.venv/bin/python -m cold_mailer.main --port 8021
```

Open **http://127.0.0.1:8021**. The launcher only accepts loopback hosts.

**Do not run the inherited root `main.py` or `api/server.py`.** Those are legacy job-application code, not entrypoints for this product. Existing job-site workflows and hosting configuration do not deploy Correspond.

The inherited GitHub Pages job is guarded to run only for `main` or `master`, including manual dispatches. It cannot deploy the legacy site from `cold-mailing-bot`. No public publishing of Correspond is configured or authorized.

For a fresh environment, the standalone product only needs `fastapi`, `uvicorn`, `pydantic>=2`, and `pyyaml`; tests also need `httpx`. No browser, LLM key, Gmail password, or Google permissions are needed.

## Workflow

1. Add a supplied or published recruiting/team contact with its source URL.
2. Personal addresses additionally require an explicit career-enquiry consent note and permission-evidence URL. A public email address alone is not permission.
3. Create a role-specific introduction from your reviewed professional profile.
4. Preview and edit the exact message, then explicitly approve that revision.
5. Download its `.eml` draft. Export is not delivery. Opening an `.eml` does not guarantee every mail client treats it as an editable draft.
6. Add unsubscribe/do-not-contact requests to the suppression registry. Suppression blocks future drafts, approval, and downloads for that address.

No contacts are seeded, generated, scraped or guessed. Provenance and permission are supplied attestations, not automatically verified; review the source yourself before approval.

The contact library includes three separate **official recruiting-source references**, not imported contacts. Each has an explicit career-email invitation, source link and profile-fit warnings. **Review & add** still requires your confirmation; no email goes out.

## Configuration and private data

- Public sample: `cold_mailer/config/profile.example.yaml` uses **Candidate Name / candidate@example.com**. Its example professional facts must be reviewed for your own situation; it contains no real sender identity.
- Private override: `cold_mailer/config/profile.yaml`, or `COLD_MAILER_PROFILE=/absolute/path/profile.yaml`. This checkout already has the real sender and supplied professional facts in the ignored local override.
- SQLite: `cold_mailer/data/outreach.db`, ignored by Git. No data is uploaded by default; explicitly enabled Gemini requests share only confirmed middle fact blocks after per-request consent.
- Optional `COLD_MAILER_BASE_DIR` and `OUTREACH_DB_PATH` isolate local/test storage.
- Exported `.eml` files and private profile overrides are ignored by Git. Back up private data intentionally; do not publish it with a static site.

On a fresh checkout, create the private override before launch, then edit its sender and professional facts locally:

```sh
cp -n cold_mailer/config/profile.example.yaml cold_mailer/config/profile.yaml
chmod 600 cold_mailer/config/profile.yaml
```

Do not overwrite an existing private profile, commit it, or put real sender details back into the sample or source-code defaults. The existing local override takes precedence automatically; the public sample is only a fallback for an unconfigured checkout.

Six months of full-time experience is always separate from internship experience. Missing qualifications, achievements, institutions, company claims, and salary figures are omitted rather than invented.

## Validation

```sh
/Users/nithishkumarreddy/Documents/Codex/2026-11-17/bu/work/job-applying-agent/.venv/bin/python -m unittest discover -s tests -v
node --check cold_mailer/web/app.js
```

Optional isolated desktop/mobile browser regression (requires Playwright plus a Chromium runtime):

```sh
/Users/nithishkumarreddy/Documents/Codex/2026-11-17/bu/work/job-applying-agent/.venv/bin/python -m cold_mailer.check_ui
```

If the matching browser runtime is not installed, set `CORRESPOND_BROWSER_EXECUTABLE` to an existing Chromium executable instead of modifying the shared virtual environment. The browser test uses a temporary database and synthetic contacts; it never changes your product data. Its screenshots are written under ignored `cold_mailer/data/checks/`.

See `docs/outreach.md` for the API contract, approval rules, security boundaries, and limitations.
