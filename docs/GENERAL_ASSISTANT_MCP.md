# General personal assistant and opt-in tools

## Objective

Build a conversational personal assistant, available inside RoleAtlas, that can
carry out tasks using the capabilities granted to it. It is not limited to job
preferences. MCP is an extension point for additional tools. External accounts,
files and device access are opt-in, not inherited from this Codex session.

A Gemini-backed conversational planning layer now exists; see
`ASSISTANT_CONVERSATIONS.md`. Bounded multi-round local reading/reasoning, visible
background progress and Stop are also implemented; see `ASSISTANT_REASONING.md`.
Explicitly selected text/Markdown context is supported with separate sharing
approval; see `ASSISTANT_DOCUMENT_CONTEXT.md`. It does not grant filesystem access.
Approved current search/saved-list context is also available, including separate
applied/pending filters and real listing references; see `ASSISTANT_SEARCH_VIEW.md`.
Live-model validation and broader task coverage remain unfinished. This is not a
claim of Dot-equivalent capability or unlimited computer access.

## Website control tools

`show controls` displays current buttons, links and editable inputs, their references,
available dropdown choices, numeric limits and prerequisites. Examples:

- `set experience filter to 0.5`
- `click apply filters`
- `set "states:Delhi" to false`
- `set minimum salary to 500000`
- `click save profile`

Each edit/click requires its own preview. Exact dropdown choices, explicit checkbox
values, dates, numeric range/step and unchanged preview state are enforced. No
rounding or inferred unit conversion is performed. File/secret/consent, personal
attestations and final approval controls stay direct-user decisions; the assistant
can identify and reveal them rather than make the decision on the user's behalf.
Dynamic controls are re-identified from the current page; stale references fail
instead of clicking a different element.

Receipts distinguish `awaiting_client`, `ui_applied`, `dispatched`,
`manual_required` and `failed`. A browser receipt is an observation, not proof of a
downstream search completion, profile save, submitted application or sent email.

## Official listing investigation

Select a listing and ask `verify this listing` / `investigate this job` / `recheck
this job`. Review the official URL and approve the check. The existing verifier
requires unique catalogue employer identity and approved employer/ATS ownership,
uses its access/robots restrictions, and does not bypass login or blockers.

This is a bounded background task with a pollable action ID. Discovery/research
lease contention defers rather than starting another worker. Blocked or unresolved
pages do not become “verified” or “closed”; existing records remain intact.
Worker restart produces an interrupted status, not an automatic repeated request.
Current live-employer behaviour is not proven by the synthetic UI fixture.

## MCP first adapter

The adapter uses the [official Python SDK](https://py.sdk.modelcontextprotocol.io/client/)
and its Streamable HTTP transport, with MCP 2.3.0 pinned in `requirements-mcp.txt`.
The SDK is optional and is **not automatically installed into the application's
existing runtime**. Install it in a separately managed compatible environment, or
review dependency changes before adding it to the main backend environment.

On the tested local laptop, MCP 2.3.0 and its optional dependencies were explicitly
installed after a resolver dry run showed no existing-package upgrades. The real
local runtime then passed the arithmetic-only protocol fixture. Installation did
not register a server, inherit an account or authorise a tool; connection/tool
permissions still start empty. Other checkouts/deployments opt in through
`requirements-mcp.txt` rather than an automatic startup install.

Open **Ask RoleAtlas → Tools & connections**. Supply the endpoint of an already
running MCP server, check the trust/inspection opt-in, add the connection, inspect
its tools, review their definitions and allow only the selected tools. No tool is
authorised merely because a server advertises it. Preview a call using explicit
JSON arguments; each call still requires approval.

Current transport scope is **numeric loopback HTTP only**, e.g.
`http://127.0.0.1:8765/mcp`. It is suitable for a trusted, user-operated local bridge.
RoleAtlas does not start arbitrary stdio processes. Direct remote MCP/OAuth,
automatic installation of servers, and inherited Gmail/Codex/account credentials
are not implemented. These remain future expansion work, not silently granted
permissions. No real third-party account is connected by the tests.

Tool input schemas and definitions are bound to approval by hash. A changed
definition, revoked permission, disabled connection or stale preview blocks a
call. Arguments are validated against the approved JSON schema; external schema
references are not fetched. Server tool hints/descriptions are untrusted data,
not authoritative read-only guarantees. Tool results are displayed as untrusted
connector output and are not automatically executed as commands.

The transport uses no environment proxy or inherited authentication, permits only
the approved origin and endpoint path, rejects compressed responses, bounds each
response to 256 KB and the overall operation to 12 seconds, and performs no
application-level retry. An interrupted call may have caused a remote side effect:
inspect the service before explicitly retrying. These controls follow the MCP
[security guidance](https://modelcontextprotocol.io/docs/2025-11-25/tutorials/security/security_best_practices)
on scoped consent, credential isolation and untrusted-server risks.

## Verified versus unfinished

Verified: synthetic website control edits/clicks, no implicit filter application,
stale-preview rejection, numeric/choice protection, explicit manual confirmations,
job investigation lifecycle/access-failure fixture, tool opt-in/schema/revocation
checks and a real SDK protocol journey against a local arithmetic-only MCP server.
The optional SDK tests run isolated from the application's installed dependencies.

Still unfinished: live-model validation and broader tool-reasoning coverage,
broader conversational memory, richer documents/artifacts beyond the explicitly
selected UTF-8 text/Markdown workflow in `ASSISTANT_DOCUMENT_CONTEXT.md`,
remote/OAuth MCP connections, real-account consent flows and broad end-to-end task
coverage. Zero-paid-usage gates and the user's explicit submission/email approval
requirements remain in force. The active goal is not complete.
