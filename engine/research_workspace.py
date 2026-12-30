"""Durable, caller-driven research state; never executes searches or verification."""

import json
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlsplit

from engine.discovery import STATES, assessment_fingerprint
from engine.job_identity import canonical_url


RESULT_STATUSES = frozenset({'verified_review', 'excluded', 'needs_review', 'access_blocked', 'duplicate', 'closed'})
RUN_STATUSES = frozenset({'awaiting_search', 'awaiting_verification', 'round_complete', 'completed'})
QUERY_STATUSES = frozenset({'pending', 'complete', 'failed', 'deferred'})
ROLES = ('Generative AI Engineer', 'AI Engineer', 'Machine Learning Engineer',
         'Python Backend Engineer', 'Graduate Software Engineer')
SKILLS = ('Python', 'RAG', 'FastAPI', 'LangChain', 'PyTorch', 'LLM', 'Agentic AI',
          'Docker', 'AWS', 'MCP', 'LoRA', 'vLLM')
SECRET = re.compile(r'(?i)\b(?:bearer\s+\S+|sk-[\w-]{12,}|(?:api[_-]?key|password|secret|token)\s*[:=]\s*\S+)')


def _text(value, limit=1000):
    if not isinstance(value, str) or len(value) > limit or SECRET.search(value):
        raise ValueError('Invalid or sensitive text')
    return value.strip()


def _url(value):
    value = _text(value, 2048)
    parts = urlsplit(value)
    if parts.scheme.lower() not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
        raise ValueError('Public HTTP(S) URL required')
    if any(re.search(r'token|secret|password|api.?key|signature|email', key, re.I)
           for key, unused in parse_qsl(parts.query)):
        raise ValueError('Sensitive URL parameters')
    return canonical_url(value)


def _queries(profile, round_number, candidates):
    career = profile.get('career_details', {})
    selected = career.get('target_roles', ROLES)
    roles = [role for role in ROLES if role.lower() in [str(item).lower() for item in selected]] or list(ROLES)
    selected = profile.get('skills_and_experience', {}).get('skills', [])
    skills = [skill for skill in SKILLS if skill.lower() in [str(item).lower() for item in selected]]
    places = {'india': 'India', 'remote': 'Remote', 'anywhere': 'Remote', 'apac': 'APAC'}
    for state, aliases in STATES.items():
        places[state.lower()] = state
        places.update({alias: alias.title() for alias in aliases})
    locations = career.get('preferred_locations') or ['India']
    if not isinstance(locations, list) or len(locations) > 12 or any(str(location).lower() not in places for location in locations):
        raise ValueError('Unsupported preferred location; refusing to broaden it')
    geography = 'India (' + ' OR '.join('"' + places[str(place).lower()] + '"' for place in locations) + ')'
    if [str(place).lower() for place in locations] == ['india']:
        geography = 'India (Noida OR Gurugram OR Delhi OR Chandigarh OR Jaipur)'
    constraints = ''
    reasons = ' '.join((candidate.get('result') or {}).get('reason', '').lower()
                       for candidate in candidates if candidate['status'] != 'verified_review')
    if re.search(r'senior|years|experience', reasons):
        constraints += ' ("entry level" OR fresher OR "0-1 years") -"senior engineer" -"staff engineer"'
    if re.search(r'support|service desk|sales', reasons):
        constraints += ' -"technical support engineer" -"customer support" -"service desk" -"sales executive"'
    if re.search(r'no(?: confirmed)?[ _-]?india|non.?india|not in india|location not confirmed|outside india|overseas|india.*unconfirmed', reasons):
        constraints += ' "India" "job location"'
    offset = round_number - 1
    blocked = any(candidate['status'] == 'access_blocked' for candidate in candidates)
    sources = ('', '(site:boards.greenhouse.io OR site:jobs.lever.co)',
               '(site:jobs.ashbyhq.com OR site:jobs.smartrecruiters.com)')
    source = sources[offset]
    if blocked and offset:
        source = ('site:linkedin.com/jobs' if offset == 1 else 'site:indeed.com/viewjob')
    witch_source = '(site:tcs.com OR site:infosys.com OR site:careers.wipro.com OR site:hcltech.com OR site:careers.techmahindra.com)'
    product_source = '(site:accenture.com OR site:careers.qualcomm.com OR site:amazon.jobs)'
    tracks = [
        roles[offset % len(roles)] + ' (GenAI OR LLM OR RAG) (' + ' OR '.join(skills[:4] or ['GenAI', 'RAG']) + ')',
        ('Python (backend OR API OR FastAPI) (engineer OR developer)',
         'Python (REST OR microservices) (junior OR associate)',
         'Python (Django OR FastAPI) (software OR platform) engineer')[offset],
        ('(TCS OR Infosys OR Wipro OR HCL OR "Tech Mahindra") (graduate OR fresher) engineer',
         '(Infosys OR Wipro OR TCS) systems engineer fresher',
         '(HCL OR "Tech Mahindra") software engineer trainee')[offset],
        ('(Accenture OR Qualcomm OR Amazon) (associate OR graduate) software engineer',
         '(Accenture OR Qualcomm OR Amazon) (early career OR junior) software developer',
         '(Accenture OR Qualcomm OR Amazon) (engineer associate OR SDE) Python')[offset],
    ]
    sources = [source, source, source if blocked else witch_source, source if blocked else product_source]
    return [' '.join((track, geography if index == 0 else 'India', constraints, sources[index])).strip()
            for index, track in enumerate(tracks)]


class ResearchWorkspace:
    def __init__(self, store):
        self.store = store
        with store.connect() as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS research_runs '
                               '(sequence INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL, data TEXT NOT NULL)')

    def _load(self, connection, run_id):
        row = connection.execute('SELECT data FROM research_runs WHERE id=?', (run_id,)).fetchone()
        if not row:
            raise ValueError('Unknown research run')
        return json.loads(row[0])

    def _save(self, connection, run):
        counts = {status: sum(candidate['status'] == status for candidate in run['candidates'])
                  for status in ('pending', 'verified_review', 'excluded', 'needs_review', 'access_blocked', 'duplicate', 'closed')}
        counts.update(candidates=len(run['candidates']), queries=len(run['queries']),
                      queries_complete=sum(query['status'] == 'complete' for query in run['queries']))
        counts['queries_pending'] = sum(query['status'] == 'pending' for query in run['queries'])
        counts['queries_failed'] = sum(query['status'] == 'failed' for query in run['queries'])
        counts['queries_deferred'] = sum(query['status'] == 'deferred' for query in run['queries'])
        run['updated_at'] = datetime.now(timezone.utc).isoformat()
        run['counts'] = counts
        run['status'] = ('awaiting_search' if counts['queries_pending'] else
                         'awaiting_verification' if counts['pending'] else
                         'completed' if run['round'] == 3 else 'round_complete')
        connection.execute('UPDATE research_runs SET data=? WHERE id=?', (json.dumps(run), run['id']))
        return run

    def create_run(self, profile):
        queries = _queries(profile, 1, [])
        run = dict(id=str(uuid.uuid4()), status='awaiting_search', created_at=datetime.now(timezone.utc).isoformat(),
                   profile_fingerprint=assessment_fingerprint(profile), queries=[], candidates=[], **{'round': 1})
        run['queries'] = [dict(id=str(uuid.uuid4()), query=query, status='pending', **{'round': 1}) for query in queries]
        with self.store.connect() as connection:
            connection.execute('INSERT INTO research_runs(id,data) VALUES (?,?)', (run['id'], '{}'))
            return self._save(connection, run)

    def get_run(self, run_id):
        with self.store.connect() as connection:
            return self._load(connection, run_id)

    def latest_run(self):
        with self.store.connect() as connection:
            row = connection.execute('SELECT data FROM research_runs ORDER BY sequence DESC LIMIT 1').fetchone()
            return json.loads(row[0]) if row else None

    def coverage_queue(self):
        with self.store.connect() as connection:
            rows = connection.execute('SELECT data FROM research_runs ORDER BY sequence DESC LIMIT 50').fetchall()
        seen, queue = set(), []
        for row in rows:
            run = json.loads(row[0])
            for candidate in run['candidates']:
                if candidate['status'] == 'pending' or candidate['url'] in seen:
                    continue
                seen.add(candidate['url'])
                if candidate['status'] in ('needs_review', 'access_blocked'):
                    queue.append(dict(company=candidate['company'], title=candidate['title'], url=candidate['url'],
                                      reason=(candidate.get('result') or {}).get('reason', ''), run_id=run['id']))
        return queue[:40]

    def set_execution(self, run_id, **values):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = self._load(connection, run_id)
            run.setdefault('execution', {}).update(values)
            return self._save(connection, run)

    def query_state(self, run_id, query_id, status, **metadata):
        if status not in QUERY_STATUSES:
            raise ValueError('Invalid query state')
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = self._load(connection, run_id)
            query = next((query for query in run['queries'] if query['id'] == query_id), None)
            if query is None:
                raise ValueError('Query does not belong to run')
            query.update(status=status, **metadata)
            return self._save(connection, run)

    def complete_query(self, run_id, query_id):
        """Record caller-confirmed execution, including a search with zero results."""
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = self._load(connection, run_id)
            query = next((item for item in run['queries'] if item['id'] == query_id), None)
            if query is None:
                raise ValueError('Query does not belong to run')
            if query['status'] == 'complete':
                return run
            query['status'] = 'complete'
            return self._save(connection, run)

    def import_results(self, run_id, items):
        if not isinstance(items, list) or len(items) > 30:
            raise ValueError('Expected at most 30 results')
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = self._load(connection, run_id)
            if not items:
                return run
            queries = {query['id']: query for query in run['queries']}
            known = {candidate['url']: candidate for candidate in run['candidates']}
            for item in items:
                if not isinstance(item, dict) or set(item) - {'query_id', 'url', 'title', 'company', 'employer_id', 'discovery_note'}:
                    raise ValueError('Invalid imported result fields')
                query_id = item.get('query_id')
                if not isinstance(query_id, str) or query_id not in queries:
                    raise ValueError('Query does not belong to run')
                values = {key: _text(item.get(key, ''), 1000) for key in ('title', 'company', 'employer_id', 'discovery_note')}
                if not values['title'] or not values['company']:
                    raise ValueError('Title and company required')
                url = _url(item.get('url'))
                candidate = known.get(url)
                if candidate is None:
                    if len(run['candidates']) >= 30:
                        raise ValueError('Candidate budget exhausted')
                    candidate = dict(id=str(uuid.uuid4()), url=url, query_ids=[], status='pending', result=None, **values)
                    run['candidates'].append(candidate)
                    known[url] = candidate
                if query_id not in candidate['query_ids']:
                    candidate['query_ids'].append(query_id)
                queries[query_id]['status'] = 'complete'
            return self._save(connection, run)

    def record_result(self, run_id, candidate_id, result):
        allowed = {'status', 'reason', 'evidence', 'job_id', 'profile_fingerprint'}
        if (not isinstance(result, dict) or set(result) - allowed or
                not isinstance(result.get('status'), str) or result['status'] not in RESULT_STATUSES):
            raise ValueError('Invalid verifier result')
        clean = dict(status=result['status'], reason=_text(result.get('reason')), evidence=[])
        evidence = result.get('evidence')
        if not isinstance(evidence, list) or len(evidence) > 30:
            raise ValueError('Expected at most 30 evidence entries')
        for entry in evidence:
            if isinstance(entry, str):
                clean['evidence'].append(_text(entry, 2000))
            elif isinstance(entry, dict) and set(entry) <= {'field', 'value', 'excerpt', 'url', 'source_url', 'origin', 'section', 'text'}:
                cleaned = {}
                for key, value in entry.items():
                    if key == 'value' and (value is None or type(value) in (int, float, bool)):
                        if isinstance(value, float) and not (-1e15 < value < 1e15):
                            raise ValueError('Invalid numeric evidence')
                        cleaned[key] = value
                    else:
                        cleaned[key] = _url(value) if key in ('url', 'source_url') else _text(value, 2000)
                clean['evidence'].append(cleaned)
            else:
                raise ValueError('Invalid evidence schema')
        for key in ('job_id', 'profile_fingerprint'):
            if key in result:
                clean[key] = _text(result[key], 200)
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = self._load(connection, run_id)
            if clean.get('profile_fingerprint', run['profile_fingerprint']) != run['profile_fingerprint']:
                raise ValueError('Profile fingerprint mismatch')
            candidate = next((item for item in run['candidates'] if item['id'] == candidate_id), None)
            if candidate is None:
                raise ValueError('Candidate does not belong to run')
            candidate.update(status=clean['status'], result=clean)
            return self._save(connection, run)

    def next_round(self, run_id, profile):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = self._load(connection, run_id)
            if assessment_fingerprint(profile) != run['profile_fingerprint']:
                raise ValueError('Profile changed; create a new run to preserve preferences')
            if run['round'] >= 3 or len(run['queries']) >= 12:
                raise ValueError('Research round/query budget exhausted')
            if any(query['status'] == 'pending' for query in run['queries']):
                raise ValueError('Complete all pending queries before starting another round')
            if any(candidate['status'] == 'pending' for candidate in run['candidates']):
                raise ValueError('Verify all pending candidates before starting another round')
            run['round'] += 1
            existing = {query['query'] for query in run['queries']}
            queries = [query for query in _queries(profile, run['round'], run['candidates']) if query not in existing]
            run['queries'].extend(dict(id=str(uuid.uuid4()), query=query, status='pending', **{'round': run['round']})
                                  for query in queries[:12 - len(run['queries'])])
            return self._save(connection, run)
