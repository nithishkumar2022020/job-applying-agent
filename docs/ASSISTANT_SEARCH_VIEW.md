# Current search-view context

The general assistant can optionally understand the actual job/saved list you
are discussing, instead of substituting an unrelated database search. This is
explicit, per-request context sharing, not permission to read arbitrary inputs.

## Use

Open **Ask RoleAtlas → General assistant → Include my current search view**.
Review the preview, then approve sharing it with your next request. It contains:

- Current tab and list/map mode, without treating list rows as the map viewport.
- Applied job-search filters separately from pending, unsaved filter selections.
- The current search query, sort, company scope and Show applied setting.
- At most 20 rendered job/saved-list references in their current list order.
  Other tabs contribute no listing rows. Counts disclose incomplete row coverage.

The preview is frozen. If filters, list order/rows or the tab change before sending,
the client requires a fresh preview and approval, or removal of this context.
It does not silently reapply filters. This is browser-observed state at request
time, not proof that the view remains unchanged during model reasoning.

Ask, for example, “Why am I seeing these roles?” or “Save the first role in this
list.” A mutation remains a reviewed preview. Even included listing IDs do not
authorise saving, hiding, submitting or changing facts automatically.

## Trust and privacy

Backend validation accepts only the bounded search schema and explicit boolean
approval. Arbitrary form values, profile contacts, passwords and private-document
fields are rejected. The selected IDs are resolved against existing job records;
titles, employers, status, feedback and eligibility metadata come from those
records, not client-supplied claims. Unknown IDs remain unresolved, and cannot
be used by model-proposed listing actions. Hidden/excluded/archived records stay
labelled rather than being silently converted into new recommendations.
Warning excerpts disclose truncation; inspect the stored listing for full detail.
The shared packet drops lower-ranked control/tool metadata as needed to preserve
explicitly selected context within its 64 KB budget. Omitted tools/controls are
not evidence that they do not exist.

Only the current request receives this snapshot. Selection clears after accepted
enqueue and when switching, creating or deleting chats. It is not automatically
reattached later. The snapshot is retained in the private chat/queued request and
removed by chat deletion; prior answer excerpts may still enter bounded history.
It is not a public static export. Provider consent, billing gates, request limits
and the other action approvals continue to apply.

## Validation and limits

Unit tests cover schema/consent rejection before budget use, actual-record
resolution, unresolved IDs, hidden-job labels, changed-context deduplication,
queue forwarding, no implicit reuse and a proposed bookmark from a shared row
without a separately selected job. The real API/browser fixture uses a fake model
to test stale-preview rejection, exact applied-versus-pending values and one-request
sharing scope. Existing responsive/theme and action regressions run alongside it.

This does not establish live-model quality or comprehensive website understanding.
It does not inspect map viewport coordinates, every saved row, arbitrary forms,
screen pixels, external browsing sessions or account contents. Richer general
assistant tasks and owner-approved live testing remain part of the active goal.
