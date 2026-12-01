# Automatic website profile sync — extension 0.6.0

After one secure connection, save the Profile tab on the local website. No JSON export/import or manual extension ID configuration is needed. The extension fetches the current allowlisted autofill profile when opened, every ten seconds while idle/open, and before each scan/fill/final submission action. Closed popups do not run a background task; the next use refreshes automatically.

## One-time connection

1. Reload the reviewed unpacked extension and refresh employer tabs; check version **0.6.1** or later. ZIP installations need the new downloaded archive once.
2. Open `http://127.0.0.1:8011/#assistant`, click **Connect extension — get one-time code**, and copy the code.
3. Paste it into the extension's **Automatic website profile sync** section and click **Connect once**. Approve the optional localhost connection permission if prompted.
4. Thereafter, change details on the website and **Save profile**. The extension loads changes automatically. Its mapping corrections remain application-local, never silently written back to the website.

Existing employer values are not overwritten. If the saved profile changes after preview, previous fill, attachment and final approvals are invalidated: scan/review again. Saving the website does not start filling or submit an application. If the backend is offline or access is revoked, synced values are cleared from the popup and stale filling is blocked. Restoring the local service reloads the current profile. Explicit offline JSON import is an optional fallback and disconnects automatic sync to avoid competing data sources.

## Privacy and pairing

- Management is local-dashboard-only. One-time codes are random, expire after five minutes, stop after ten incorrect attempts, and are consumed atomically. Generating a new code replaces the previous one.
- The database stores only hashes of codes and long-lived connection credentials. Credentials are bound to an extension ID. Browser Origin is checked when present; an explicit extension header supports privileged extension requests which omit Origin. A website Origin cannot impersonate an extension through that header.
- Only the connection credential is persisted in trusted extension local storage; synced profile values remain in popup memory. No cookies, model keys, PDF bytes or candidate values are included in pairing requests, logs, public snapshots or the extension archive.
- The credential grants only the allowlisted sync-profile, AI-mapping/status, PDF-approval-check and unconfirmed-activity routes, not website profile editing, document inventory access or connection administration. AI remains separately disabled/configured and explicitly approved as before. This is not authentication for the entire existing local API; do not expose it publicly.
- **Disconnect** or **Forget profile** removes the local connection. The website's **Revoke extension connections** invalidates all paired credentials server-side, including lost installations. The website profile remains unchanged.
- No new browser permissions, content scripts or background worker were added. Full-time months still take precedence over internship-inflated experience; sensitive screening answers are not added to the exported/synced allowlist.

The existing profile Save uses an atomic private file replacement so sync reads cannot see a half-written YAML file. Profile revisions hash only the allowlisted autofill data; unrelated skills/preferences that are not autofill values do not manufacture field changes.

## API and validation

Local management: `POST /api/extension-sync/connection-code`, `GET /api/extension-sync/connections`, `POST /api/extension-sync/revoke`. Extension: `POST /api/extension-sync/pair` with `{code}`, and authenticated `GET /api/extension-sync/profile`, returning `{profile, revision}`. Responses are private/no-store. Credentials stay in headers, never URLs.

Tests cover one-time/expired/exhausted codes, credential hashing, origin/ID binding, restart persistence, revocation, CORS, route scope, live profile revisions and fractional experience. A synthetic popup test verifies connect once, automatic updates, reopen without reimport, stale-fill rejection, offline recovery and no persisted profile copies. It does not claim a real employer accepted an application.

Validation: 308 Python tests, 19 JavaScript tests, automatic-sync popup, existing mapping/AI-fallback popup, final approval popup, combined application journey and wired application/document workspace regressions passed. The local API was restarted with extension 0.6.0. No real extension credential or application was created during testing; the user performs the one-time pairing.
