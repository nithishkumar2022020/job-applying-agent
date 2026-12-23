# Bounded local reasoning and background requests

## Behaviour

Conversation mode now supports a read/reason cycle rather than only emitting a
single command plan. **Allow bounded automatic local reads** is a separate opt-in
under Conversation model & privacy, off by default. The existing billing and
data-sharing gates still apply. Quick command mode does not make model requests.

When opted in, the model can read cached listings, inspect known listing facts,
read learned relevance rules, inspect action outcomes and read selected saved
career facts. Actual results go back to the planner as untrusted observations.
The planner can then answer, ask a clarification or propose a separately reviewed
change. Saved contact details, document files and arbitrary device data are not
part of those automatic tools.

The automatic allowlist is explicit. Website clicks/edits, profile changes,
bookmark changes, rule changes, new official-site checks, document/application
workflows and **all MCP calls** stop for review. A connector's `readOnlyHint` or
description cannot grant automatic execution. Source text cannot expand tool
permissions.

## Bounds and accounting

- At most three model rounds and five distinct local reads per user request.
- Identical reads are reused, not reissued in a loop. Each model attempt reserves
  one of the existing twenty daily requests, including follow-up reasoning rounds.
- The fifty-second work budget is checked between operations; it does not forcibly
  terminate an in-flight local database operation. Provider requests retain their
  existing transport timeout. Exhaustion preserves the trace, not a fabricated
  success answer or a paid/model fallback.
- Settings/consent are rechecked before further rounds and operations. Revocation
  stops further work. A completed local read is not retroactively erased or
  described as never having happened.
- Observations are bounded and may be excerpts; cached facts are not described as
  fresh live-web research. Archived/excluded lookup uses an explicit search scope
  and retains the original active/status/closure markers. It does not turn those
  records into current eligible recommendations or change normal search defaults.

## Progress, Stop and recovery

The browser starts a durable background request and polls that exact request ID.
Long reasoning does not depend on keeping one twenty-second browser request open.
The panel shows thinking/reading phase, model-round count and local-read count.
Duplicate starts for the same content resolve to the same request; an ID reused
for different content is rejected. Reload observes an existing request and never
starts a second model run.

**Stop reasoning** cancels queued work before it uses a model request. During a
bounded in-flight operation, it prevents the next round/read; the current operation
may finish. Completed reads are retained. A prepared but unclaimed action is
revoked when its originating request is stopped. An already claimed operation
may finish; the assistant does not promise to undo a completed change.

Worker restart marks unfinished work interrupted rather than replaying model
calls. Queued work older than two minutes expires instead of bursting after a
long sleep/offline interval. Deleting a chat is blocked until its active request
has stopped. Separate action history and quotas are retained.

## First-class job actions

The model has typed tools for saving/unsaving a known listing, opening the selected
role's document/application workflow, revealing its stored listing URL and
disabling a learned relevance rule. These are reviewed actions, not automatic
reads. Individual hides and hard eligibility filters are not undone by disabling
a rule. A workflow handoff is not proof of completed PDFs, page access or final
application submission. Opening an external listing may require a direct link
click because of browser popup restrictions.

## Evidence and remaining work

### Request-ranked website perception

The conversation sees up to 160 request-ranked control descriptions within a
24 KB UTF-8 budget, rather than the first 100 named controls. Matching controls
on another tab and dynamically generated controls can be included. Equal matches
prefer the active tab. Current field values, passwords and uploaded documents
are not copied into this snapshot. Assistant configuration controls are excluded.
Dropdown options retain their exact values, with request-matching choices ranked
first, at most 100 choices and explicit total/truncation metadata. Omitted choices
are unknown, not proof they are unavailable. This is bounded metadata perception,
not unrestricted DOM reading or proof that every website task is supported.

The browser fixture tests a later generated control, an option beyond the former
20-choice cutoff and a generated final-submission button that remains manual.
Fresh control identity/value/choice validation still occurs before execution.

`tests/test_assistant_reasoning.py` covers actual cached-search → inspect → answer
observations, request accounting, repeated-read and loop limits, partial outcomes,
consent revocation, queued/in-flight Stop, stale-worker interruption, queue expiry,
concurrent duplicate starts, prepared-action revocation and archived-record labels.
The synthetic browser journey covers visible progress, Stop, automatic career-fact
reads, reviewed bookmark/rule changes and reload without reissuing model calls.

Those use a fake model and synthetic local data. They do not prove live Gemini
quality, billing state, live employer availability or external-account behaviour.
The general assistant goal remains active: owner-approved live validation,
real MCP endpoint/account integration and fuller task coverage remain. The optional
MCP client is now installed and protocol-tested in the local runtime; that alone
does not connect or authorise any external account/tool.
