from __future__ import annotations

import copy
import hashlib
import json
import re
import sqlite3
import time
import uuid
import os
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock
from urllib.parse import urlparse

from engine.company_feeds import CONNECTORS, FOREIGN_ONLY_LOCATION_RE, GLOBAL_REMOTE_LOCATION_RE, contains_term, result_for, SourceResult
from engine.geography import locate_cities
from engine.job_evidence import role_sections, skill_evidence, experience_evidence, workplace_evidence, employment_evidence, annual_compensation, evidence, parse_date, qualification_evidence
from engine.job_identity import scope_key, job_identity, decorate
from engine.events import EventLog
from engine.role_relevance import role_relevance, screening_title, ece_role, solution_duty, specialist_mismatch

CATEGORIES = ['product', 'mnc', 'fintech', 'private_equity', 'mid_size', 'public_sector', 'small', 'startup', 'unknown']
ASSESSMENT_VERSION = 22
PREFERRED_HUB_STATES = frozenset({'Telangana', 'Karnataka', 'Maharashtra', 'Tamil Nadu', 'Delhi', 'Haryana', 'Uttar Pradesh'})
DEFAULT_CANDIDATE_SKILLS = [
    'Python', 'TypeScript', 'JavaScript', 'React', 'Next.js', 'FastAPI', 'Node.js',
    'SQL', 'LLMs', 'LLM', 'RAG', 'PyTorch', 'ONNX Runtime', 'LangChain', 'MCP',
    'Agentic AI', 'Docker', 'AWS', 'Azure',
]
STATES = {
    'Delhi': ['delhi', 'new delhi'], 'Haryana': ['gurgaon', 'gurugram', 'haryana'],
    'Uttar Pradesh': ['noida', 'lucknow', 'uttar pradesh'], 'Chandigarh': ['chandigarh'],
    'Punjab': ['mohali', 'punjab'], 'Rajasthan': ['jaipur', 'rajasthan'],
    'Uttarakhand': ['dehradun', 'uttarakhand'], 'Himachal Pradesh': ['himachal', 'shimla'],
    'Karnataka': ['bangalore', 'bengaluru', 'karnataka'], 'Maharashtra': ['mumbai', 'pune', 'maharashtra'],
    'Tamil Nadu': ['chennai', 'coimbatore', 'tamil nadu'], 'Kerala': ['kochi', 'kerala', 'trivandrum'],
    'Gujarat': ['ahmedabad', 'gandhinagar', 'gujarat'], 'West Bengal': ['kolkata', 'west bengal'],
    'Madhya Pradesh': ['indore', 'bhopal', 'madhya pradesh'], 'Odisha': ['bhubaneswar', 'odisha'],
    'Telangana': ['hyderabad', 'secunderabad', 'telangana'],
    'Andhra Pradesh': ['andhra', 'visakhapatnam', 'vijayawada', 'tirupati'],
    'Bihar': ['patna', 'bihar'], 'Jharkhand': ['ranchi', 'jharkhand'],
    'Assam': ['guwahati', 'assam'], 'Goa': ['goa'], 'Chhattisgarh': ['raipur', 'chhattisgarh'],
    'Jammu and Kashmir': ['jammu', 'srinagar', 'kashmir'],
    'Arunachal Pradesh': ['arunachal', 'itanagar'], 'Manipur': ['manipur', 'imphal'],
    'Meghalaya': ['meghalaya', 'shillong'], 'Mizoram': ['mizoram', 'aizawl'],
    'Nagaland': ['nagaland', 'kohima'], 'Sikkim': ['sikkim', 'gangtok'],
    'Tripura': ['tripura', 'agartala'], 'Ladakh': ['ladakh', 'leh'],
    'Andaman and Nicobar Islands': ['andaman', 'port blair'],
    'Dadra and Nagar Haveli and Daman and Diu': ['dadra', 'nagar haveli', 'daman', 'diu'],
    'Lakshadweep': ['lakshadweep', 'kavaratti'], 'Puducherry': ['puducherry', 'pondicherry'],
}


def now():
    return datetime.now(timezone.utc).isoformat()


def assessment_fingerprint(profile):
    relevant = {key: profile.get(key, {}) for key in ('career_details', 'skills_and_experience', 'education')}
    relevant['assessment_version'] = ASSESSMENT_VERSION
    return hashlib.sha256(json.dumps(relevant, sort_keys=True).encode()).hexdigest()


def assess(job, profile):
    profile = profile or {}
    career = profile.get('career_details', {})
    raw_skills = profile.get('skills_and_experience', {}).get('skills')
    skills = raw_skills if isinstance(raw_skills, list) and raw_skills else DEFAULT_CANDIDATE_SKILLS
    title = screening_title(job['title'], job.get('company', '')).lower()
    role_job = dict(job, title=title)
    sections = role_sections(job)
    text = title + ' ' + ' '.join(section['text'] for section in sections if section['kind'] != 'company').lower()
    facts = skill_evidence(role_job, sections, skills)
    location = job.get('location', '').lower()
    states = [state for state, aliases in STATES.items() if any(re.search(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', location) for alias in aliases)]
    map_locations = locate_cities(job.get('location', ''), job.get('work_mode', ''))
    states = list(dict.fromkeys(states + [place['state'] for place in map_locations]))
    reasons, warnings = [], []
    mode, mode_facts, mode_conflict = workplace_evidence(job, sections)
    allowed_modes = [item.lower().replace('-', '').replace(' ', '') for item in career.get('preferred_work_types', ['Remote', 'Hybrid', 'Onsite'])]
    has_foreign_lock = bool(FOREIGN_ONLY_LOCATION_RE.search(location) and not re.search(r'\b(india|apac|global|worldwide|anywhere)\b', location, re.I))
    is_global_remote = bool((GLOBAL_REMOTE_LOCATION_RE.search(location) or mode == 'remote') and not has_foreign_lock and 'remote' in allowed_modes)
    if not states and not re.search(r'\bindia\b', location) and not is_global_remote:
        reasons.append('Indian job location not confirmed')
    excluded = career.get('excluded_states', [])
    excluded_locations = [state for state in states if state in excluded]
    allowed_locations = [state for state in states if state not in excluded]
    mixed_locations = bool(excluded_locations and allowed_locations)
    if excluded_locations and not allowed_locations:
        reasons.append('Excluded state is the only confirmed location in listing')
    elif mixed_locations:
        warnings.append('Mixed locations include excluded states: ' + ', '.join(excluded_locations) + '; an allowed-city option is not guaranteed. Review before applying')
    title_states = [state for state, aliases in STATES.items() if any(re.search(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', title) for alias in aliases)]
    location_conflict = bool(title_states and states and not set(title_states).intersection(states))
    if location_conflict:
        warnings.append('Conflicting title and listing locations; review the actual office/city before applying')
        facts.append(evidence('location', job.get('location', ''), job.get('location', ''), job, 'listing_field'))
        facts.append(evidence('location', title_states, title, job, 'role_title'))
    facts += mode_facts
    if mode_conflict:
        warnings.append('Conflicting employer work-arrangement statements; manual review required')
    if mode != 'unknown' and mode not in allowed_modes:
        reasons.append('Work arrangement does not match profile')
    if mode == 'unknown':
        warnings.append('Hybrid/on-site arrangement unconfirmed; not a confirmed office match')
    if re.search(r'\b(senior|sr\.?|staff|principal|lead|manager|director|architect|iii|iv|vice president|vp)\b|\b(?:engineer|developer|scientist|sde)\s*(?:level\s*)?[3-9]\b', title):
        reasons.append('Senior role is unsuitable for six months full-time experience')
    for section in sections:
        if section['kind'] in ('company', 'preferred'):
            continue
        senior_role = re.search(r'(?:^|\b(?:as (?:a|an|the)|seeking (?:a|an)|looking for (?:a|an)))\s*(?:highly capable\s+)?(?:full[- ]stack\s+)?(?:senior|lead|principal|staff)\s+(?:(?:software|embedded|application|systems?|development)\s+){0,3}(?:engineer|developer|architect)\b', section['text'], re.I)
        if senior_role:
            reason = 'Senior role is unsuitable for six months full-time experience'
            if reason not in reasons:
                reasons.append(reason)
            facts.append(evidence('seniority', 'senior', senior_role.group(), job))
            break
    matches = [item['value'] for item in facts if item['field'] == 'skill']
    role_keywords = career.get('role_keywords', ['generative ai', 'genai', 'machine learning', 'ai engineer', 'llm', 'artificial intelligence', 'rag', 'agentic ai'])
    ai_role = any(contains_term(title, role) for role in role_keywords)
    minimum, experience_facts, alternative = experience_evidence(job, sections)
    junior = minimum == 0 or bool(re.search(r'fresher|graduate|trainee|entry.level|junior|associate|new grad|\bintern\b', title))
    category = job.get('category', 'unknown')
    role_context = ' '.join(section['heading'] + ': ' + section['text'] for section in sections if section['kind'] != 'company')
    technical, stack_fit, role_exclusion = role_relevance(title, role_context, matches, ai_role)
    role_exclusion = role_exclusion or specialist_mismatch(title, sections, skills)
    explicit_max_years = career.get('maximum_required_years')
    max_years = explicit_max_years if isinstance(explicit_max_years, (int, float)) and not isinstance(explicit_max_years, bool) else career.get('stretch_years', 3)
    soft_ceiling_years = max(max_years, 4) if max_years >= 3 else max_years
    broader_fit = technical and category in ['mnc', 'product', 'fintech', 'private_equity'] and (
        junior or (minimum is not None and minimum <= max(1, max_years)) or (minimum is None and ece_role(title, role_context)))
    if role_exclusion:
        reasons.append(role_exclusion)
    if not technical or not (stack_fit or broader_fit):
        reasons.append('No GenAI/stack match or relevant graduate technical role')
    employment, employment_facts = employment_evidence(role_job, sections)
    facts += employment_facts
    if employment not in ('full_time', 'unknown'):
        reasons.append('Non-full-time or non-permanent opening: ' + employment.replace('_', ' '))
    elif employment == 'unknown':
        warnings.append('Full-time employment type unconfirmed; verify before applying')
    if 'diploma' in title and not matches:
        reasons.append('Diploma-only field-service track is not a verified B.Tech ECE/software match')
    if re.search(r'only candidates residing|must (?:currently )?(?:reside|be based|live) in|local candidates only', text):
        warnings.append('Employer states a local-residency condition; verify it against your current location')
    facts += experience_facts
    if alternative:
        warnings.append('Alternative degree/experience paths are stated; verify which path applies to B.Tech ECE')
    experience_profile = profile.get('skills_and_experience', {})
    full_time_months = experience_profile.get('full_time_months')
    experience = full_time_months / 12 if isinstance(full_time_months, (int, float)) and not isinstance(full_time_months, bool) and full_time_months >= 0 else experience_profile.get('total_years_experience', 0.5)
    exp_score_penalty = 0
    if minimum is None:
        warnings.append('Experience eligibility not confirmed')
        unclear_range = re.search(r'\b\d+\s*[-–]\s*\d+\b[^.!?]{0,240}\bExperience level\s*:', job.get('description', ''), re.I) if job.get('source_kind') == 'smartrecruiters' else None
        if unclear_range:
            warnings.append('Unlabelled numeric range in listing metadata; required experience needs manual review (units not confirmed)')
            facts.append(evidence('experience', None, unclear_range.group(), job, 'listing_metadata'))
    elif minimum > experience:
        if minimum > soft_ceiling_years:
            reasons.append(f'Requires {minimum:g}+ years; only {experience:g} full-time years verified')
        elif minimum > max_years:
            warnings.append(f'Soft stretch (2-4 yrs band): requires {minimum:g}+ years versus {experience:g} full-time; review fit before applying')
            exp_score_penalty = 15
        else:
            warnings.append(f'Stretch: requires {minimum:g} years versus {experience:g} full-time; internship not counted as full-time')
            exp_score_penalty = min(12, max(0, int((minimum - max(1, experience)) * 4)))
    annual_salary, salary_fact = annual_compensation(job)
    if salary_fact:
        facts.append(salary_fact)
    salary_exempt = category in career.get('salary_floor_exempt_categories', ['mnc', 'product'])
    if annual_salary is not None:
        if annual_salary < career.get('minimum_ctc_inr', 500000):
            if salary_exempt:
                warnings.append('Below the usual salary target; included under your MNC/product-company pay exception')
            else:
                reasons.append('Published salary lower bound below target for non-exempt employer')
    if annual_salary is None:
        warnings.append('Salary not disclosed or unparsed; included for review without assuming compensation')
    if category in ['small', 'startup', 'unknown']:
        warnings.append('Employer scale and better compensation require verification')
    if not any(section['kind'] != 'company' for section in sections):
        warnings.append('Job description missing; eligibility unconfirmed')
    degree_facts, degree_warnings, degree_reasons = qualification_evidence(job, sections, profile.get('education', {}).get('graduation_year', 2025))
    facts += degree_facts
    warnings += degree_warnings
    reasons += degree_reasons
    if re.search(r'\bsales\b', title):
        reasons.append('Sales role rather than the requested engineering/GenAI track')
    if urlparse(job.get('apply_url', '')).scheme not in ('http', 'https'):
        reasons.append('Valid application URL missing')
    if mode == 'remote':
        map_locations = []
    track = 'unmatched' if role_exclusion or not technical else 'genai_stack' if stack_fit else 'graduate_technical' if broader_fit else 'unmatched'
    inclusion = ('GenAI/backend stack evidence in the role title or role-specific skills; not proof of GenAI duties or eligibility' if track == 'genai_stack'
                 else 'Broader early-career software/ECE technical alternative; not a confirmed GenAI/backend match' if track == 'graduate_technical'
                 else role_exclusion or 'No verified requested-stack or early-career technical match')
    solution_fact = solution_duty(title, role_context) if track == 'genai_stack' else None
    if solution_fact:
        inclusion = 'Hands-on LLM prompt/agent or software implementation duties; review customer-facing deployment scope, not a guaranteed backend role'
        warnings.append('Customer-facing AI solutions role; verify prompt/deployment scope against preferred engineering work')
    facts.append(evidence('role_relevance', track, title + ': ' + (solution_fact.group() if solution_fact else role_context), job, 'role_title_and_text'))
    office_fit = minimum is not None and minimum <= experience and mode in ('onsite', 'hybrid') and not mode_conflict and not alternative and not mixed_locations and not location_conflict and not reasons and any(item['origin'] != 'legacy_field' for item in mode_facts)
    hub_bonus = 5 if (any(state in PREFERRED_HUB_STATES for state in states) or is_global_remote) else 0
    raw_score = (50 if ai_role else 0) + min(len(matches) * 5, 40) + (10 if junior else 0) + hub_bonus - exp_score_penalty
    return dict(assessment_version=ASSESSMENT_VERSION, states=states, allowed_location_states=allowed_locations, excluded_location_states=excluded_locations, mixed_locations=mixed_locations, work_mode=mode, map_locations=map_locations, matched_skills=matches, minimum_years=minimum,
                description_sections=sections, evidence=facts, match_track=track, inclusion_reason=inclusion, office_experience_confirmed=office_fit,
                annual_salary_inr=annual_salary, salary_floor_exempt=salary_exempt, employment_fit=employment,
                reasons=reasons, warnings=warnings, status='excluded' if reasons else 'review' if warnings else 'shortlisted',
                score=max(0, raw_score))


class DiscoveryStore:
    def __init__(self, path):
        self.path = str(path)
        self._cache_lock = Lock()
        self._generation = 0
        self._records_cache: dict[tuple, tuple[list[dict], dict[str, dict]]] = {}
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, source TEXT, data TEXT); CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, data TEXT);')

    def invalidate_cache(self):
        with self._cache_lock:
            self._generation += 1
            self._records_cache.clear()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=30)
        before_changes = connection.total_changes
        try:
            with connection:
                yield connection
        finally:
            mutated = connection.total_changes != before_changes
            connection.close()
            if mutated:
                self.invalidate_cache()

    def meta(self, key, value=None):
        with self.connect() as connection:
            if value is not None:
                connection.execute('INSERT OR REPLACE INTO meta VALUES (?, ?)', (key, json.dumps(value)))
                return value
            row = connection.execute('SELECT data FROM meta WHERE key=?', (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def _cache_token(self, fingerprint):
        mtime_ns = 0
        if self.path != ':memory:' and not self.path.startswith('file::memory:'):
            try:
                mtime_ns = Path(self.path).stat().st_mtime_ns
            except OSError:
                mtime_ns = 0
        with sqlite3.connect(self.path, timeout=30) as connection:
            row_count, max_rowid = connection.execute('SELECT COUNT(*), COALESCE(MAX(rowid), 0) FROM jobs').fetchone()
            src_row = connection.execute("SELECT COALESCE( data, '' ) FROM meta WHERE key='sources'").fetchone()
        src_digest = hashlib.md5((src_row[0] if src_row else '').encode('utf-8')).hexdigest()
        return (self._generation, mtime_ns, row_count, max_rowid, src_digest, fingerprint)

    def save_source(self, source, jobs, profile):
        checked = now()
        fingerprint = assessment_fingerprint(profile)
        result = result_for(source, jobs)
        result.reused_detail_count = 0
        scope = scope_key(source)
        with self.connect() as connection:
            for row in connection.execute('SELECT id,data FROM jobs WHERE source=?', (source['name'],)).fetchall():
                old = json.loads(row[1])
                if result.listings_complete and old.get('scope_key') == scope:
                    old.update(active=False, closure_reason='Absent from a complete scan of the same source scope', closed_at=checked)
                    connection.execute('UPDATE jobs SET data=? WHERE id=?', (json.dumps(old), row[0]))
            for item in result.jobs:
                job = asdict(item)
                job['id'] = hashlib.sha256((job['source'] + ':' + (job['external_id'] or job['apply_url'])).encode()).hexdigest()[:24]
                previous = connection.execute('SELECT data FROM jobs WHERE id=?', (job['id'],)).fetchone()
                old = json.loads(previous[0]) if previous else {}
                available = bool(job['description'])
                job['source_description_sections'] = job.get('description_sections', [])
                if not available and old.get('description'):
                    result.reused_detail_count += 1
                    for key in ('description', 'description_sections', 'source_description_sections', 'compensation', 'salary_text'):
                        job[key] = old.get(key, job.get(key))
                    job['details_status'] = 'cached'
                elif not available:
                    job['details_status'] = 'deferred'
                if not job.get('employment_type'):
                    job['employment_type'] = old.get('employment_type', '')
                job.update(category=source.get('category', 'unknown'), active=True, scope_key=scope,
                           coverage_scope=result.coverage_scope, source_work_mode=item.work_mode or old.get('source_work_mode', ''),
                           first_seen_at=old.get('first_seen_at') if old else checked, last_seen_at=checked,
                           last_checked=checked if available else old.get('last_checked'),
                           last_verified_at=checked if available else old.get('last_verified_at') or old.get('last_checked'))
                job['posted_at'] = job.get('posted_at') or old.get('posted_at')
                job.update(assess(job, profile))
                job['assessment_fingerprint'] = fingerprint
                connection.execute('INSERT OR REPLACE INTO jobs VALUES (?, ?, ?)', (job['id'], source['name'], json.dumps(job)))
        return checked

    def detail_context(self, source, profile):
        runtime = dict(source)
        career = (profile or {}).get('career_details', {})
        runtime['_excluded_states'] = list(career.get('excluded_states', []))
        if 'preferred_work_types' in career:
            runtime['_preferred_work_types'] = list(career.get('preferred_work_types', []))
        try:
            refresh_hours = max(0, min(168, float(source.get('detail_refresh_hours', 24))))
        except (ValueError, TypeError):
            refresh_hours = 24
        current = datetime.now(timezone.utc)
        recent = {}
        known_ids, known_urls, recent_urls = [], [], []
        from engine.job_identity import canonical_url
        with self.connect() as connection:
            rows = connection.execute('SELECT data FROM jobs WHERE source=?', (source['name'],)).fetchall()
        for row in rows:
            record = json.loads(row[0])
            checked = parse_date(record.get('last_checked'))
            if record.get('active') and record.get('description'):
                known_ids.append(str(record.get('external_id', '')))
                known_urls.append(canonical_url(record.get('apply_url', '')))
            if record.get('active') and record.get('description') and checked and 0 <= (current-checked).total_seconds() < refresh_hours * 3600:
                recent[str(record.get('external_id', ''))] = record.get('title', '')
                recent_urls.append(canonical_url(record.get('apply_url', '')))
        runtime['_recent_detail_titles'] = recent
        runtime['_known_detail_ids'] = known_ids
        runtime['_known_detail_urls'] = known_urls
        runtime['_recent_detail_urls'] = recent_urls
        return runtime

    def _build_records(self, profile=None, fingerprint=None):
        with self.connect() as connection:
            jobs = [json.loads(row[0]) for row in connection.execute('SELECT data FROM jobs')]
        changed = []
        now_utc = datetime.now(timezone.utc)
        for job in jobs:
            if job.get('source_kind') == 'greenhouse' and not job.get('source_updated_at'):
                job['source_updated_at'], job['posted_at'] = job.get('posted_at'), None
            if profile is not None and (job.get('assessment_fingerprint') != fingerprint or job.get('assessment_version') != ASSESSMENT_VERSION):
                job.update(assess(job, profile))
                job['assessment_fingerprint'] = fingerprint
                changed.append(job)
            expiry = parse_date(job.get('valid_through'))
            if expiry and expiry <= now_utc and job.get('active'):
                job.update(active=False, closure_reason='Advertised expiry has passed', closed_at=now())
                if job not in changed:
                    changed.append(job)
        if changed:
            with self.connect() as connection:
                connection.executemany('UPDATE jobs SET data=? WHERE id=?', [(json.dumps(job), job['id']) for job in changed])
        index, aliases = self.meta('canonical_index') or {}, self.meta('job_aliases') or {}
        previous_index, previous_aliases = dict(index), dict(aliases)
        groups = {}
        for job in jobs:
            groups.setdefault(job_identity(job), []).append(job)
        merged = []
        lookup: dict[str, dict] = {}
        checks = self.meta('sources') or {}
        for identity, group in groups.items():
            canonical = index.get(identity) or next((aliases[job['id']] for job in group if job['id'] in aliases), None) or min(job['id'] for job in group)
            index[identity] = canonical
            for job in group:
                aliases[job['id']] = canonical
            best = max(group, key=lambda job: (bool(job.get('active')), job.get('status') != 'excluded', bool(job.get('description')), job.get('details_status', 'available') == 'available', job.get('last_verified_at') or job.get('last_checked') or ''))
            item = dict(best)
            item.update(id=canonical, aliases=sorted({job['id'] for job in group}), active=any(job.get('active') for job in group),
                        origins=[dict(id=job['id'], source=job['source'], url=job.get('apply_url'), active=job.get('active'), last_seen_at=job.get('last_seen_at'),
                                      last_verified_at=job.get('last_verified_at') or job.get('last_checked')) for job in group])
            first_seen = [job.get('first_seen_at') for job in group if job.get('first_seen_at')]
            item['first_seen_at'] = min(first_seen) if len(first_seen) == len(group) else None
            locations = {json.dumps(location, sort_keys=True): location for job in group if job.get('active') for location in job.get('map_locations', [])}
            if locations:
                item['map_locations'] = list(locations.values())
                item['states'] = sorted({location['state'] for location in locations.values() if location.get('state')})
            active_group = [job for job in group if job.get('active')]
            item['evidence'] = list({json.dumps(fact, sort_keys=True): fact for job in active_group for fact in job.get('evidence', [])}.values())
            modes = {job['work_mode'] for job in active_group if job.get('work_mode') not in (None, '', 'unknown')}
            years = {job['minimum_years'] for job in active_group if job.get('minimum_years') is not None}
            if len(modes) > 1 or len(years) > 1:
                item['warnings'] = list(dict.fromkeys(item.get('warnings', []) + ['Conflicting source facts: review experience and work arrangement.']))
                item['office_experience_confirmed'] = False
                if len(modes) > 1:
                    item['work_mode'] = 'unknown'
                if item['status'] == 'shortlisted':
                    item['status'] = 'review'
            decorated = decorate(item, checks)
            merged.append(decorated)
            lookup[decorated['id']] = decorated
            for alias_id in decorated.get('aliases', []):
                lookup[alias_id] = decorated
        if index != previous_index:
            self.meta('canonical_index', index)
        if aliases != previous_aliases:
            self.meta('job_aliases', aliases)
        return merged, lookup

    def _cached_bundle(self, profile=None):
        fingerprint = assessment_fingerprint(profile) if profile is not None else None
        token = self._cache_token(fingerprint)
        with self._cache_lock:
            cached = self._records_cache.get(token)
            if cached is not None:
                # Verify no job expiry crossed now_utc while cached
                now_utc = datetime.now(timezone.utc)
                if not any(j.get('active') and (exp := parse_date(j.get('valid_through'))) and exp <= now_utc for j in cached[0]):
                    return cached
        merged, lookup = self._build_records(profile, fingerprint)
        fresh_token = self._cache_token(fingerprint)
        with self._cache_lock:
            if len(self._records_cache) >= 6:
                self._records_cache.clear()
            self._records_cache[fresh_token] = (merged, lookup)
        return merged, lookup

    def _records(self, profile=None):
        merged, _ = self._cached_bundle(profile)
        return copy.deepcopy(merged)

    def get_job(self, job_id, profile=None):
        _, lookup = self._cached_bundle(profile)
        found = lookup.get(job_id)
        return copy.deepcopy(found) if found is not None else None

    def snapshot(self, profile=None, include_excluded=False):
        jobs = self._records(profile)
        active = [job for job in jobs if job.get('active')]
        candidates = [job for job in active if job['status'] != 'excluded']
        result = active if include_excluded else candidates
        result.sort(key=lambda job: (job['status'] == 'excluded', CATEGORIES.index(job['category']) if job['category'] in CATEGORIES else 99, -job['score'], job['company'], job['title']))
        scan = self.meta('scan') or {}
        checks = self.meta('sources') or {}
        preferences = {}
        if profile:
            career = profile.get('career_details', {})
            education = profile.get('education', {})
            experience = profile.get('skills_and_experience', {})
            preferences = dict(excluded_states=career.get('excluded_states', []), preferred_work_types=career.get('preferred_work_types', ['Remote', 'Hybrid', 'Onsite']),
                               minimum_ctc_inr=career.get('minimum_ctc_inr'), full_time_months=experience.get('full_time_months'),
                               maximum_required_years=career.get('maximum_required_years', 3), salary_floor_exempt_categories=career.get('salary_floor_exempt_categories', ['mnc', 'product']),
                               notice_period_days=career.get('current_notice_period_days'), degree=education.get('degree'),
                               specialization=education.get('field_of_study'), graduation_year=education.get('graduation_year'),
                               skills=experience.get('skills', []))
        screening = dict(raw_listings=len(active), review_leads=len(candidates), source_failures=sum(check.get('status') == 'error' for check in checks.values()),
                         exclusions=[dict(label=label, count=sum(any(reason.startswith(prefix) for reason in job.get('reasons', [])) for job in active))
                                     for label, prefix in [('Location outside India or unconfirmed', 'Indian job location'), ('Excluded state', 'Excluded state'),
                                                           ('Remote or other excluded arrangement', 'Work arrangement'), ('Senior-level title', 'Senior role'),
                                                           ('Experience above profile limit', 'Requires '), ('No relevant technical/stack match', 'No GenAI/stack')]])
        return dict(jobs=result, scan=scan, screening=screening, history=self.meta('scan_history') or [], search_preferences=preferences, sources=checks, categories=CATEGORIES, states=list(STATES),
                    counts=dict(found=len(active), candidates=len(candidates), shortlisted=sum(job['status'] == 'shortlisted' for job in active),
                                review=sum(job['status'] == 'review' for job in active), excluded=len(active)-len(candidates)))


def scan_sources(base_dir, store, profile, stop=None, notify=None, source_config=None):
    stop = stop or Event()
    logs, run_id = EventLog(store), uuid.uuid4().hex[:12]
    sources = source_config if source_config is not None else json.loads((Path(base_dir) / 'config/discovery_sources.json').read_text())['sources']
    enabled = [source for source in sources if source.get('enabled')]
    deferred_sources = 0
    if os.environ.get('ROLEATLAS_BACKGROUND') == '1':
        checks = store.meta('sources') or {}
        ready = []
        for source in enabled:
            check = checks.get(source['name'], {})
            checked = parse_date(check.get('checked_at'))
            restricted = bool(re.search(r'403|robots|permission|certificate', check.get('error') or '', re.I))
            cooldown_hours = 168 if restricted else 6
            if check.get('status') == 'error' and checked and (datetime.now(timezone.utc)-checked).total_seconds() < cooldown_hours * 3600:
                deferred_sources += 1
                logs.write('Source deferred under failure/access cooldown; cached records retained', 'warning', 'discovery', source['name'], run_id)
            else:
                ready.append(source)
        enabled = ready
    enabled.sort(key=lambda source: CATEGORIES.index(source.get('category', 'unknown')) if source.get('category', 'unknown') in CATEGORIES else len(CATEGORIES))
    scan = dict(started_at=now(), status='running', completed=0, total=len(enabled), fetched=0, failed=0, deferred_sources=deferred_sources, worker_pid=os.getpid(), run_id=run_id)
    logs.write('Discovery run started; found listings are not automatically eligible matches', category='discovery', run_id=run_id, details=dict(total=len(enabled), deferred=deferred_sources))
    checks = store.meta('sources') or {}
    store.meta('scan', scan)
    store.meta('scan_stop', False)
    for source in enabled:
        if store.meta('scan_stop'):
            stop.set()
        if stop.is_set():
            break
        source_started = time.monotonic()
        scan.update(current_source=source['name'], source_started_at=now())
        store.meta('scan', scan)
        logs.write('Fetching employer listing feed', category='discovery', source=source['name'], run_id=run_id)
        try:
            runtime_source = store.detail_context(source, profile) if source['kind'] in ('smartrecruiters', 'openroles', 'official_embedded_jobs', 'employer_catalogue') else source
            jobs = result_for(source, CONNECTORS[source['kind']](runtime_source))
            observed_at = store.save_source(source, jobs, profile)
            scan['fetched'] += len(jobs)
            coverage = dict(scope=jobs.coverage_scope, scope_key=scope_key(source), listings_complete=jobs.listings_complete,
                            details_complete=jobs.details_complete, discovered=jobs.discovered_count, fetched_details=jobs.fetched_detail_count, deferred=jobs.deferred_count,
                            reused_details=jobs.reused_detail_count)
            partial = not jobs.listings_complete or not jobs.details_complete or bool(jobs.errors)
            checks[source['name']] = dict(status='partial' if partial else 'ok', fetched=len(jobs), checked_at=now(), category=source.get('category'),
                                          homepage=source.get('homepage'), coverage=coverage, last_observed_at=observed_at,
                                          error='; '.join(jobs.errors)[:1200] or (f'{jobs.deferred_count} detail checks deferred; {jobs.reused_detail_count} cached descriptions retained' if jobs.deferred_count else None))
            message = f"{source['name']}: saved {len(jobs)} listings; eligible/review jobs now visible."
            logs.write('Partial source coverage; metadata/cache retained. ' + (checks[source['name']].get('error') or '') if partial else 'Source fetched and saved; eligibility assessed separately',
                       'warning' if partial else 'success', 'discovery', source['name'], run_id,
                       dict(fetched=len(jobs), details=jobs.fetched_detail_count, deferred=jobs.deferred_count, count=jobs.reused_detail_count, duration_seconds=round(time.monotonic()-source_started, 2)))
        except Exception as error:
            scan['failed'] += 1
            checks[source['name']] = dict(status='error', error=str(error)[:600], checked_at=now(), category=source.get('category'), homepage=source.get('homepage'))
            message = f"{source['name']}: source failed ({error}); cached listings retained, not verified this scan."
            logs.write(message, 'error', 'discovery', source['name'], run_id, dict(duration_seconds=round(time.monotonic()-source_started, 2)))
        scan['completed'] += 1
        store.meta('sources', checks)
        store.meta('scan', scan)
        if notify:
            notify(message)
    scan.update(status='stopped' if stop.is_set() else 'complete', finished_at=now(), current_source=None, source_started_at=None)
    store.meta('scan', scan)
    history = store.meta('scan_history') or []
    entry = {key: value for key, value in scan.items() if key != 'worker_pid'}
    entry['scope'] = 'selected_feeds' if source_config is not None else 'all_enabled_feeds'
    history = [item for item in history if item.get('started_at') != entry['started_at']]
    store.meta('scan_history', (history + [entry])[-20:])
    snapshot = store.snapshot(profile)
    logs.write('Discovery stopped cooperatively' if stop.is_set() else 'Discovery run completed', 'warning' if stop.is_set() or scan['failed'] else 'success', 'discovery', run_id=run_id,
               details=dict(completed=scan['completed'], total=scan['total'], fetched=scan['fetched'], failed=scan['failed'], candidates=snapshot['counts']['candidates'], excluded=snapshot['counts']['excluded']))
    snapshot['scan'] = {key: value for key, value in snapshot['scan'].items() if key != 'worker_pid'}
    registry_path = Path(base_dir) / 'config/discovery_sources.json'
    snapshot['registry'] = json.loads(registry_path.read_text())['sources'] if registry_path.exists() else sources
    destination = Path(base_dir) / 'web/data/jobs.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding='utf-8')
    temporary.replace(destination)
    from engine.employers import export_employers
    if (Path(base_dir) / 'config/employers.json').exists():
        export_employers(base_dir, store)
    push_enabled = os.environ.get('ROLEATLAS_PUSH_RESUMEMAKER', '').strip().lower() in ('1', 'true', 'yes')
    if push_enabled:
        try:
            from engine.resumemaker_bridge import DEFAULT_RESUMEMAKER_URL, push_jobs_to_resumemaker
            target_url = os.environ.get('RESUMEMAKER_SIDECAR_URL', DEFAULT_RESUMEMAKER_URL)
            bridge_report = push_jobs_to_resumemaker(store, profile=profile, target_url=target_url, snapshot=snapshot)
            logs.write('Synced candidate jobs with ResumeMaker sidecar', 'info', 'bridge', run_id=run_id, details=bridge_report)
        except Exception as error:
            logs.write(f'ResumeMaker bridge sync skipped: {type(error).__name__}', 'warning', 'bridge', run_id=run_id)
    return snapshot
