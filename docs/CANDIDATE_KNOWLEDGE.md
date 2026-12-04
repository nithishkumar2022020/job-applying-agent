# Private candidate knowledge graph

The candidate owns the facts; a model only consumes evidence. No graph database,
embedding service, paid model or new infrastructure is required. The graph is
derived on demand from the existing private profile, confirmed numbered history
and current confirmed document inventory. Those stores remain authoritative.

## Contents and provenance

- Candidate, employment/education records, organisations, skills and evidence
  nodes have typed relationships and stable identifiers. Each scalar assertion
  identifies its source key/record, confirmation state and review sensitivity.
- Projects enter answer context only from confirmed, non-superseded inventory.
  Stale profile-derived inventory and unconfirmed resume placeholders are not
  promoted. Pending inventory is counted rather than presented as knowledge.
- `mentions_skill` means literal mention in a confirmed project description; it
  is not proof of proficiency or years of experience. Internships never increase
  saved full-time tenure. Month precision stays month precision.
- Missing facts remain unknown. An absent Neo4j work record does not establish
  that the candidate has never worked there. Multiple matching institutions or
  different facts require record selection or clarification, not silent ranking.
- Contact/address and structured screening/compensation assertions are omitted
  unless explicitly requested through the authorised private API. Professional
  free-text evidence is still private candidate content: review before sharing.
  There is no automatic external provider export or transmission.

## Local interfaces

Both routes require the local dashboard Origin or a currently paired extension.
They return `Cache-Control: no-store` and never approve, fill or submit anything.

- `GET /api/knowledge/graph`: provider-independent JSON nodes, edges, assertions,
  evidence, unknowns and revision. `?include_private=true` includes structured
  private/review-only values; keep that response local unless specifically approved.
- `POST /api/knowledge/query`: a bounded `key` or `question`, optionally a
  `record_id`, explicit `country`, `employer` and `include_private` flag. Results
  distinguish proposed, unknown, withheld and needs-clarification states and
  cite assertion IDs. Every returned answer remains a reviewable proposal.

Examples: `{"question":"Location (City)*"}` retrieves the saved city;
`{"key":"start_month","record_id":"vbit-btech-ece-2025"}` retrieves that
confirmed record's month. `{"key":"worked_at","employer":"Neo4j"}` asks
the candidate when no positive record exists. A salary range does not become a
single expected CTC. Work-authorisation booleans require an explicit matching
country and fresh review even when known.

## Existing integrations

The graph and existing form-answer/active-Codex pipeline share one fact builder,
`engine/candidate_facts.py`. Existing answer fact IDs, wording, source metadata,
ordering, context hashes and approval contracts remain compatible. Gemini or
another model can consume the same private graph/query contract without owning
the knowledge or needing to relearn the resume.

Application-specific approved answers remain in their existing scoped answer
store and API; they are not globalised into candidate facts. Their original
application/question/context and approval checks still apply. A model cannot
write facts through the graph. Candidate corrections use existing explicit
profile/history/inventory approval flows; the next graph read reflects the
change and its revision changes. Provider settings and API keys are never nodes.

This is not a promise that every remaining application question is answerable.
Relocation commitments, past employment not present in history, demographic
choices, signatures, consent and unknown screening facts still need the candidate.
