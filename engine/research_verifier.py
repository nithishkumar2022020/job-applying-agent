"""Official-page verification for the bounded, caller-driven research workspace."""
import hashlib
import json
import re
import urllib.error
from dataclasses import asdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from engine.company_feeds import Job, SourceResult, clean_text, openroles_job
from engine.discovery import assess, assessment_fingerprint
from engine.employers import company_key
from engine.job_identity import canonical_url
from engine.job_evidence import description_sections, parse_date
from engine.official_pages import read_structured_page
from datetime import datetime, timezone


class Element:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self):
        return clean_text(' '.join(child.text() if isinstance(child, Element) else child for child in self.children))

    def nodes(self):
        yield self
        for child in self.children:
            if isinstance(child, Element):
                yield from child.nodes()


class JobDocument(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = Element()
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        element = Element(tag, attrs)
        self.stack[-1].children.append(element)
        if tag not in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'):
            self.stack.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if not any(node.tag in ('script', 'style', 'noscript', 'nav', 'footer', 'form') for node in self.stack):
            self.stack[-1].children.append(data)


def semantic_job(source, html, url):
    document = JobDocument()
    document.feed(html)
    nodes = list(document.root.nodes())
    titles = [node.text() for node in nodes if node.attrs.get('itemprop') == 'title']
    titles = titles or [node.text() for node in nodes if node.tag == 'h1']
    titles = list(dict.fromkeys(re.sub(r'^Job Title:\s*', '', title, flags=re.I) for title in titles if title))
    if len(titles) != 1:
        raise ValueError('A single official listing title could not be verified')
    sections, locations = [], []
    host = urlsplit(url).hostname
    for node in nodes:
        if node.attrs.get('itemprop') == 'description':
            text = node.text()
            if text.startswith('Wipro Limited (NYSE:'):
                continue
            text = text.split('Reinvent your world.')[0].strip()
            if text:
                sections.append(dict(heading='Job description', text=text))
        classes = node.attrs.get('class', '').split()
        if host == 'www.amazon.jobs' and node.tag == 'div' and 'section' in classes:
            headings = [child.text() for child in node.children if isinstance(child, Element) and child.tag == 'h2']
            if headings and headings[0] in ('Description', 'Basic Qualifications', 'Preferred Qualifications'):
                sections.append(dict(heading=headings[0], text=node.text()[len(headings[0]):].strip()))
        if host == 'www.amazon.jobs' and 'location-icon' in classes:
            locations.append(node.text())
        if host == 'careers.wipro.com' and node.tag == 'div' and 'col-xs-12' in classes:
            if re.match(r'^(?:City|State/Province):', node.text()):
                locations.append(node.text().split(':', 1)[1].strip())
        if node.attrs.get('itemprop') == 'jobLocation':
            locations.append(node.text())
    if not sections or sum(len(section['text']) for section in sections) < 120:
        raise ValueError('Role details are missing or require manual browser review; search snippets are not evidence')
    sections = [part for section in sections for part in description_sections(section['heading'] + ': ' + section['text'])]
    return Job(source=source['name'], source_kind='research', external_id=canonical_url(url),
               title=titles[0], company=source['company'], location=', '.join(dict.fromkeys(locations)),
               description='\n\n'.join(section['heading'] + '\n' + section['text'] for section in sections),
               description_sections=sections, apply_url=url)


class ResearchVerifier:
    def __init__(self, base, store):
        self.base, self.store = Path(base), store

    def source(self, candidate):
        employers = json.loads((self.base / 'config/employers.json').read_text())['employers']
        employer = next((item for item in employers if item['id'] == candidate.get('employer_id')), None)
        if not employer or company_key(employer['name']) != company_key(candidate['company']):
            raise ValueError('Employer identity requires catalogue review before fetching')
        hosts = set()
        for key in ('homepage', 'career_url'):
            host = urlsplit(employer.get(key) or '').hostname
            if host:
                hosts.update((host, 'www.' + host.removeprefix('www.')))
                if key == 'homepage' and not any(host.endswith(ats) for ats in ('greenhouse.io', 'lever.co', 'ashbyhq.com', 'freshteam.com', 'smartrecruiters.com')):
                    hosts.update(prefix + '.' + host.removeprefix('www.') for prefix in ('careers', 'career', 'jobs'))
        parsed = urlsplit(candidate['url'])
        for source in json.loads((self.base / 'config/discovery_sources.json').read_text())['sources']:
            if source.get('employer_id') == employer['id'] or company_key(source.get('company', '')) == company_key(employer['name']):
                hosts.update(source.get('allowed_hosts', []))
                target_host = urlsplit(source.get('target') or source.get('homepage') or '').hostname
                if target_host and target_host.endswith('.freshteam.com'):
                    hosts.add(target_host)
                ats_hosts = {'greenhouse': ('boards.greenhouse.io', 'job-boards.greenhouse.io'),
                             'lever': ('jobs.lever.co',), 'ashby': ('jobs.ashbyhq.com',),
                             'smartrecruiters': ('jobs.smartrecruiters.com',)}
                if source.get('slug') and parsed.hostname in ats_hosts.get(source['kind'], ()):
                    if parsed.path.split('/')[1:2] == [source['slug']]:
                        hosts.add(parsed.hostname)
        if parsed.scheme != 'https' or parsed.hostname not in hosts or parsed.port not in (None, 443):
            raise ValueError('URL ownership is not verified for this employer; no third-party page was fetched')
        return dict(name='Research · ' + employer['id'], company=employer['name'], category=employer['category'],
                    employer_id=employer['id'], kind='research', coverage_scope='position_watchlist',
                    allowed_hosts=sorted(hosts))

    def verify(self, candidate, profile):
        result = dict(status='needs_review', reason='', evidence=[], profile_fingerprint=assessment_fingerprint(profile))
        try:
            source = self.source(candidate)
            html, final_url = read_structured_page(candidate['url'], set(source['allowed_hosts']))
            if canonical_url(final_url) != canonical_url(candidate['url']):
                raise ValueError('Redirect changed the listing identity; review the destination before import')
            document = JobDocument()
            document.feed(html)
            if re.search(r'this (?:job|position|role) (?:is closed|has been filled|is no longer available)|no longer accepting applications', document.root.text(), re.I):
                result['status'] = 'closed'
                raise ValueError('Employer explicitly marks the opening unavailable; existing cached records are unchanged pending their own checks')
            from openroles.providers import careersite
            structured = []
            for posting in careersite.postings(html):
                item = careersite._job(final_url, final_url, posting)
                if item and canonical_url(item.url) == canonical_url(final_url) and item.description:
                    structured.append(item)
            job = openroles_job(source, structured[0]) if len(structured) == 1 else semantic_job(source, html, final_url)
            if clean_text(job.title).casefold() != clean_text(candidate['title']).casefold():
                raise ValueError('Official title differs from discovered title; review before importing')
            facts = assess(dict(asdict(job), category=source['category'], source_work_mode=job.work_mode), profile)
            expiry = parse_date(job.valid_through)
            if expiry and expiry <= datetime.now(timezone.utc):
                result['status'] = 'closed'
                raise ValueError('Official application deadline has passed; no open lead imported')
            result['evidence'] = [dict(field='official_role', source_url=final_url, excerpt=job.description[:1800])]
            result['status'] = 'excluded' if facts['status'] == 'excluded' else 'verified_review'
            result['reason'] = '; '.join(facts['reasons'] if facts['status'] == 'excluded' else [facts['inclusion_reason']] + facts['warnings'])[:1000]
            with self.store.connect() as connection:
                urls = connection.execute("SELECT json_extract(data,'$.apply_url') FROM jobs WHERE json_extract(data,'$.active')=1").fetchall()
            if result['status'] == 'verified_review' and any(canonical_url(row[0]) == canonical_url(job.apply_url) for row in urls):
                result['status'] = 'duplicate'
                result['reason'] = 'Existing canonical requisition reverified; not an additional vacancy. ' + result['reason'][:850]
            source_result = SourceResult([job], listings_complete=False, coverage_scope='position_watchlist', discovered_count=1, fetched_detail_count=1)
            self.store.save_source(source, source_result, profile)
            result['job_id'] = hashlib.sha256((job.source + ':' + (job.external_id or job.apply_url)).encode()).hexdigest()[:24]
        except urllib.error.HTTPError as error:
            result['status'] = 'access_blocked' if error.code in (401, 403, 429) else 'needs_review'
            result['reason'] = 'Official page returned HTTP ' + str(error.code) + '; existing cached listings are unchanged'
            error.close()
        except (ValueError, OSError, TimeoutError) as error:
            result['reason'] = str(error)[:500]
            if re.search(r'robots|access unconfirmed', result['reason'], re.I):
                result['status'] = 'access_blocked'
        return result
