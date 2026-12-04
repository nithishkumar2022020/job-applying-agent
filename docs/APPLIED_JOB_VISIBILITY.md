# Applied jobs in discovery

The jobs list and map hide recorded applications by default. **Show applied jobs**
reveals them with an **Applied · recorded** badge. Saved jobs retain their bookmark
and show the same badge, even while hidden from discovery.

**Mark applied**, available on a row or in job details, asks whether the candidate
actually submitted. With the local backend connected, this records a human
submission attestation in the existing application workspace. It does not submit
anything or claim independent portal verification. Without the backend, the mark
is saved only in that browser's local storage. Private application history is
never written into public job snapshots.

On startup, on window focus and every 30 seconds, the live dashboard reads workspace
outcomes and up to 200 recent legacy history entries. Confirmed/attested submission
and response records count; opening, filling, submission attempts and unconfirmed
extension observations do not. A withdrawn workspace retains its prior submission
mark when its event history includes that submission attestation.

Matching uses job IDs, legacy aliases and canonical employer URLs, never job title
alone. Tracking parameters are ignored; requisition parameters are retained.
Browser-local marks persist across job refreshes and page reloads. They do not
automatically sync between different browsers, origins or devices; live backend
workspace history is the durable cross-browser source. Clearing browser storage
removes local-only marks.

Validation: Node identity/state tests; isolated static-browser mark/cancel/reload/
saved-job fixtures; local API application-workspace regression. No real employer
application or submission is performed by these tests.
