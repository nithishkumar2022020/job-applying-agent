from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

from engine.company_feeds import Job, USER_AGENT, clean_text

ROBOTS_CACHE = {}


def read_public(url):
    from openroles.robots import allowed
    parsed = urlparse(url)
    host = parsed.netloc
    if parsed.scheme != 'https' or parsed.hostname not in ('www.accenture.com', 'careers.qualcomm.com'):
        raise ValueError('Unsupported official employer host')
    cached = ROBOTS_CACHE.get(host)
    if not cached or time.monotonic() - cached[0] > 3600:
        request = urllib.request.Request('https://' + host + '/robots.txt', headers={'User-Agent': USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                rules = response.read(500000).decode('utf-8', errors='replace')
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise ValueError(f'Employer robots access is unconfirmed (HTTP {error.code}); not bypassed') from error
            rules = ''
        cached = (time.monotonic(), rules)
        ROBOTS_CACHE[host] = cached
    path = parsed.path + ('?' + parsed.query if parsed.query else '')
    if not allowed(cached[1], USER_AGENT, path):
        raise ValueError('Employer robots.txt does not allow this page; use the official site manually')
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json,text/html'})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read(3000000).decode('utf-8', errors='replace'), response.url


class VisibleJobText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.headings = []
        self.heading = None
        self.ignored = 0

    def handle_starttag(self, tag, attributes):
        if tag in ('script', 'style', 'noscript'):
            self.ignored += 1
        if tag == 'h1':
            self.heading = []

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.ignored = max(0, self.ignored - 1)
        if tag == 'h1' and self.heading is not None:
            self.headings.append(clean_text(' '.join(self.heading)))
            self.heading = None

    def handle_data(self, data):
        if not self.ignored and data.strip():
            self.parts.append(data.strip())
            if self.heading is not None:
                self.heading.append(data.strip())


def fetch_accenture_pages(source):
    jobs = []
    for listing in source.get('listings', []):
        url = listing['url']
        parsed = urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname != 'www.accenture.com' or parsed.path != '/in-en/careers/jobdetails':
            raise ValueError('Accenture reader only accepts official India job-detail links')
        expected = parse_qs(parsed.query).get('id', [''])[0].removesuffix('_en')
        if not re.fullmatch(r'[A-Z0-9-]+', expected):
            raise ValueError('Invalid Accenture job identifier')
        try:
            content, final_url = read_public(url)
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                continue
            raise
        if urlparse(final_url).path != '/in-en/careers/jobdetails':
            continue
        parser = VisibleJobText()
        parser.feed(content)
        text = clean_text(' '.join(parser.parts))
        if re.search(r'job (?:is no longer|has expired|not available)', text, re.I):
            continue
        if expected not in text or 'Job Description' not in text or not parser.headings:
            raise ValueError('Cannot verify the requested job description; no placeholder listing was saved')
        location = re.search(r'Job\s+No\.\s*' + re.escape(expected) + r'\s*\|\s*(.*?)\s+(?:Save this job|Unsave this job|Apply for this job|Job Description)', text, re.I)
        if not location:
            raise ValueError('Job location could not be verified')
        description = text.split('Job Description', 1)[1].split('Additional Information', 1)[0].strip()
        jobs.append(Job(source=source['name'], source_kind='accenture_pages', external_id=expected,
                        title=parser.headings[0], company='Accenture', location=location.group(1),
                        description=description, apply_url=url, company_type='mnc', company_size='enterprise'))
    return jobs


def fetch_qualcomm_positions(source):
    jobs = []
    for position in source.get('position_ids', []):
        position = str(position)
        if not re.fullmatch(r'\d{10,16}', position):
            raise ValueError('Invalid public Qualcomm position identifier')
        url = 'https://careers.qualcomm.com/api/pcsx/position_details?position_id=' + position + '&domain=qualcomm.com&hl=en'
        try:
            content, final_url = read_public(url)
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                continue
            raise
        data = json.loads(content)
        if data.get('status') == 404:
            continue
        item = data.get('data') or {}
        if str(item.get('id')) != position or not item.get('jobDescription') or not item.get('name'):
            raise ValueError('Public Qualcomm job response could not be verified')
        if item.get('isPosted') is False:
            continue
        posted = datetime.fromtimestamp(item['postedTs'], timezone.utc).isoformat() if item.get('postedTs') else None
        jobs.append(Job(source=source['name'], source_kind='qualcomm_positions', external_id=position,
                        title=clean_text(item['name']), company='Qualcomm',
                        location=clean_text('; '.join(item.get('locations') or [item.get('location', '')])),
                        description=clean_text(item['jobDescription']),
                        apply_url='https://careers.qualcomm.com/careers/job/' + position,
                        posted_at=posted, work_mode=clean_text(item.get('workLocationOption')),
                        company_type='mnc', company_size='enterprise'))
    return jobs
