"""Read an employer's declared JSON job catalogue without executing JavaScript."""
import json
import re
import urllib.error
from urllib.parse import urljoin, urlsplit

from engine.company_feeds import Job, SourceResult, clean_text, detail_candidate, role_priority
from engine.official_pages import read_structured_page


def embedded_items(html, variable):
    if not re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]{0,79}', variable):
        raise ValueError('Invalid public catalogue variable')
    matches = list(re.finditer(r'\b(?:const|let|var)\s+'+re.escape(variable)+r'\s*=\s*', html))
    if len(matches) != 1:
        raise ValueError('A single native job catalogue could not be verified; cached records retained')
    try:
        items, consumed = json.JSONDecoder().raw_decode(html[matches[0].end():])
    except ValueError:
        raise ValueError('Native job catalogue is not literal JSON; scripts were not executed') from None
    if not isinstance(items, list) or len(items) > 2000 or not all(isinstance(item, dict) for item in items):
        raise ValueError('Native job catalogue has an unsupported shape or size')
    return items


def fetch_embedded_jobs(source):
    from openroles.providers import careersite
    from engine.company_feeds import openroles_job
    from engine.job_identity import canonical_url
    url = source['target']
    hosts = set(source.get('allowed_hosts', []))
    html, final_url = read_structured_page(url, hosts)
    if canonical_url(final_url) != canonical_url(url):
        raise ValueError('Official catalogue identity changed; review before importing')
    items = embedded_items(html, source.get('list_variable', 'greenhouse_list'))
    links = {}
    for match in re.finditer(r'href=["\']([^"\']+)["\']', html, re.I):
        link = urljoin(final_url, match.group(1))
        parsed = urlsplit(link)
        identifier = re.fullmatch(r'/careers/jobs/(\d+)/?', parsed.path)
        if parsed.scheme == 'https' and parsed.hostname in hosts and identifier:
            links[identifier.group(1)] = link
    jobs, errors = [], []
    discovered = 0
    for item in items:
        country = str(item.get('country', '')).strip().lower()
        if country not in ('india', 'in'):
            continue
        discovered += 1
        identifier = str(item.get('job_id') or '')
        if not identifier.isdigit() or identifier not in links or not item.get('title') or not item.get('location'):
            errors.append('India metadata lacks a verified native title/location/application link')
            continue
        jobs.append(Job(source=source['name'], source_kind='official_embedded_jobs', external_id=identifier,
                        title=clean_text(item['title']), company=source['company'], location=clean_text(item['location']),
                        description='', apply_url=links[identifier], employment_type=clean_text(item.get('hiring_type', '')),
                        work_mode='remote' if str(item.get('remote_position', '')).lower() == 'yes' else '', details_status='deferred'))
    wanted = [job for job in jobs if detail_candidate(job.title, job.location, source, job.external_id, job.employment_type)]
    wanted.sort(key=lambda job: (job.external_id in source.get('_known_detail_ids', []), role_priority(job.title)))
    fetched = 0
    for job in wanted[:max(0,min(40,int(source.get('detail_limit',20))))]:
        try:
            content, final = read_structured_page(job.apply_url, hosts)
            candidates = []
            for posting in careersite.postings(content):
                item = careersite._job(final_url, final, posting)
                if item and canonical_url(item.url) == canonical_url(job.apply_url) and clean_text(item.title).casefold() == job.title.casefold() and item.description:
                    candidates.append(item)
            if len(candidates) != 1:
                raise ValueError('Exact structured job detail is unavailable; native metadata retained')
            full = openroles_job(source, candidates[0])
            job.description, job.description_sections = full.description, full.description_sections
            job.employment_type = full.employment_type or job.employment_type
            job.posted_at, job.valid_through = full.posted_at, full.valid_through
            job.work_mode = full.work_mode or job.work_mode
            job.compensation, job.salary_text = full.compensation, full.salary_text
            job.details_status = 'available'
            fetched += 1
        except (ValueError, OSError, urllib.error.URLError):
            errors.append('Detail unavailable for requisition '+job.external_id+'; native metadata retained')
    deferred = sum(not job.description for job in jobs)
    return SourceResult(jobs, listings_complete=False, details_complete=not deferred and not errors,
                        coverage_scope='embedded_page', discovered_count=discovered, fetched_detail_count=fetched,
                        deferred_count=deferred, errors=errors)
