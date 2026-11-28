# Activity logs and extension updates

## See what is happening

Open the local dashboard → Source activity → **Activity & errors**. Events persist in the private discovery SQLite database even when the page is closed and survive a service restart. They are not part of public job snapshots. The API retains at most fourteen days or 20,000 events, whichever is smaller. The page displays up to 1,000 at once; **Download logs** exports matching retained events as NDJSON.

Filter by severity, category, employer/source and message text, then select **Apply filters**. Use **Older events** for history; it pauses live following so older entries remain readable. **Follow live** returns to the newest entries. Refresh fetches missed events after reconnecting without duplicating rows. A stale/offline warning means the page cannot establish current engine health, not that the engine necessarily stopped.

Events include source start/end, elapsed time, partial/deferred detail counts, fetch failures and retained-cache decisions, source cooldowns, research results, scheduler state changes, ten-minute health heartbeats, service starts/stops, interrupted workers, API failures and alert/digest notification requests. Engine status also identifies the current source and when it started. A successful fetch is not an eligibility guarantee; a browser notification request is not proof it was seen.

Logging starts with this release. Earlier transient WebSocket/session history cannot be recovered. On first activation, existing error/partial source checks are imported as explicitly labelled **prior source-health snapshots**, with their original last-check dates; they are not reported as fresh requests.

Only diagnostic metadata is retained; profile bodies, resumes, candidate form values and alert claim tokens are not accepted as structured log details. Messages strip email addresses, common credential/key forms and URL credentials/query strings; private YAML parsing details are suppressed. Exported diagnostics still describe your personal search activity, so review them before sharing. Normal terminal/service traceback files are a separate local diagnostic surface and may contain paths: do not publish them blindly.

If the API itself cannot start, the browser cannot retrieve its logs. Inspect the local ignored file `data/service-logs/stderr.log` and run `.venv/bin/python main.py service status`. The service has not been moved to public hosting or given public authentication.

## Stop repeatedly downloading extension ZIPs

For this personal development installation:

1. Open `chrome://extensions` or `edge://extensions`, enable Developer mode and choose **Load unpacked**.
2. Select this checkout's `extension` directory, not an older extracted ZIP directory. The Apply assistant displays the exact local path and available manifest version.
3. When trusted changes are made to that directory, use **Reload** on the browser's extension page. Refresh the employer page and make a new preview/approval before filling.
4. A GitHub push alone does not update files on a different computer or an older ZIP copy. Review/pull changes into the installed checkout first, then reload. The tool does not automatically pull or execute remote code.

Chrome documents [loading unpacked and reloading changed files](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world). This removes repeated ZIP downloads but is **not silent automatic updating**. The extension popup now displays its installed version (0.1.1 for these help changes), which is distinct from the dashboard's available version.

For ordinary hands-off updates on a personal Mac, publishing a signed extension through the browser's supported store is the usual route. Publishing is not the only conceivable mechanism: managed organisations can use enterprise distribution/update policies. Those policies are not an appropriate shortcut for this personal developer installation. See [Chrome distribution rules](https://developer.chrome.com/docs/extensions/how-to/distribute) and [Edge hosting options](https://learn.microsoft.com/en-us/microsoft-edge/extensions/publish/hosting-and-updating).

No marketplace submission, enterprise policy change, automatic reload during filling, remote JavaScript loader or additional extension permission is introduced. Existing per-application preview, explicit approval, Stop and no-auto-submit boundaries remain unchanged.

Validation: 110 Python tests, nine JavaScript tests and isolated log/live-static/theme/map/autofill browser regressions pass. Log fixtures cover persistence, severity/source/text filtering, pagination, retention bounds, redaction, downloads, offline/reconnect, live-follow control, escaped rendering and both themes at desktop/tablet/mobile widths. Profile-export API tests now use temporary discovery stores so their lifecycle events cannot contaminate personal logs. The running local service was restarted with the logging build; main and remote branches were not changed by this release.
