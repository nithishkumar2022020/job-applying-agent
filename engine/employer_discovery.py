from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path
from dataclasses import dataclass
from threading import Event
from urllib.parse import urljoin, urlparse, parse_qsl, urlencode, urlunparse

from engine.company_feeds import USER_AGENT
from engine.employers import export_employers, source_identity
from engine.events import EventLog

INSPECTION_VERSION = 4


@dataclass(frozen=True)
class NativeBoard:
    ats: str
    token: str
    found: str

    def __str__(self):
        return self.ats + ':' + self.token


def parse_board_url(url):
    from openroles.discover import parse
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.username or parsed.password:
        return None
    if parsed.hostname in ('careers.smartrecruiters.com', 'jobs.smartrecruiters.com'):
        match = re.match(r'^/([A-Za-z0-9][A-Za-z0-9_.-]*)(?:/|$)', parsed.path)
        if match:
            return NativeBoard('smartrecruiters', match.group(1), 'named')
    if parsed.hostname == 'api.smartrecruiters.com':
        match = re.match(r'^/v1/companies/([A-Za-z0-9][A-Za-z0-9_.-]*)/postings(?:/|$)', parsed.path)
        if match:
            return NativeBoard('smartrecruiters', match.group(1), 'named')
    return parse(url)


def research_url(url):
    parsed = urlparse(url)
    query = urlencode([(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                       if not key.lower().startswith('utm_') and key.lower() != 'hslang'])
    return urlunparse(parsed._replace(query=query, fragment=''))


class CareerLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        href = attrs.get('href', '')
        if tag == 'a' and re.search(r'career|join.us|work.with.us|openings|vacanc|positions|/jobs(?:/|$|\?)', href, re.I):
            self.links.append(href)


def public_html(url):
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Only public HTTPS employer pages are supported')
    robots_url = f'https://{parsed.netloc}/robots.txt'
    request = urllib.request.Request(robots_url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            rules = response.read(500000).decode('utf-8', errors='replace')
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(rules.splitlines())
        if not parser.can_fetch(USER_AGENT, url):
            raise ValueError('Employer robots.txt does not allow this page')
        delay = parser.crawl_delay(USER_AGENT) or parser.crawl_delay('*') or 0
        if delay > 10:
            raise ValueError('Employer crawl delay exceeds this bounded research pass; check manually')
        if delay:
            time.sleep(delay)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise ValueError(f'robots.txt permission unconfirmed (HTTP {error.code})') from error
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'text/html'})
    with urllib.request.urlopen(request, timeout=15) as response:
        if 'html' not in response.headers.get('Content-Type', '').lower():
            raise ValueError('Employer page is not HTML')
        return response.read(2000000).decode('utf-8', errors='replace'), response.url


def inspect_employer(employer):
    from openroles.models import Board
    from dataclasses import replace
    from datetime import datetime, timezone
    checked_at = datetime.now(timezone.utc).isoformat()
    urls = [research_url(employer.get('career_url') or employer['homepage'])]
    found, notes, attempts, positions = [], [], [], []
    career_url = employer.get('career_url')
    for page_index in range(6):
        if page_index >= len(urls):
            break
        url = urls[page_index]
        try:
            named = parse_board_url(url)
            linked = [named] if named and named.found == 'named' and named.ats != 'careersite' else []
            found.extend(linked)
            if linked:
                career_url = url
                break
            text, final_url = public_html(url)
            attempts.append(dict(url=url, final_url=final_url, status='read', scope='public HTML and linked ATS identifiers'))
            for match in re.finditer(r'(?:https?:)?//[^\s\"\'<>\)\\]+', text.replace('\\/', '/')):
                link = match.group()
                board = parse_board_url('https:' + link if link.startswith('//') else link)
                if board:
                    found.append(replace(board, found='linked'))
            if re.search(r'"@type"\s*:\s*"JobPosting"', text):
                from openroles.providers import careersite
                postings = careersite.postings(text)
                if len(postings) > 1:
                    found.append(Board('careersite', final_url, 'linked'))
                elif len(postings) == 1:
                    positions.append(dict(url=final_url, title=str(postings[0].get('title') or '')[:200], coverage_scope='position_watchlist'))
                    if not found:
                        career_url = final_url
                        break
            if found:
                career_url = final_url
                break
            parser = CareerLinks()
            parser.feed(text)
            ranked = sorted(parser.links, key=lambda href: (not bool(re.search(r'search|openings|vacanc|positions|/jobs', href, re.I)),
                            not bool(re.search(r'india|(?:[/=?&_-])in(?:[/&#?_-]|$)', href, re.I)),
                            bool(re.search(r'life|culture|benefits|policy', href, re.I))))
            for href in ranked:
                target = research_url(urljoin(final_url, href))
                parsed = urlparse(target)
                origin_host = urlparse(final_url).hostname or ''
                host = parsed.hostname or ''
                if parsed.scheme == 'https' and (host == origin_host or host.endswith('.' + origin_host.removeprefix('www.')) or 'career' in host or 'jobs' in host):
                    if target not in urls:
                        urls.append(target)
        except Exception as error:
            notes.append(str(error)[:300])
            attempts.append(dict(url=url, status='unavailable', error=str(error)[:300]))
    unique = {str(board): board for board in found}
    return dict(checked_at=checked_at, career_url=career_url, inspection_version=INSPECTION_VERSION,
                verification_status='linked_board' if unique else 'position_page_observed' if positions else 'manual_check_required',
                verification_note='Official page links a supported public ATS; a job scan is still required.' if unique else 'A single structured position was observed, not a reusable employer feed; eligibility and wider coverage remain manual.' if positions else '; '.join(notes) or 'No supported public feed was found in this bounded pass. This is not evidence of no jobs.',
                boards=[dict(ats=board.ats, token=board.token, found=board.found) for board in unique.values()], attempted_pages=attempts,
                position_pages=positions, access_notes=notes, remaining_manual_gap=not bool(unique))


def expand_coverage(base_dir, store, stop=None, limit=100, notify=None, employer_ids=None, activate=True):
    base_dir = Path(base_dir)
    logs = EventLog(store)
    stop = stop or Event()
    employers = json.loads((base_dir / 'config/employers.json').read_text())['employers']
    verification = store.meta('employer_verification') or {}
    if employer_ids:
        employers = [item for item in employers if item['id'] in employer_ids]
    else:
        employers = [item for item in employers if item['id'] not in verification]
    employers.sort(key=lambda item: (item['priority_tier'], item['name']))
    employers = employers[:max(1, min(limit, 700))]
    progress = dict(status='running', total=len(employers), completed=0, boards_found=0, current='', worker_pid=os.getpid())
    store.meta('coverage_progress', progress)
    store.meta('coverage_stop', False)
    logs.write('Employer career-page research started; a linked board is not a verified vacancy', category='research', details=dict(total=len(employers)))
    source_path = base_dir / 'config/discovery_sources.json'
    registry = json.loads(source_path.read_text())
    signatures = {source_identity(item) for item in registry['sources']}
    with ThreadPoolExecutor(max_workers=2) as executor:
        pending = {}
        queue = iter(employers)
        def submit_next():
            if store.meta('coverage_stop'):
                stop.set()
            if stop.is_set():
                return
            employer = next(queue, None)
            if employer:
                previous_url = verification.get(employer['id'], {}).get('career_url')
                if not employer.get('career_url') and previous_url:
                    employer = dict(employer, career_url=previous_url)
                logs.write('Inspecting official career pages', category='research', source=employer['name'])
                pending[executor.submit(inspect_employer, employer)] = employer
        submit_next()
        submit_next()
        while pending:
            completed = next(as_completed(pending))
            employer = pending.pop(completed)
            try:
                result = completed.result()
            except Exception as error:
                result = dict(verification_status='error', verification_note=str(error)[:300], boards=[])
            verification[employer['id']] = result
            logs.write(result.get('verification_note') or 'Employer inspection finished',
                       'error' if result.get('verification_status') == 'error' else 'warning' if result.get('access_notes') else 'info',
                       'research', employer['name'], details=dict(status=result.get('verification_status'), count=len(result.get('boards', []))))
            for board in result.get('boards', []):
                kind = board['ats'] if board['ats'] in ('greenhouse', 'lever', 'ashby', 'smartrecruiters') else 'openroles'
                target = board['token'] if kind != 'openroles' else f"{board['ats']}:{board['token']}"
                signature_source = {'kind': kind, 'target' if kind == 'openroles' else 'slug': target}
                signature = source_identity(signature_source)
                if signature in signatures:
                    continue
                source = dict(name=f"{employer['name']} · {board['ats']} careers [{board['token']}]", company=employer['name'], category=employer['category'],
                              kind=kind, enabled=activate, activation_status='linked' if activate else 'pending_retrieval', homepage=result.get('career_url') or employer['homepage'],
                              employer_id=employer['id'], company_type=employer['category'], company_size='unknown',
                              detail_limit=25, max_jobs=100, queries=['generative ai', 'python', 'graduate', 'trainee', 'software engineer', 'data'],
                              note='Public board linked from the employer page. India eligibility and current vacancies are assessed separately.')
                source['target' if kind == 'openroles' else 'slug'] = target
                registry['sources'].append(source)
                signatures.add(signature)
                progress['boards_found'] += 1
            progress.update(completed=progress['completed']+1, current=employer['name'])
            store.meta('employer_verification', verification)
            store.meta('coverage_progress', progress)
            if notify:
                notify(f"Coverage: {employer['name']} — {result.get('verification_status')}")
            temporary = source_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(registry, ensure_ascii=False, indent=2))
            temporary.replace(source_path)
            if progress['completed'] % 10 == 0:
                export_employers(base_dir, store)
            submit_next()
    progress['status'] = 'stopped' if stop.is_set() else 'complete'
    logs.write('Employer research ' + progress['status'], 'warning' if stop.is_set() else 'success', 'research', details=dict(completed=progress['completed'], total=progress['total'], count=progress['boards_found']))
    store.meta('coverage_progress', progress)
    export_employers(base_dir, store)
    return progress
