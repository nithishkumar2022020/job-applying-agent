# RoleAtlas workspace assistant

## Goal and current milestone

The active objective has expanded to a general personal assistant with opt-in
MCP tools, not only a preferences or job-workflow assistant. The first tools
operate the RoleAtlas website: profile/stack changes, listing management and
retrieval, job investigation, feedback-driven relevance improvements and the
remaining website workflows. See `GENERAL_ASSISTANT_MCP.md` for the newer scope,
typed control catalogue, investigation tasks and tested MCP protocol adapter.
This milestone is the working action/feedback foundation, **not completion of that
whole objective**.

Use **Ask RoleAtlas** in the lower-right corner, **Ask assistant** on a listing,
or **Ask assistant about this job** in its details. The local backend is required
for private tool actions; public static snapshots do not contain the candidate's
feedback, chat history or application outcomes.

## Available commands

- `add Kubernetes to my tech stack`
- `remove Angular from my tech stack`
- `set my tech stack to Python, FastAPI, RAG` (replacement is previewed)
- `search Python` (cached employer records, not a new web search)
- `get more info about this job` (select/open a listing first)
- `hide this listing`, `mark this job irrelevant`, `restore this listing`
- `retrieve hidden jobs`, `show rules`, `show history`
- `open profile`, `open companies`, `open applications`, `open sources`
- `show map`, `list view`, `dark mode`, `save this job`, `prepare documents`
- `search jobs now` (hands off to the existing discovery control)

Read actions execute immediately. Chat-requested profile and listing changes show
a preview with Apply/Cancel. The explicit **Not relevant** listing button is a
direct instruction: it saves feedback immediately and automatically learns a
similar-role rule, per the user's chosen policy.

## Automatic relevance learning

Unambiguous specialist titles learn a family rule (for example Angular or .NET),
matching other **titles**, not incidental technology mentions in descriptions.
Otherwise the automatic rule is limited to the same title at the same employer;
it does not ban every engineer role, an entire employer or a degree discipline.
Learned rules are shown with a Disable control. A per-listing Restore creates a
visible exception without reviving jobs excluded by the hard eligibility checks.
Disabling a family rule does not silently undo individual hide/irrelevant choices.

Feedback is keyed by employer requisition identity/canonical URL, not title alone.
It survives source refreshes and canonical aliases. Employer evidence, saved IDs,
application history and original assessments remain intact. New alert generation
and notification claims respect private feedback; existing inbox items remain
historical records. Public discovery snapshots are not modified by feedback.

## Safety and visibility

No arbitrary shell execution, injected JavaScript, arbitrary HTTP tools, CAPTCHA
bypass, unattended submissions or email sending are exposed. Existing controls
retain their own validation/approval rules. Stack updates call the existing
profile updater and preserve every other profile field. Previews expire after
30 minutes, reject stale profile revisions and cannot be replayed. Plans and
outcomes persist in the private database; action logs omit private request values.
UI handoff is explicitly not a claim that a downstream operation finished.

Quick-command mode remains local, bounded command matching. General conversation
mode now has a separately gated Gemini planner; see `ASSISTANT_CONVERSATIONS.md`.
No live model requests, billing settings or credentials are changed by the
implementation/fixtures. Unexpected commands ask for clarification instead of
inventing actions.

## Remaining work toward the full objective

1. Broaden the typed action catalogue to the rest of the site's filters, source
   controls, research workflows, profile settings and application/document controls.
2. Validate the new provider-neutral, free-usage-gated conversational planner live
   after owner approval; extend its reviewed tool steps into bounded reasoning
   loops without bypassing mutation approvals.
3. Expand real-employer validation of the new official-job investigation path;
   ownership/access checks, shared lease and task progress are implemented, while
   browser coverage remains a synthetic access-failure fixture.
4. Expand conversational context, clarification, cancellation/recovery, action
   receipts and multi-action workflows without silently changing hard requirements.
5. Verify each exposed action end-to-end, including interrupted requests and
   stale UI/profile state. Real final application submissions remain separately
   approved, not a generic assistant tool.

## Validation

`tests/test_site_assistant.py` covers preview/approval, replay and stale-profile
rejection, profile preservation, automatic similarity, narrow restores, rule
disable, private snapshot isolation, alert suppression, command validation and
action history. `tests/check_site_assistant_browser.py` uses real tool APIs with
a temporary synthetic dashboard: auto similarity, restore, stack preview/save,
reload persistence, both themes and mobile/tablet/desktop widths. No employer or
model requests and no real candidate profile mutations occur in that fixture.
