"""Recheck one known employer listing through existing ownership/robots gates."""
import json
from pathlib import Path

from engine.continuous import DiscoveryLease
from engine.employers import company_key
from engine.research_verifier import ResearchVerifier
from engine.research_workspace import _url


class JobInvestigation:
    def __init__(self, base, store, verifier=None):
        self.base, self.store = Path(base), store
        self.verifier = verifier or ResearchVerifier(base, store)

    def run(self, job, profile):
        employers = json.loads((self.base / 'config/employers.json').read_text())['employers']
        matches = [employer for employer in employers if company_key(employer['name']) == company_key(job['company'])]
        if len(matches) != 1:
            return dict(status='needs_review', reason='Employer ownership could not be uniquely resolved; no page fetched', evidence=[])
        candidate = dict(employer_id=matches[0]['id'], company=matches[0]['name'], title=job['title'], url=_url(job['apply_url']))
        lease = DiscoveryLease(self.store.path)
        if not lease.acquire():
            return dict(status='deferred', reason='Another discovery or research worker is active; no page fetched. Retry after it finishes.', evidence=[])
        try:
            return self.verifier.verify(candidate, profile)
        finally:
            lease.release()
