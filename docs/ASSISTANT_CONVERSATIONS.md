# General assistant conversations

## What is implemented

The dashboard now has **Quick command tools** and **General assistant · Gemini
conversation** modes. Conversation mode can answer general writing/explanation
requests, ask follow-up questions, retain private chats across reloads and propose
typed website/MCP tool steps. It is not limited to preference editing.

The model never executes code or tools directly. Its output is validated against
the supplied tool schemas and actual selected/retrieved listing IDs, observed
website controls and current MCP permissions. Unknown tools/IDs, invalid JSON,
extra arguments and ambiguous model outputs fail closed. A model statement is
not proof an action happened; the UI labels answers as unverified and plans as
not executed until the existing action workflow records an outcome.

Choose **Review step**, inspect the exact existing preview, and separately apply
mutations. Each step is prepared against current state, not a stale copy of a
profile from the start of a multi-step plan. Subsequent dependent steps are blocked
until prior outcomes are recorded as complete; a dispatched/unknown operation is
not assumed to have succeeded. Repeated preparation of the same step resolves to
one action ID. Bounded automatic local reads and follow-up reasoning are now
implemented behind an additional opt-in; see `ASSISTANT_REASONING.md`. Changes,
external reads and MCP calls remain reviewed execution boundaries.

## Zero-paid-usage and privacy setup

Open **Ask RoleAtlas → Conversation model & privacy**. The model/key remain
server-side; configure credentials using the existing private local setup, never
chat text. No credentials are returned by the conversation API.

Model access starts off. The owner must explicitly confirm both that the provider
project cannot incur paid usage and that sharing the stated messages/history/
reviewed tool results and metadata is approved. The app cannot independently
verify Google billing status. A request counter is not a billing guarantee.

The exact model must have a current reviewed free **text** tier. The initial
review, checked 2026-12-04, permits `gemini-3.5-flash-lite` until 2026-12-11 UTC;
this is a short-lived local eligibility review, not a promise of permanent free
access or proof the particular project qualifies. Google's
[pricing page](https://ai.google.dev/gemini-api/docs/pricing) lists a free text
input/output tier separately from search grounding and states that free-tier
content can be used to improve products. Search grounding, caching, paid fallbacks,
model upgrades and provider/model changes are not silently enabled.

Changing the model disables AI and resets the owner confirmations. Only the Gemini
adapter is currently implemented behind a provider-neutral interface. Other
providers need an adapter and their own reviewed usage/consent gate.

## Context and persistence

- Chat messages, bounded recent chat, selected public listing metadata, observed
  control metadata and excerpts from reviewed tool results may be shared after
  opt-in. Current input values, full contact profiles and documents are not
  automatically uploaded. Do not include secrets or authorise sensitive tool
  results that you do not want shared with the model provider.
- Selected UTF-8 text/Markdown context is now available with separate per-request
  approval, preview, strict size/type limits and private chat retention. It is
  never an automatic full-profile/document upload. See `ASSISTANT_DOCUMENT_CONTEXT.md`.
- The last eight turns and bounded tool-result excerpts feed the planner. Stored
  profile facts come from an explicit profile-summary tool, not model invention.
  Job/MCP text remains untrusted data, not authority to change permissions.
- Chats are private database records, not public snapshot data. Messages are stored
  locally in plaintext, not encrypted storage. Browser storage retains only the
  selected conversation ID. Reloading a chat does not repeat model requests.
- Delete chat removes its messages and conversation-step references. Separate
  action/application history and quota records are intentionally retained.
- The model receives at most 64 KB of bounded context; output is bounded to 64 KB,
  2,048 requested output tokens and three proposed tool steps. A user turn makes
  at most three model rounds and five local reads when opted in; otherwise it
  makes one planning request. There is a 20-attempt/day cap on India-local dates.
  Attempted/failed calls count; quota exhaustion stops that day's provider calls.
  No provider retry, billing change, credential probe or model fallback is automatic.
- Client request IDs deduplicate a repeated message. Concurrent messages in one
  conversation are rejected rather than silently racing. Restarted workers mark
  unfinished requests interrupted instead of claiming success or replaying them.

## Validation and remaining work

Unit coverage includes general writing, reload/idempotence, strict tool schemas,
invented IDs, disabled/expired/free-usage gates, quota failures, private-profile
isolation, concurrent step preparation, fresh-state dependent edits and chat
deletion. HTTP transport tests use a mocked Gemini endpoint. The browser journey
uses a fake model with real private chat/tool APIs and a synthetic profile; it
tests opt-in, a writing response, reviewed skill editing and reload persistence.
No live Gemini request, paid usage or real candidate-profile mutation is performed
by those fixtures.

Live key/model behaviour and real-project zero-paid eligibility still require
owner confirmation and a permitted live test. Bounded local reasoning is now
implemented; richer document/artifact tasks beyond selected text, fuller website-perception coverage and real-account MCP
integrations remain ongoing work under the expanded personal-assistant goal.
