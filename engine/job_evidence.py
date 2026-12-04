from __future__ import annotations

import math
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser

from engine.company_feeds import clean_text, contains_term


COMPANY_HEADING = re.compile(r'about\b|company overview|business environment|who we are|our (?:company|mission|culture)|benefits|what we offer|equal (?:employment|opportunity)|diversity', re.I)
ROLE_HEADING = re.compile(r'job description|responsibilit|qualification|requirement|what (?:you|will|would)|your (?:role|impact)|skills|experience|education', re.I)
MARKERS = re.compile(r'(?<!\w)(About\s+(?:the role|this role|us|the company|the team|(?-i:[A-Z][\w.]*))|Who we are|Company Description|Company Overview|Business Environment|Equal (?:Employment|Opportunity)[\w ]{0,24}|What we offer|Benefits|Job Description|Roles (?:and|&) Responsibilities|Responsibilities|What would you do\??|What you(?:’|\x27)ll (?:be doing|do|bring)|What you bring|Who you are|Required Qualifications|Preferred Qualifications|Preferred Skills|Nice to have|Good [Tt]o [Hh]ave|Minimum Qualifications|Qualifications|Requirements|Mandatory(?:/requires)? Skills|Must Have Skills|Required Skills|Educational Qualification)\s*[:\-]?', re.I)


def section_kind(heading):
    if re.match(r'about (?:the|this) role', heading, re.I):
        return 'role'
    if heading.lower().startswith('company description') or COMPANY_HEADING.search(heading):
        return 'company'
    if any(term in heading.lower() for term in ('preferred', 'nice to have', 'good to have')):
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
        next_heading = marker.group(1)
        if section_kind(heading) == 'preferred' and next_heading.lower() == 'educational qualification':
            next_heading = 'Preferred Educational Qualification'
        heading, start = next_heading, marker.end()
    if text[start:].strip():
        result.append(dict(heading=heading, kind=section_kind(heading), text=text[start:].strip()))
    return result


def role_sections(job):
    sections = job.get('source_description_sections') or (job.get('description_sections') if not job.get('assessment_fingerprint') else None) or description_sections(job.get('description', ''))
    result = [dict(heading=clean_text(section.get('heading') or 'Role details'),
                 kind=section.get('kind') or section_kind(section.get('heading', '')),
                 text=clean_text(section.get('text'))) for section in sections if isinstance(section, dict) and section.get('text')]
    generic = [section for section in result if section['heading'].casefold() == 'role details' and section['kind'] == 'role']
    if generic:
        original = description_sections(job.get('description', ''))
        for section in generic:
            literal = re.compile(r'(?<!\w)'+re.escape(section['text'])+r'(?!\w)',re.I)
            contexts = {(part['heading'], part['kind']) for part in original
                        if part['heading'].casefold() != 'role details' and literal.search(part['text'])}
            if len(contexts) == 1:
                section['heading'], section['kind'] = next(iter(contexts))
    if job.get('source_kind') == 'smartrecruiters':
        trailer = re.search(r'(?<![\d.])(\d+(?:\.\d+)?\s*(?:(?:[-–—]|to)\s*\d+(?:\.\d+)?)?\s*\+?\s*(?:years?|yrs?)\b)(?:\s+(?:of\s+)?experience)?\.?\s*Experience level\s*:', job.get('description', ''), re.I)
        if trailer:
            result.append(dict(heading='Listing experience metadata', kind='role', text=trailer.group(1)))
    return result


def evidence(field, value, excerpt, job, origin='role_text'):
    return dict(field=field, value=value, excerpt=excerpt[:300], source_url=job.get('apply_url', ''), origin=origin)


def employment_evidence(job, sections):
    patterns = {
        'internship': r'\bintern(?:ship)?s?\b',
        'apprenticeship': r'\bapprentice(?:ship)?s?\b',
        'part_time': r'\bpart[- ]?time\b',
        'contract': r'\bcontract(?:or|ual)?\b|\bfixed[- ]term\b',
        'temporary': r'\btemp(?:orary)?\b|\bseasonal\b',
        'freelance': r'\bfreelanc(?:e|er|ing)\b|\bconsultancy basis\b',
        'volunteer': r'\bvolunteer(?:ing)?\b|\bunpaid\b',
        'training_only': r'\btraineeship\b|\btraining[- ]only\b',
    }
    observations = []
    raw = job.get('employment_type') or ''
    if isinstance(raw, (list, tuple)):
        raw = ' / '.join(value for value in raw if isinstance(value, str))
    raw = raw if isinstance(raw, str) else ''
    normal = re.sub(r'([a-z])([A-Z])', r'\1 \2', raw).replace('_', ' ')
    sources = [(normal, 'listing_field'), (job['title'], 'title')]
    for section in sections:
        if section['kind'] == 'company':
            continue
        for match in re.finditer(r'(?:employment|job|position|engagement|contract)\s*(?:type|basis)\s*[:=\-]\s*([^.;\n]{1,90})|(?:this|the|it)\s+(?:role|position|opportunity|job)?\s*is\s+(?:a\s+)?([^.;\n]{1,90})', section['text'], re.I):
            clause = match.group(1) or match.group(2)
            status = re.match(r'(?:(?:a|an|paid|unpaid|\d+[- ]months?|six[- ]months?|three[- ]months?)\s+)*(?:full[- ]?time|part[- ]?time|permanent|regular|temporary|fixed[- ]term|internship|apprenticeship|freelance|contract(?:ual)?|volunteer|traineeship)(?:\s+(?:contract|internship|apprenticeship))?', clause, re.I)
            if status:
                sources.append((status.group(), 'role_text'))
        for match in re.finditer(r'\b(?:full[- ]time|part[- ]time|temporary|fixed[- ]term|internship|apprenticeship|freelance|contract)\s+(?:job|role|position|opportunity|employment|basis)\b', section['text'], re.I):
            prefix = section['text'][max(0, match.start()-50):match.start()]
            if re.search(r'\b(?:previous|prior|past|completed|experience|not|no)\b', prefix, re.I):
                continue
            sources.append((match.group(), 'role_text'))
    for text, origin in sources:
        for kind, pattern in patterns.items():
            if re.search(pattern, text, re.I):
                observations.append(evidence('employment_type', kind, text, job, origin))
        if re.search(r'\bfull[- ]?time\b|\bpermanent\b|\bregular\b', text, re.I):
            observations.append(evidence('employment_type', 'full_time', text, job, origin))
    non_full = next((item for item in observations if item['value'] != 'full_time'), None)
    if non_full:
        return non_full['value'], observations
    return ('full_time' if observations else 'unknown'), observations


def skill_evidence(job, sections, skills):
    result = []
    parts = [(job['title'], 'role_title')] + [(section['text'], section['kind']) for section in sections if section['kind'] != 'company']
    for skill in skills:
        for part, requirement in parts:
            match = re.search(r'(?<!\w)' + re.escape(skill.strip()) + r'(?!\w)', part, re.I)
            if match:
                if skill.lower() == 'rag' and not re.search(r'retrieval|augment|generat|llm|language model|vector|embedding|langchain|agentic|genai|\bai\b', job['title'] + ' ' + part, re.I):
                    continue
                if skill.lower() in ('lora', 'qlora') and re.search(r'\blora\s*(?:wan|wireless|radio)|\blorawan\b', part, re.I) and not re.search(r'fine[- ]?tun|low[- ]?rank|language model|\bllm\b', part, re.I):
                    continue
                position = match.start()
                fact = evidence('skill', skill, part[max(0, position-65):position+140], job, 'role_title' if requirement == 'role_title' else 'role_text')
                fact['requirement'] = requirement
                result.append(fact)
                break
    return result


def experience_evidence(job, sections):
    found = []
    pattern = re.compile(r'(?<!\d)(?<!\d\.)(\d+(?:\.\d+)?)\s*(?:(?:[-–—]|to)\s*\d+(?:\.\d+)?)?\s*\+?\s*(?:years?|yrs?)(?:\(s\))?(?!\w)', re.I)
    for section in sections:
        if section['kind'] in ('company', 'preferred'):
            continue
        for clause in re.split(r'(?<=[.!?;])\s+|\n|,\s*|\s+(?:and|but)\s+(?=\d+(?:\.\d+)?\s*\+?\s*(?:years?|yrs?)\b)', section['text'], flags=re.I):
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
    text = ' '.join(section['text'] for section in sections if section['kind'] not in ('company', 'preferred'))
    if not found:
        match = re.search(r'(?:number of years|experience)\s*:\s*fresher|fresh graduates are encouraged to apply|freshers.{0,85}(?:can apply|encouraged to apply|welcome)', text, re.I)
        if match:
            found.append(evidence('experience', 0.0, match.group(), job))
    values = [item['value'] for item in found]
    bachelor_path = r'(?:bachelor|b\.?tech)[^.;]{0,160}\byears?\b'
    master_path = r'(?:master|m\.?tech)[^.;]{0,160}\byears?\b'
    alternative = bool(len(set(values)) > 1 and re.search(bachelor_path + r'[^.;]{0,50}\bor\b\s*' + master_path + '|' + master_path + r'[^.;]{0,50}\bor\b\s*' + bachelor_path, text, re.I))
    return (min(values) if alternative else max(values, default=None)), found, alternative


def qualification_evidence(job, sections, graduation_year):
    facts, warnings, reasons = [], [], []
    required = []
    for section in sections:
        if section['kind'] == 'company':
            continue
        text = section['text']
        match = re.search(r'bachelor|b\.?\s*tech|\bb\.?e\.?\b|degree|master|\bm\.?\s*tech\b|\bms\b|\bph\.?d\b|electronics|\bece\b', text, re.I)
        if match:
            fact = evidence('degree', None, text[max(0, match.start()-35):match.end()+150], job)
            fact['requirement'] = 'preferred' if section['kind'] == 'preferred' or re.search(r'preferred|nice to have', text, re.I) else 'required_or_unspecified'
            facts.append(fact)
        if section['kind'] != 'preferred':
            required.append(section)
    required_text = ' '.join(section['text'] for section in required)
    bachelor = bool(re.search(r'bachelor|b\.?\s*tech|\bb\.?e\.?\b|be/btech', required_text, re.I))
    postgraduate = re.search(r'\bmaster(?:[’\x27]s|s)?\s+(?:degree|of\b)|\bm\.?\s*tech\b|\bms\b|\bph\.?d\b', required_text, re.I)
    explicit_postgrad = any(section['heading'].lower() == 'educational qualification' and re.match(r'(?:ms|mtech|phd)\b', section['text'], re.I) and not re.search(r'preferred|nice to have', section['text'], re.I) for section in required)
    if explicit_postgrad and not bachelor:
        reasons.append('Postgraduate qualification specified; B.Tech alone not confirmed eligible')
    elif postgraduate:
        warnings.append('Postgraduate/alternative degree wording needs explicit review for B.Tech ECE compatibility')
    if re.search(r'computer science|computer engineering|\bcse\b', required_text, re.I) and not re.search(r'electronics|\bece\b|related (?:field|discipline)|equivalent', required_text, re.I):
        warnings.append('Degree compatibility with B.Tech ECE needs verification')
    if not facts:
        warnings.append('Degree eligibility not stated; review B.Tech ECE compatibility')
    for section in sections:
        if section['kind'] == 'company':
            continue
        pattern = r'(?:batch(?:es)?(?: of)?|graduat(?:ed|ing|ion)(?: year)?(?: in)?)\s*[:\-]?\s*(20\d{2}(?:\s*(?:[-–—]|to|,|/|and|or|&)\s*20\d{2})*)'
        for match in re.finditer(pattern, section['text'], re.I):
            years = set(re.findall(r'20\d{2}', match.group(1)))
            for interval in re.finditer(r'(20\d{2})\s*(?:[-–—]|to)\s*(20\d{2})', match.group(1), re.I):
                first, last = map(int, interval.groups())
                if 0 <= last-first <= 10:
                    years.update(str(year) for year in range(first, last+1))
            fact = evidence('graduation_year', sorted(years), match.group(), job)
            fact['requirement'] = section['kind']
            facts.append(fact)
            if str(graduation_year) not in years:
                warnings.append(f'Advertised graduation batch may not include {graduation_year}; verify eligibility')
    return facts, list(dict.fromkeys(warnings)), reasons


def workplace_evidence(job, sections):
    observations = []
    title_mode = re.search(r'(?:\(|\[|\s[-–]\s)(hybrid|remote|on[- ]?site)\s*[)\]]?$', job.get('title', ''), re.I)
    if title_mode:
        mode = title_mode.group(1).lower().replace('-', '').replace(' ', '')
        observations.append(evidence('work_mode', mode, title_mode.group(), job, 'role_title'))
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
            if number <= 0:
                return None
            return datetime.fromtimestamp(number / (1000 if number > 100000000000 else 1), timezone.utc)
        result = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if result.year < 1970:
            return None
        return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
