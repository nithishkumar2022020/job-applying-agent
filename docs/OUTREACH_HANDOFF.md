# Selected job → private outreach draft

Correspond remains a separate product on `cold-mailing-bot`. Start its loopback
service on port 8021 using that checkout's README. Do not launch the inherited
job-agent server from the cold-mail branch or merge the products' databases.

1. Open an active, non-excluded RoleAtlas listing's quick view.
2. Choose **Draft company outreach**. Correspond opens in a new tab with public
   job metadata previewed. There is no profile/document export or automatic import.
3. Review and explicitly import the selection. Enter and confirm the company's
   official careers source; imported metadata is not ownership verification.
4. Run bounded public recruiting-contact research, review an explicit career-email
   invitation, and prepare the role-specific draft. A general careers mailbox is
   not a verified individual HR employee or original poster. Missing evidence does
   not permit guessing an address. Draft preparation does not send an email.

The existing Correspond private profile supplies draft facts. RoleAtlas does not
transfer its profile, answers, applications, documents, credentials or approvals.
Existing editor changes and pending actions are preserved; replacing an existing
selection requires a separate explicit action. The draft remains unapproved and
unsent until the product's normal review process is followed. Gmail is not connected.

## Public metadata contract

Only `application_id`, `job_id`, `source_revision`, `company`, `title` and
`posting_url` cross the boundary. The fixed target is
`http://127.0.0.1:8021/#application-handoff=<encoded JSON>`. There is no cross-origin
API request or URL-query payload. Correspond consumes and clears the fragment,
then requires explicit import and separate source confirmation.

`application_id` starts with `selection_` and is derived from the canonical job
identifier. It is a selection identity, not proof that an application exists or
was submitted. `source_revision` is a stable, safe-integer digest of public job
metadata, not an employer-provided chronological revision or verification date.
Unchanged metadata replays idempotently; changed company/title/URL changes its
revision. No saved-job or application-history record is modified by opening it.

Private-shaped hosts, credentials, URL fragments, unsupported query parameters,
oversized metadata and archived/excluded jobs do not generate a handoff link.
Parameters are not silently stripped. Frontend URL validation is not DNS or
ownership verification; the cold backend retains its stricter validation and
public-address checks before actual research. Both services remain local/private.

## Validation

Node tests cover allowlisting, stable identity/revisions, public ATS identifiers,
private URLs and encoded-size limits. `tests/check_outreach_link_browser.py`
tests the actual static quick view with synthetic jobs and no external requests.
Its explicit `--check-local-cold-preview` option also tests the live loopback
Correspond UI, blocking every write and confirming no import or research starts.
The cold branch independently tests strict import, source/draft bindings,
incoming fragments and dirty-editor preservation.
