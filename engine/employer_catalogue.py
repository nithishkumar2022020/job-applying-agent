"""Bounded native employer cards and exact per-requisition details."""
from html import escape
from html.parser import HTMLParser
import time
from urllib.parse import parse_qs, urlsplit

from engine.company_feeds import Job, SourceResult, clean_text, detail_candidate, role_priority
from engine.job_evidence import description_sections
from engine.official_pages import read_structured_page


def read_page(url):
    from engine.company_feeds import REQUEST_LOCK, REQUEST_TIMES
    with REQUEST_LOCK:
        clock = time.monotonic()
        scheduled = max(clock, REQUEST_TIMES.get('neysa.ai', 0) + 2)
        REQUEST_TIMES['neysa.ai'] = scheduled
    time.sleep(max(0, scheduled - clock))
    return read_structured_page(url, {'neysa.ai'})


class NeysaPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.cards, self.card = [], [], None
        self.title, self.description, self.properties = [], [], {}
        self.property = None

    def inside(self, name):
        return any(name in classes for _, classes in self.stack)

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        classes = values.get('class', '').split()
        if self.inside('job-description') and tag not in ('script', 'style'):
            self.description.append('<' + tag + '>')
        if tag not in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'):
            self.stack.append((tag, classes))
        if len(self.stack) > 100:
            raise ValueError('Employer page nesting exceeds the supported bound')
        if 'job-card' in classes:
            self.card = dict(title=[], location=[], urls=[], depth=len(self.stack))
        if 'detail-item' in classes:
            self.property = dict(label=[], value=[], depth=len(self.stack))
        if tag == 'a' and self.card and values.get('href'):
            self.card['urls'].append(values['href'])

    def handle_data(self, data):
        if self.inside('script') or self.inside('style'):
            return
        if self.card:
            for name, target in (('job-title', 'title'), ('details-highlight', 'location')):
                if self.inside(name):
                    self.card[target].append(data)
        if self.inside('job-title') and any(tag == 'h1' for tag, _ in self.stack):
            self.title.append(data)
        if self.inside('job-description'):
            self.description.append(escape(data))
        if self.property:
            for target in ('label', 'value'):
                if self.inside(target):
                    self.property[target].append(data)

    def handle_endtag(self, tag):
        if self.inside('job-description') and tag not in ('script', 'style'):
            self.description.append('</' + tag + '>')
        matches = [index for index, (opened, _) in enumerate(self.stack) if opened == tag]
        if not matches:
            return
        depth = matches[-1]
        if self.card and depth < self.card['depth']:
            if self.card['title']:
                self.cards.append(self.card)
            self.card = None
        if self.property and depth < self.property['depth']:
            self.properties[clean_text(' '.join(self.property['label'])).lower()] = clean_text(' '.join(self.property['value']))
            self.property = None
        self.stack = self.stack[:depth]


def neysa_identity(url):
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    query = parse_qs(parsed.query, keep_blank_values=True)
    identifiers = query.get('job_id', [])
    if parsed.scheme != 'https' or parsed.netloc != 'neysa.ai' or parsed.path != '/careers/job-openings/' or set(query) != {'job_id'} or len(identifiers) != 1 or not identifiers[0].isdigit() or parsed.fragment:
        return None
    return identifiers[0]


def fetch_employer_catalogue(source):
    target = source['target']
    if target != 'https://neysa.ai/careers/job-openings/' or source.get('company') != 'Neysa':
        raise ValueError('This native catalogue requires its reviewed employer URL and identity')
    page, final = read_page(target)
    if final != target:
        raise ValueError('Employer catalogue redirected; review ownership before importing')
    parser = NeysaPage()
    parser.feed(page)
    if not parser.cards:
        raise ValueError('Native job cards missing; cached records retained, not an empty board')
    jobs, errors, seen = [], [], set()
    for card in parser.cards[:500]:
        urls = {url for url in card['urls'] if neysa_identity(url)}
        if len(urls) != 1 or not card['location']:
            errors.append('Native card lacks a unique employer requisition URL or location')
            continue
        url = next(iter(urls))
        identifier = neysa_identity(url)
        if identifier in seen:
            continue
        seen.add(identifier)
        jobs.append(Job(source=source['name'], source_kind='employer_catalogue', external_id=identifier,
                        title=clean_text(' '.join(card['title'])), company='Neysa',
                        location=clean_text(' '.join(card['location'])), description='', apply_url=url,
                        company_type=source.get('company_type', 'unknown'), company_size=source.get('company_size', 'unknown'),
                        details_status='deferred'))
    wanted = [job for job in jobs if detail_candidate(job.title, job.location, source, job.external_id)]
    wanted.sort(key=lambda job: (job.external_id in source.get('_known_detail_ids', []), role_priority(job.title)))
    for job in wanted[:max(0, min(20, int(source.get('detail_limit', 5))))]:
        try:
            content, final = read_page(job.apply_url)
            detail = NeysaPage()
            detail.feed(content)
            if neysa_identity(final) != job.external_id or clean_text(' '.join(detail.title)).casefold() != job.title.casefold() or not detail.description:
                raise ValueError('Exact native job detail unavailable')
            job.description_sections = description_sections(''.join(detail.description))
            job.description = clean_text(''.join(detail.description))
            qualification = detail.properties.get('minimum qualifications', '')
            if qualification:
                job.description_sections.append(dict(heading='Minimum qualifications', text=qualification))
                job.description += '\nMinimum qualifications: ' + qualification
            job.employment_type = detail.properties.get('type', '')
            location = detail.properties.get('location', '')
            if location:
                job.location = location
            job.work_mode = 'onsite' if 'on-site' in location.lower() or 'onsite' in location.lower() else 'hybrid' if 'hybrid' in location.lower() else 'remote' if 'remote' in location.lower() else ''
            job.details_status = 'available'
        except (ValueError, OSError) as error:
            errors.append('Requisition ' + job.external_id + ': ' + type(error).__name__ + '; native metadata retained')
    deferred = sum(not job.description for job in jobs)
    return SourceResult(jobs, listings_complete=False, details_complete=not deferred and not errors,
                        coverage_scope='employer_page', discovered_count=len(parser.cards),
                        fetched_detail_count=len(jobs) - deferred, deferred_count=deferred, errors=errors)
