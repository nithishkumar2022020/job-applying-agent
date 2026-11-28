from __future__ import annotations

import math
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser

from engine.company_feeds import clean_text, contains_term


COMPANY_HEADING = re.compile(r'about\b|company overview|business environment|who we are|our (?:company|mission|culture)|benefits|what we offer|equal (?:employment|opportunity)|diversity', re.I)
ROLE_HEADING = re.compile(r'job description|responsibilit|qualification|requirement|what (?:you|will|would)|your (?:role|impact)|skills|experience|education', re.I)
MARKERS = re.compile(r'(?<!\w)(About\s+(?:the role|this role|us|the company|the team|(?-i:[A-Z][\w.]*))|Who we are|Company Description|Company Overview|Business Environment|Equal (?:Employment|Opportunity)[\w ]{0,24}|What we offer|Benefits|Job Description|Roles and Responsibilities|Responsibilities|What would you do\??|What you(?:’|\x27)ll (?:be doing|do|bring)|What you bring|Who you are|Required Qualifications|Preferred Qualifications|Minimum Qualifications|Qualifications|Requirements|Mandatory Skills|Required Skills|Educational Qualification)\s*[:\-]?', re.I)


def section_kind(heading):
    if re.match(r'about (?:the|this) role', heading, re.I):
        return 'role'
    if heading.lower().startswith('company description') or COMPANY_HEADING.search(heading):
        return 'company'
    if 'preferred' in heading.lower() or 'nice to have' in heading.lower():
        return 'preferred'
    return 'role'


class SectionParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections = []
        self.heading = 'Role details'
        self.parts = []
        self.heading_parts = None
        self.ignored = 0

    def flush(self):
        text = clean_text(' '.join(self.parts))
        if text:
            self.sections.append(dict(heading=self.heading, kind=section_kind(self.heading), text=text))
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.ignored += 1
        if re.fullmatch(r'h[1-6]', tag):
            self.flush()
            self.heading_parts = []
        if tag in ('p', 'li', 'br'):
            self.flush()

    def handle_data(self, data):
        if not self.ignored:
            (self.heading_parts if self.heading_parts is not None else self.parts).append(data)

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.ignored = max(0, self.ignored - 1)
        if re.fullmatch(r'h[1-6]', tag) and self.heading_parts is not None:
            self.heading = clean_text(' '.join(self.heading_parts))
            self.heading_parts = None
        if tag in ('p', 'li'):
            self.flush()


def description_sections(value):
    if not value:
        return []
    for marker in re.finditer(r'\[\s*\{', value):
        try:
            entries, length = json.JSONDecoder().raw_decode(value[marker.start():])
        except ValueError:
            continue
        if isinstance(entries, list) and entries and all(isinstance(entry, dict) and 'content' in entry and 'text' in entry for entry in entries):
            sections = description_sections(value[:marker.start()])
            for entry in entries:
                heading = clean_text(entry['text'])
                sections.extend(dict(part, heading=heading, kind=section_kind(heading)) for part in description_sections(entry['content']))
            return sections + description_sections(value[marker.start()+length:])
    if re.search(r'<(?:p|li|h[1-6])(?:\s|>)', value, re.I):
        parser = SectionParser()
        parser.feed(value)
        parser.flush()
        return [part for section in parser.sections for part in split_plain(section['text'], section['heading'])]
    return split_plain(clean_text(value), 'Role details')


def split_plain(text, heading):
    result, start = [], 0
    for marker in MARKERS.finditer(text):
        if marker.start() > start:
            result.append(dict(heading=heading, kind=section_kind(heading), text=text[start:marker.start()].strip()))
        heading, start = marker.group(1), marker.end()
    if text[start:].strip():
        result.append(dict(heading=heading, kind=section_kind(heading), text=text[start:].strip()))
    return result


def role_sections(job):
    sections = job.get('source_description_sections') or (job.get('description_sections') if not job.get('assessment_fingerprint') else None) or description_sections(job.get('description', ''))
    return [dict(heading=clean_text(section.get('heading') or 'Role details'),
                 kind=section.get('kind') or section_kind(section.get('heading', '')),
                 text=clean_text(section.get('text'))) for section in sections if isinstance(section, dict) and section.get('text')]


def evidence(field, value, excerpt, job, origin='role_text'):
    return dict(field=field, value=value, excerpt=excerpt[:300], source_url=job.get('apply_url', ''), origin=origin)


def skill_evidence(job, sections, skills):
    result = []
    parts = [job['title']] + [section['text'] for section in sections if section['kind'] != 'company']
    for skill in skills:
        for part in parts:
            if contains_term(part, skill):
                position = part.lower().find(skill.lower())
                result.append(evidence('skill', skill, part[max(0, position-65):position+140], job))
                break
    return result


def experience_evidence(job, sections):
    found = []
    pattern = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(?:(?:[-–—]|to)\s*\d+(?:\.\d+)?)?\s*\+?\s*(?:years?|yrs?)(?:\(s\))?(?!\w)', re.I)
    for section in sections:
        if section['kind'] in ('company', 'preferred'):
            continue
        for clause in re.split(r'(?<=[.!?;])\s+|\n', section['text']):
            for match in pattern.finditer(clause):
                before, after = clause[max(0, match.start()-70):match.start()].lower(), clause[match.end():match.end()+70].lower()
                if re.match(r'\s*(?:of\s+)?(?:(?:full[- ]?time|formal|school)\s+)?(?:education|schooling|bachelor|master|degree)', after):
                    continue
                if re.search(r'founded|our company|our business|over the past|last\s*$', before):
                    continue
                if re.search(r'preferred|nice.to.have|desirable', before[-40:]) and not re.search(r'required|minimum', before[-25:]):
                    continue
                if re.search(r'preferred|nice.to.have|desirable', after[:35]) and not re.search(r'required|minimum', after[:35]):
                    continue
                found.append(evidence('experience', float(match.group(1)), clause, job))
    text = ' '.join(section['text'] for section in sections if section['kind'] != 'company')
    if not found:
        match = re.search(r'(?:number of years|experience)\s*:\s*fresher|fresh graduates are encouraged to apply|freshers.{0,85}(?:can apply|encouraged to apply|welcome)', text, re.I)
        if match:
            found.append(evidence('experience', 0.0, match.group(), job))
    values = [item['value'] for item in found]
    alternative = bool(len(set(values)) > 1 and re.search(r'bachelor|b\.?tech', text, re.I) and re.search(r'master|m\.?tech', text, re.I) and re.search(r'\bor\b', text, re.I))
    return (min(values) if alternative else max(values, default=None)), found, alternative


def workplace_evidence(job, sections):
    observations = []
    raw = job.get('source_work_mode', job.get('work_mode', '')) or ''
    raw = raw.lower().replace('-', '').replace(' ', '')
    normalized = 'hybrid' if 'hybrid' in raw else 'remote' if 'remote' in raw else 'onsite' if raw in ('onsite', 'office') else None
    if normalized:
        origin = 'listing_field' if 'source_work_mode' in job or not job.get('assessment_fingerprint') else 'legacy_field'
        observations.append(evidence('work_mode', normalized, 'Listing work arrangement: ' + raw, job, origin))
    patterns = {'hybrid': r'this is a hybrid (?:role|position)|work(?:ing)? (?:mode|model|arrangement|type)\s*[:\-]\s*hybrid',
                'remote': r'this is a remote (?:role|position)|work(?:ing)? (?:mode|model|arrangement|type)\s*[:\-]\s*remote',
                'onsite': r'(?:role|position) is based in our office|work(?:ing)? (?:mode|model|arrangement|type)\s*[:\-]\s*on[- ]?site'}
    for section in sections:
        if section['kind'] == 'company':
            continue
        for mode, pattern in patterns.items():
            match = re.search(pattern, section['text'], re.I)
            if match:
                observations.append(evidence('work_mode', mode, match.group(), job))
    if not observations and re.search(r'\b(remote|work from home)\b', job.get('location', ''), re.I):
        observations.append(evidence('work_mode', 'remote', job['location'], job, 'listing_field'))
    modes = {item['value'] for item in observations}
    conflict = len(modes) > 1
    return ('unknown' if conflict else next(iter(modes), 'unknown')), observations, conflict


def annual_compensation(job):
    value = job.get('compensation') or {}
    if value:
        amount = value.get('minimum')
        applicable = value.get('scope') == 'listing' and value.get('location') == job.get('location')
        multiplier = {'annual': 1, 'yearly': 1, '1 YEAR': 1, 'monthly': 12, '1 MONTH': 12}.get(value.get('interval'))
        if applicable and value.get('currency') == 'INR' and multiplier and not isinstance(amount, bool) and isinstance(amount, (int, float)) and math.isfinite(amount) and amount >= 0:
            annual = amount * multiplier
            return annual, evidence('salary', annual, f'Published base lower bound: INR {amount:g} / {value["interval"]}; {value["location"]}', job, 'structured')
    salary = job.get('salary_text') or ''
    match = re.search(r'(?:INR|₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)\s*(lpa|lakhs?|lacs?)?', salary, re.I)
    if match and re.search(r'per annum|annual|year|lpa', salary, re.I) and not salary.lstrip().startswith(('{', '[')):
        amount = float(match.group(1).replace(',', '')) * (100000 if match.group(2) else 1)
        return amount, evidence('salary', amount, salary, job, 'listing_field')
    return None, None


def parse_date(value):
    if not value:
        return None
    try:
        if str(value).isdigit():
            number = int(value)
            return datetime.fromtimestamp(number / (1000 if number > 100000000000 else 1), timezone.utc)
        result = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
