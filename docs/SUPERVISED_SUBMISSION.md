# Explicit-approval submission gate

This is supervised final submission, **not unattended auto apply**. The isolated
`extension/submission.js` runtime never fills answers, checks attestations, uploads
attachments, navigates, or clicks during preview. Employers may autosave answers
and attachments before submission; cancelling this gate cannot undo that.

## Parent integration contract

The popup now integrates this gate under **Final submission — separate approval**. Choose **Preview final submission**, inspect the displayed employer URL and target plus all fields on the actual employer page, check the final approval box, then choose **Submit this reviewed application once** within 60 seconds. Filling approval never carries over. Cancel or refresh to discard approval. The popup reports the attempted click as unconfirmed; it does not add a submitted application record. Unsupported forms must be submitted manually. This workflow is independent of Gemini configuration and never calls a model.

The parent popup must explicitly inject this file using `chrome.scripting` and
`activeTab`, in the extension's isolated world, into the active **trusted HTTPS
top-level tab only**. Do not inject into all frames or the main world, install a
background auto-submit loop, or expose the API to employer scripts. Keep the same
isolated world as `WranglerApply` so its synchronous `status().busy` is visible.
The runtime independently refuses non-HTTPS/credential-bearing URLs and applies
`ApplyRules.supported` when present; HTTPS alone is not proof of employer trust.
The parent owns trust checks and must verify the active tab ID/URL before each
call. This module does not add permissions or change the popup/backend.

Global API: `RoleAtlasSubmission.api_version === 3`. Re-injection cancels an older runtime's outstanding approval. Final button labels accept case and whitespace variations of “Submit application”, “Submit my application” and “Send application”; ambiguous “Submit”, “Apply”, “Next” and “Continue” remain manual-only. The displayed original label and all existing form/target/approval checks remain intact.

Final approval also binds each native attachment to its exact in-memory File identity. A silent replacement invalidates approval even if filename, size, MIME type and modification time are identical. File bytes are not read or sent for this check; an unchanged attachment remains eligible. Replaced files require a fresh preview and approval.

- `preview()` returns `{status:'preview', token, expires_at,
  expires_in_seconds:60, button_label, form_action, control_count, message}` or
  `{status:'handoff', message}`. `expires_at` is epoch milliseconds;
  `control_count` includes all `form.elements` (including buttons/fieldsets).
  `form_action` is the resolved effective action (including a button override);
  display it with the button label. No field values or attachment metadata are returned. Display the full warning:
  the candidate must inspect **every field, attachment and consent** themselves.
- After that inspection and a separate explicit user approval action, call
  `submit({token, approved:true})`. Only literal boolean `true` is accepted.
  Every call consumes the pending token, including invalid/missing approval.
  Do not cache approval, reuse a filling approval, or automatically approve a new
  preview. Repeated preview calls replace the token. No click occurs on failure.
- `cancel()` returns `{status:'cancelled'}` and invalidates the token. Call it on
  popup cancellation/tab changes; the token also expires after 60 seconds.
- A click attempt returns `status:'submission_attempted_unconfirmed'`, never
  "submitted". Its message explicitly says no confirmation is inferred. The
  candidate checks the employer site themselves. Never automatically retry,
  detect success, update a submitted record, or infer success from this result.

Before clicking, the gate performs fresh eligibility/HTML validity checks and
compares the URL, selected button/form identities, DOM identities/markup,
action/method and overrides, control values, selected options, file metadata,
checked/disabled states and ancestor attributes against its private snapshot.
Input/change events and any observed page DOM mutation invalidate approval,
even if subsequently reverted. Property-only changes are compared at submit.
The token is invalidated **before** the one native button `.click()` invocation,
including reentrant/double calls. No retry, alternate/proxy click, `form.submit()`
or `requestSubmit()` bypass is used. Native submit events are intentionally not
blocked by this gate; unlike filling, an approved click may really submit.

Snapshots exist only in the injected closure until cancellation/expiry/submit.
There is no storage, logging, external transmission or backend integration.
The employer's own click/submit handlers can still transmit data after approval.

## Conservative site support

Only an actual native HTML form with exactly one eligible visible enabled native
submit button is supported. Its label must match `Submit application`,
`Submit my application`, or `Send application` after case and whitespace normalisation.
Generic `Apply`, `Next`, `Continue`, `Submit`, role buttons, buttons outside forms,
ambiguous matches, validation overrides and insecure or cross-origin actions require manual
submission. Hidden, disabled, inert and aria-disabled ancestors are respected.
Both the form action and any button `formaction` must be same-origin with the
current page. Cross-site final targets require manual submission even over HTTPS.

HTML constraints must already be valid; invalid required attestations remain
unchecked and must be handled by the candidate. The gate refuses detected custom
widgets, frames and open shadow DOM; it never traverses frames or shadow roots.
Closed shadow roots, arbitrary JavaScript validation, server rules, handler state
and same-metadata file content changes cannot be reliably inspected. Standard
HTML validity is **not** proof of application completeness or truthful answers.
The candidate must manually review anything not represented by native controls.
Dynamic sites may invalidate previews frequently; use manual submission instead
of weakening the gate. Visible login prompts/passwords, CAPTCHA markers (even
filled challenge tokens), challenge/rate-limit text and a busy/unreadable fill
runtime cause handoff. Detection is conservative, not a universal site verifier.

## Offline synthetic regression

Run from the repository root:

```sh
.venv/bin/python tests/check_submission_browser.py
```

The default executable is the existing Chrome for Testing under
`~/Library/Caches/ms-playwright/chromium-1223/chrome-mac-arm64/`; override with
`--executable /absolute/path/to/chrome` if needed. Playwright intercepts every
request, serves only `https://fixture.example.invalid/application`, and aborts
unexpected requests. Synthetic capture submit handlers prevent network submission
while verifying that one approved click permits a native submit event. No live
employer form, backend/runtime data, commit or push is involved.
