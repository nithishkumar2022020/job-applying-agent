import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from engine.job_evidence import parse_date


TRACKING = {'source', 'ref', 'referrer', 'trid', 'oga', 'lever-source', 'lever-origin'}


def canonical_url(value):
    parts = urlsplit(value or '')
    query = sorted(set((key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
                       if not key.lower().startswith('utm_') and key.lower() not in TRACKING))
    path = parts.path.rstrip('/')
    if parts.hostname in ('jobs.lever.co', 'jobs.ashbyhq.com'):
        path = re.sub(r'/apply$', '', path)
    if parts.hostname == 'jobs.smartrecruiters.com':
        path = re.sub(r'(/\d+)-[^/]*$', r'\1', path)
    if parts.hostname and parts.hostname.endswith('.freshteam.com'):
        path = re.sub(r'(/jobs/[^/]+)(?:/.*)?$', r'\1', path)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ''))


def job_identity(job):
    known = {'greenhouse', 'lever', 'ashby', 'smartrecruiters', 'openroles', 'career_pages', 'accenture_pages', 'qualcomm_positions', 'official_jsonld', 'official_role_pages', 'official_embedded_jobs', 'employer_catalogue', 'career_agent_provider', 'research', 'jobspy'}
    if job.get('source_kind') not in known and job.get('external_id') and not str(job['external_id']).startswith('http'):
        return ':'.join((job.get('source_kind', 'unknown'), job.get('company', '').lower(), str(job['external_id'])))
    url = canonical_url(job.get('apply_url'))
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    if query.get('gh_jid'):
        return 'greenhouse:' + re.sub(r'\W', '', job.get('company', '').lower()) + ':' + query['gh_jid']
    if parts.hostname and parts.hostname.endswith('greenhouse.io') and '/jobs/' in parts.path:
        return 'greenhouse:' + re.sub(r'\W', '', job.get('company', '').lower()) + ':' + parts.path.rsplit('/', 1)[-1]
    return url or job['source'] + ':' + str(job.get('external_id') or job.get('id', ''))


def scope_key(source):
    fields = ('kind', 'slug', 'target', 'query', 'queries', 'location', 'listings', 'position_ids', 'coverage_scope')
    return hashlib.sha256(json.dumps({key: source.get(key) for key in fields}, sort_keys=True).encode()).hexdigest()[:20]


def decorate(job, checks):
    check = checks.get(job['source'], {})
    errors = [check.get('error')] if check.get('status') == 'error' else []
    job['coverage_warning'] = (check.get('error') or 'Source coverage is partial') if check.get('status') == 'partial' else None
    job['source_error'] = '; '.join(error for error in errors if error) or None
    verified = parse_date(job.get('last_verified_at') or job.get('last_checked'))
    age = max(0, (datetime.now(timezone.utc) - verified).total_seconds() / 86400) if verified else None
    unobserved = (check.get('last_observed_at') and job.get('last_seen_at') != check['last_observed_at']) or (check.get('status') == 'partial' and not check.get('last_observed_at'))
    job['freshness'] = dict(status='closed' if not job.get('active') else 'cached' if job['source_error'] or unobserved or job.get('details_status') != 'available' else 'verified' if verified else 'unverified',
                            published_at=job.get('posted_at'), first_seen_at=job.get('first_seen_at'),
                            last_seen_at=job.get('last_seen_at'), last_verified_at=verified.isoformat() if verified else None)
    job['freshness']['age_days'] = round(age, 2) if age is not None else None
    if job['freshness']['status'] == 'verified' and age > 7:
        job['freshness']['status'] = 'stale'
    if job['freshness']['status'] != 'verified':
        job['office_experience_confirmed'] = False
    job.pop('assessment_fingerprint', None)
    return job
