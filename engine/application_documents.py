"""Private, evidence-bound resume and cover-letter drafts. No model or submission calls."""
import hashlib
import io
import json
import os
import re
import uuid
import time
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

from engine.events import EventLog
from engine.job_evidence import role_sections
from engine.job_identity import canonical_url
from engine.profile_records import validate_history
from engine.resume_source import preserved_resume
from engine.latex_documents import order_resume_bullets, render_cover_letter, render_resume
from engine.document_archive import archive_draft

KINDS = {'name', 'contact', 'education', 'experience', 'internship', 'project', 'skill', 'note'}
VARIANTS = ('resume', 'cover_letter')
RESUME_ORDER_VERSION = 1
SKILLS = ('Python', 'FastAPI', 'RAG', 'LangChain', 'LLM', 'Java', 'JavaScript', 'TypeScript', 'SQL',
          'AWS', 'Docker', 'React', 'Node.js', 'Git', 'Kubernetes', 'PyTorch', 'TensorFlow', 'C++',
          'C#', 'Go', 'Rust', 'PostgreSQL', 'MongoDB', 'Redis', 'Azure', 'GCP')


def skill_alignment(sections, facts, vocabulary):
    """Return bounded keyword evidence, with explicit requirement strength, not expertise."""
    result = []
    seen = set()
    for skill in vocabulary:
        if not isinstance(skill, str) or not skill.strip() or skill.casefold() in seen:
            continue
        seen.add(skill.casefold())
        pattern = r'(?<!\w)'+re.escape(skill)+r'(?!\w)'
        mentions = []
        for section in sections:
            if section['kind'] == 'company':
                continue
            for clause in re.split(r'(?<=[.!?;])\s+|\n', section['text']):
                if not re.search(pattern, clause, re.I):
                    continue
                heading = section['heading']
                if re.search(r'not required|not mandatory|optional|preferred|nice[- ]to[- ]have|a plus|desirable', clause, re.I):
                    strength = 'preferred'
                elif section['kind'] == 'preferred' or re.search(r'preferred|nice[- ]to[- ]have', heading, re.I):
                    strength = 'preferred'
                elif re.search(r'required|requirements|minimum|mandatory|must[- ]have', heading, re.I) or re.search(r'\b(must|required|mandatory|need to)\b', clause, re.I):
                    strength = 'required'
                else:
                    strength = 'mentioned'
                mentions.append(dict(requirement=strength, role_excerpt=heading+': '+clause))
        if not mentions:
            continue
        supporting, limited = [], []
        for fact in facts:
            if fact['kind'] not in ('skill', 'experience', 'internship', 'project'):
                continue
            for clause in re.split(r'(?<=[.!?;])\s+|\n', fact['text']):
                match = re.search(pattern, clause, re.I)
                if not match:
                    continue
                if re.search(r'\b(no|not|without|never|lack|lacking)\b', clause, re.I):
                    continue
                supporting.append(fact['id'])
                if re.search(r'\b(exposure|learning|familiar|basic|beginner|introductory|limited)\b', clause, re.I):
                    limited.append(fact['id'])
        primary = min(mentions, key=lambda item: ('required', 'preferred', 'mentioned').index(item['requirement']))
        result.append(dict(skill=skill, status='partial' if supporting and set(supporting) <= set(limited) else 'supported' if supporting else 'missing',
                           fact_ids=list(dict.fromkeys(supporting)), **primary, mentions=mentions))
        if len(result) >= 100:
            break
    return result


def letter_statement(fact):
    """Add a first-person subject only to a small allowlist of supplied past-tense verbs."""
    value = fact['text'].strip()
    if re.match(r'^(Built|Developed|Created|Implemented|Designed|Tested|Maintained|Evaluated|Completed|Worked|Contributed)\b', value):
        value = 'I '+value[0].lower()+value[1:]
    elif fact['kind'] == 'education' and fact['source'].get('key') == 'education':
        value = 'My education: '+value
    elif fact['source'].get('key') == 'experience.months':
        value = 'I have '+value
    elif fact['source'].get('key') == 'internship.months':
        value = 'I have '+value[0].lower()+value[1:]
    return value if value.endswith(('.', '!', '?')) else value+'.'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def profile_digest(profile):
    keys=['personal','socials','education','skills_and_experience']
    if 'application_history' in profile:keys.append('application_history')
    return digest({key: profile.get(key, {}) for key in keys})


def text(value, maximum=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or '\x00' in value:
        raise ValueError('Document text is empty, invalid or too long')
    return value.strip()


class ApplicationDocuments:
    def __init__(self, base, store, profile):
        self.base, self.store, self.profile = Path(base), store, profile
        self.root = Path(store.path).parent / 'documents'
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS document_inventory (revision INTEGER PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS document_drafts (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS document_application_bindings (id TEXT PRIMARY KEY, data TEXT NOT NULL);
            ''')

    def inventory(self):
        with self.store.connect() as connection:
            row = connection.execute('SELECT data FROM document_inventory ORDER BY revision DESC LIMIT 1').fetchone()
        return json.loads(row[0]) if row else dict(revision=0, facts=[], sources=[], profile_hash=None)

    def _inventory_save(self, inventory, revision):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            actual = connection.execute('SELECT COALESCE(MAX(revision),0) FROM document_inventory').fetchone()[0]
            if actual != revision:
                raise ValueError('Inventory changed; reload before saving')
            inventory['revision'] = actual + 1
            connection.execute('INSERT INTO document_inventory VALUES (?,?)', (inventory['revision'], json.dumps(inventory)))
        return inventory

    def seed(self, revision):
        inventory, profile = self.inventory(), self.profile()
        if inventory['revision'] != revision:
            raise ValueError('Inventory changed; reload before seeding')
        proposed = []
        personal, education, experience = (profile.get(key, {}) for key in ('personal', 'education', 'skills_and_experience'))
        def add(key, kind, label, value):
            if value is None or value == '':
                return
            proposed.append(dict(id=hashlib.sha256(key.encode()).hexdigest()[:24], kind=kind, label=label,
                                 text=str(value), confirmed=False, source=dict(kind='profile', key=key, excerpt=str(value))))
        add('personal.full_name', 'name', 'Full name', personal.get('full_name'))
        for key in ('email', 'phone', 'city', 'country'):
            add('personal.'+key, 'contact', key.title(), personal.get(key))
        for key in ('linkedin', 'github', 'portfolio'):
            add('socials.'+key, 'contact', key.title(), profile.get('socials', {}).get(key))
        degree = ', '.join(str(education[key]) for key in ('degree', 'field_of_study', 'institution', 'graduation_year') if education.get(key))
        add('education', 'education', 'Education', degree)
        if experience.get('full_time_months') is not None:
            add('experience.months', 'experience', 'Full-time experience', str(experience['full_time_months'])+' months of full-time experience')
        if experience.get('internship_months_minimum') is not None:
            add('internship.months', 'internship', 'Internship experience', 'At least '+str(experience['internship_months_minimum'])+' months of internship experience, separate from full-time employment')
        for skill in experience.get('skills', [])[:60]:
            add('skill.'+str(skill), 'skill', 'Skill', skill)
        history=validate_history(profile.get('application_history',{}))
        for record in history['employment']:
            if not record['confirmed']:continue
            internship=record.get('employment_type')=='internship'
            value=record['title']+' at '+record['company']
            if record.get('employment_type'):value+=' ('+record['employment_type'].replace('_',' ')+')'
            dates=' – '.join(item for item in (record.get('start_month'),record.get('end_month') or ('present' if record.get('current') else None)) if item)
            if dates:value+=' · '+dates
            if record.get('description'):value+='. '+record['description']
            add('history.employment.'+record['id'],'internship' if internship else 'experience','Confirmed work history',value)
        for record in history['education']:
            if record['confirmed']:
                value=', '.join(record[key] for key in ('degree','field_of_study','institution') if record.get(key))
                dates=' - '.join(record[key] for key in ('start_month','end_month') if record.get(key))
                add('history.education.'+record['id'],'education','Confirmed education history',value+(' · '+dates if dates else ''))
        existing = {fact['id']: fact for fact in inventory['facts']}
        for fact in proposed:
            old = existing.get(fact['id'])
            if old and old['source'].get('excerpt') == fact['source']['excerpt']:
                fact = old
            existing[fact['id']] = fact
        current_profile_ids = {fact['id'] for fact in proposed}
        inventory['facts'] = [fact for fact in existing.values() if fact['source']['kind'] != 'profile' or fact['id'] in current_profile_ids]
        inventory['profile_hash'] = profile_digest(profile)
        return self._inventory_save(inventory, revision)

    def add_fact(self, revision, kind, label, value):
        if kind not in KINDS or kind in ('name', 'contact'):
            raise ValueError('Use profile import for name/contact; choose a supported evidence category')
        inventory = self.inventory()
        if len(inventory['facts']) >= 180:
            raise ValueError('Inventory fact budget reached')
        value, label = text(value), text(label, 160)
        inventory['facts'].append(dict(id=str(uuid.uuid4()), kind=kind, label=label, text=value, confirmed=False,
                                       source=dict(kind='candidate_provided', excerpt=value)))
        return self._inventory_save(inventory, revision)

    def confirm(self, revision, ids):
        inventory = self.inventory()
        if not isinstance(ids, list) or len(ids) > 180 or not all(isinstance(identifier, str) for identifier in ids):
            raise ValueError('Invalid fact selection')
        if not set(ids) <= {fact['id'] for fact in inventory['facts'] if not fact.get('superseded')}:
            raise ValueError('Unknown or superseded fact ID')
        for fact in inventory['facts']:
            fact['confirmed'] = fact['id'] in ids
        return self._inventory_save(inventory, revision)

    def edit_fact(self, revision, fact_id, kind, label, value):
        inventory = self.inventory()
        fact = next((fact for fact in inventory['facts'] if fact['id'] == fact_id), None)
        if not fact or fact.get('superseded'):
            raise ValueError('Unknown or superseded fact; edit a current source fact')
        if kind not in KINDS or (kind != fact['kind'] and ({kind, fact['kind']} & {'name', 'contact'})):
            raise ValueError('Choose a supported category; name/contact categories cannot be changed')
        label, value = text(label, 160), text(value)
        fact.update(kind=kind, label=label, text=value, confirmed=False,
                    edited=True, edit_note='Candidate correction; original source excerpt retained unchanged')
        return self._inventory_save(inventory, revision)

    def private_file(self, content, suffix):
        identifier = hashlib.sha256(content).hexdigest()
        path = self.root / (identifier + suffix)
        if not path.exists():
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, 'wb') as output:
                output.write(content)
        elif path.read_bytes() != content:
            raise ValueError('Private artifact integrity check failed')
        return identifier

    def import_original(self, revision):
        inventory = self.inventory()
        path = self.base / 'resumes/resume.pdf'
        if not path.exists() or path.stat().st_size > 4_000_000:
            raise ValueError('Original resume is missing or exceeds 4 MB; keep it at resumes/resume.pdf')
        with path.open('rb') as original:
            content = original.read(4_000_001)
        if len(content) > 4_000_000:
            raise ValueError('Original resume exceeds 4 MB')
        if not content.startswith(b'%PDF-'):
            raise ValueError('Original file is not a PDF')
        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted or not 1 <= len(reader.pages) <= 10:
                raise ValueError
            pages = [page.extract_text() or '' for page in reader.pages]
            if sum(len(page) for page in pages) > 100000:
                raise ValueError
        except Exception:
            raise ValueError('Original PDF could not be safely extracted; encrypted/scanned files need manual entry') from None
        if not any(page.strip() for page in pages):
            raise ValueError('Original PDF has no extractable text; use manual facts, no guessing or remote OCR')
        source_id = self.private_file(content, '.original.pdf')
        for fact in inventory['facts']:
            if fact['source']['kind'] == 'original_resume':
                fact['superseded'] = fact['source']['id'] != source_id
                if fact['superseded']:
                    fact['confirmed'] = False
        if not any(source['id'] == source_id for source in inventory['sources']):
            source = dict(id=source_id, kind='original_resume', pages=pages, warnings=[])
            inventory['sources'].append(source)
            headings = {'professional experience': 'experience', 'work experience': 'experience', 'experience': 'experience',
                        'internships': 'internship', 'internship experience': 'internship', 'projects': 'project',
                        'education': 'education', 'skills': 'skill', 'technical skills': 'skill'}
            label, kind = 'Unclassified original resume text', 'note'
            for page_number, page in enumerate(pages, 1):
                parts = []
                def proposed():
                    value = '\n'.join(parts).strip()
                    if value and len(value) <= 2000 and len(inventory['facts']) < 180:
                        inventory['facts'].append(dict(id=str(uuid.uuid4()), kind=kind, label=label, text=value, confirmed=False,
                                                      source=dict(kind='original_resume', id=source_id, page=page_number, excerpt=value)))
                    elif value:
                        source['warnings'].append('Some extracted text was not proposed as facts because the inventory/text limit was reached. Review the full extracted pages or add concise manual facts.')
                for line in page.splitlines():
                    normalized = re.sub(r'[^a-z ]', '', line.lower()).strip()
                    if normalized in headings:
                        proposed()
                        kind, label, parts = headings[normalized], line.strip(), []
                    else:
                        if sum(len(part)+1 for part in parts)+len(line) > 1900:
                            proposed()
                            parts = []
                        parts.append(line)
                proposed()
        return self._inventory_save(inventory, revision)

    def _job(self, job_id):
        job = self.store.get_job(job_id, self.profile())
        if not job or not job.get('active') or job.get('status') == 'excluded':
            raise ValueError('Choose an active non-excluded job; tailoring cannot override discovery requirements')
        sections = role_sections(job)
        role = '\n'.join(section['heading']+': '+section['text'] for section in sections if section['kind'] != 'company')
        if len(role.strip()) < 80:
            raise ValueError('Verified role details are insufficient for meaningful tailoring')
        identity = dict(id=job['id'], title=job['title'], company=job['company'], url=canonical_url(job['apply_url']),
                        role=role, location=job['location'], employment_type=job.get('employment_type'), warnings=job.get('warnings', []))
        if job.get('source_error') or job.get('coverage_warning') or job.get('freshness', {}).get('status') != 'verified':
            identity['warnings'] = [*identity['warnings'], 'Cached or partially verified employer details; check the live listing before applying']
        return job, identity, digest(identity)

    def create(self, job_id, revision):
        inventory = self.inventory()
        if inventory['revision'] != revision or inventory['profile_hash'] != profile_digest(self.profile()):
            raise ValueError('Inventory/profile changed; import and confirm current profile facts first')
        facts = [fact for fact in inventory['facts'] if fact['confirmed']]
        names = [fact for fact in facts if fact['kind'] == 'name']
        if len(names) != 1 or not any(fact['kind'] in ('experience', 'internship', 'project', 'education') for fact in facts):
            raise ValueError('Confirm your name and at least one education/work/project fact before drafting')
        job, identity, job_hash = self._job(job_id)
        vocabulary_skills = [*SKILLS, *self.profile().get('skills_and_experience', {}).get('skills', []),
                             *(fact['text'] for fact in facts if fact['kind'] == 'skill' and len(fact['text']) <= 60)]
        alignment = skill_alignment(role_sections(job), facts, vocabulary_skills)
        vocabulary = set(re.findall(r'[a-z][a-z0-9+#.]{2,}', identity['role'].lower()))
        def rank(fact):
            return -len(vocabulary.intersection(re.findall(r'[a-z][a-z0-9+#.]{2,}', fact['text'].lower())))
        selected = []
        sections = []
        profile=self.profile();education=profile.get('education',{})
        def comparable(value,key):
            normalized=re.sub(r'[^a-z0-9]','',str(value or '').casefold().replace('&','and'))
            if key=='degree' and normalized in ('btech','bacheloroftechnology'):return 'btech'
            if key=='field_of_study' and normalized in ('ece','electronicsandcommunicationengineering'):return 'ece'
            return normalized
        history_keys={fact.get('source',{}).get('key') for fact in facts}
        duplicate_education=any(record['confirmed'] and 'history.education.'+record['id'] in history_keys
            and all(education.get(key) and record.get(key) and comparable(education[key],key)==comparable(record[key],key) for key in ('institution','degree','field_of_study'))
            and education.get('graduation_year') and str(education['graduation_year'])==record.get('end_month','')[:4]
            for record in validate_history(profile.get('application_history',{}))['education'])
        duplicates={fact['id'] for fact in facts if duplicate_education and fact.get('source',{}).get('kind')=='profile' and fact['source'].get('key')=='education' and not fact.get('edited') and fact['text']==fact['source'].get('excerpt')}
        for kind, heading, maximum in [('experience', 'Professional experience', 5), ('internship', 'Internship experience', 4),
                                        ('project', 'Projects', 5), ('education', 'Education', 3), ('skill', 'Skills', 18), ('note', 'Additional verified details', 2)]:
            chosen = sorted([fact for fact in facts if fact['kind'] == kind and fact['id'] not in duplicates], key=rank)[:maximum]
            selected.extend(chosen)
            if chosen:
                entries = [dict(heading='' if fact['label'].lower() in (heading.lower(), 'full-time experience', 'internship experience', 'confirmed work history', 'confirmed education history') else fact['label'], subtitle='', bullets=[fact['text']]) for fact in chosen]
                if kind == 'skill':
                    entries = [dict(heading='', subtitle='', bullets=[', '.join(fact['text'] for fact in chosen)])]
                sections.append(dict(heading=heading, entries=entries))
        contact = [fact['text'] for fact in facts if fact['kind'] == 'contact']
        name = names[0]['text']
        resume = dict(name=name, contact=contact, sections=sections)
        relevant = sorted([fact for fact in selected if fact['kind'] in ('experience', 'internship', 'project', 'education')], key=rank)[:2]
        paragraphs = ['Dear Hiring Team,', 'I am applying for the '+identity['title']+' position at '+identity['company']+'.',
                      *[letter_statement(fact) for fact in relevant]]
        paragraphs += ['I would welcome the opportunity to discuss how this background relates to the role.', 'Thank you for your consideration.', 'Sincerely,', name]
        letter = dict(name=name, contact=contact, sections=[dict(heading='Application for '+identity['title'], entries=[dict(heading='', subtitle='', bullets=paragraphs)])])
        from engine.document_pdf import render_document
        preserved = preserved_resume(self.base, Path(self.store.path).parent)
        artifacts = {}
        archive_variants = {}
        for variant, document in [('resume', resume), ('cover_letter', letter)]:
            source = None
            if preserved:
                content, source = (preserved[0], preserved[2]) if variant == 'resume' else render_cover_letter(document, preserved[2])
                if variant == 'resume' and preserved[3].get('compile_resume') is True:
                    ordered_source, reordered_groups = order_resume_bullets(preserved[2], alignment)
                    content, source = render_resume(ordered_source)
            else:
                content = render_document(document, variant)
            identifier = self.private_file(content, '.pdf')
            stem = re.sub(r'[^A-Za-z0-9_-]+', '_', identity['company']+'_'+identity['title'])[:80].strip('_') or 'application'
            artifacts[variant] = dict(sha256=identifier, filename=stem+'_'+variant+'.pdf', bytes=len(content), pages=len(PdfReader(io.BytesIO(content)).pages))
            if source is not None:
                artifacts[variant]['source_sha256'] = self.private_file(source, '.tex')
                archive_variants[variant] = dict(pdf=content, tex=source, filename=artifacts[variant]['filename'])
        omitted = [fact for fact in facts if fact not in selected and fact['kind'] not in ('name', 'contact')]
        warnings = list(identity['warnings'])
        pending = sum(not fact['confirmed'] and not fact.get('superseded') for fact in inventory['facts'])
        if pending:
            warnings.append(str(pending)+' current inventory facts remain unconfirmed and are not included; this pair may not represent your complete background.')
        if omitted:
            warnings.append(str(len(omitted))+' confirmed facts were omitted by duplicate-summary checks or section limits. Review every omission before approving; no included statement was shortened.')
        work = [fact for fact in selected if fact['kind'] in ('experience', 'internship')]
        if not work or all(fact['source'].get('key') in ('experience.months', 'internship.months') for fact in work):
            warnings.append('Work history is incomplete: no detailed employer/title/date entries were supplied. Duration totals are not a substitute for employment history; add and confirm accurate details manually.')
        else:
            warnings.append('Work history completeness is not verified. Check that employer, title, start/end dates and internship versus full-time status are accurate in every selected entry.')
        warnings.extend(warning for source in inventory['sources'] for warning in source.get('warnings', []))
        draft = dict(id=str(uuid.uuid4()), revision=1, created_at=datetime.now(timezone.utc).isoformat(), status='draft', engine='deterministic-v1', inventory_revision=revision,
                     profile_hash=inventory['profile_hash'], job=identity, job_hash=job_hash, artifacts=artifacts,
                     included_fact_ids=[fact['id'] for fact in selected], omitted_fact_ids=[fact['id'] for fact in omitted],
                     omitted_facts=[dict(id=fact['id'], label=fact['label'], text=fact['text'], source=fact['source'], reason='Duplicate education summary represented by confirmed dated history' if fact['id'] in duplicates else 'Section relevance/count limit') for fact in omitted],
                     letter_fact_ids=[fact['id'] for fact in relevant],
                     letter_omitted_fact_ids=[fact['id'] for fact in facts if fact not in relevant and fact['kind'] not in ('name', 'contact')],
                     evidence=[dict(id=fact['id'], label=fact['label'], text=fact['text'], source=fact['source'], edited=bool(fact.get('edited'))) for fact in selected],
                     warnings=list(dict.fromkeys(warnings)), alignment=alignment, alignment_note='Required/preferred labels reflect explicit role wording only; otherwise mentioned. Supported means a confirmed keyword reference, not expertise or eligibility. Missing means no confirmed evidence; the vocabulary is bounded, not exhaustive.', changes=['Only confirmed facts included; resume statements retained verbatim', 'Cover letter adds neutral first-person grammar to supported facts only', 'Relevant facts reordered by role-content overlap', 'Full-time and internship experience remain separate'],
                     submission_status='not_submitted')
        if preserved:
            draft['resume_source'] = preserved[1]
            draft['included_fact_scope'] = 'Cover-letter preparation and role analysis only; the supplied resume is separate candidate-provided evidence.'
            draft['changes'] = ['Resume PDF preserved byte-for-byte from the pinned candidate-supplied LaTeX master; no layout changes or job-specific tailoring',
                                'Cover letter composed from confirmed inventory facts; resume claims were not imported or reconciled into the profile']
            if preserved[3].get('compile_resume') is True:
                draft['resume_rendering'] = 'fresh_latex_compilation'
                draft['resume_order_version'] = RESUME_ORDER_VERSION
                draft['resume_reordered_groups'] = reordered_groups
                draft['changes'][0] = (f'Reordered bullets within {reordered_groups} work/project lists by supported role skills; wording, headings and template preserved'
                                       if reordered_groups else 'Freshly compiled the supplied LaTeX; no evidence-backed change to bullet order was needed or available')
            draft['warnings'].insert(0, 'Review every claim in the supplied resume separately. Inventory confirmations and omission lists do not verify its contents. It contains '+str(preserved[1]['pages'])+' page(s); no text or sections were removed to force one page.')
            if preserved[3].get('archive_root'):
                destination, manifest = archive_draft(preserved[3]['archive_root'], identity['company'], identity['title'], draft['id'], archive_variants)
                draft['local_archive'] = dict(path=str(destination), status=manifest['status'])
        self._save(draft)
        EventLog(self.store).write('Private resume and cover-letter PDFs prepared for review; no attachment or submission', category='documents')
        return draft

    def _save(self, draft):
        with self.store.connect() as connection:
            connection.execute('INSERT OR REPLACE INTO document_drafts VALUES (?,?)', (draft['id'], json.dumps(draft)))

    def get(self, draft_id):
        with self.store.connect() as connection:
            row = connection.execute('SELECT data FROM document_drafts WHERE id=?', (draft_id,)).fetchone()
        if not row:
            raise ValueError('Unknown document draft')
        return json.loads(row[0])

    def listing(self):
        with self.store.connect() as connection:
            rows = connection.execute('SELECT data FROM document_drafts ORDER BY rowid DESC LIMIT 20').fetchall()
        return [dict(id=draft['id'], status=draft['status'], company=draft['job']['company'], title=draft['job']['title']) for draft in (json.loads(row[0]) for row in rows)]

    def review(self, draft_id):
        draft = self.get(draft_id)
        try:
            self.current(draft)
            draft['stale'] = draft['status'] == 'revoked'
        except ValueError:
            draft['stale'] = True
        return draft

    def revoke(self, draft_id):
        draft = self.get(draft_id)
        draft.update(status='revoked', revision=draft['revision']+1)
        self._save(draft)
        return draft

    def current(self, draft):
        preserved = preserved_resume(self.base, Path(self.store.path).parent)
        if draft.get('resume_source') != (preserved[1] if preserved else None):
            raise ValueError('Resume format/source changed; prepare and review a fresh document pair before automatic use.')
        if preserved and preserved[3].get('compile_resume') is True and draft.get('resume_order_version') != RESUME_ORDER_VERSION:
            raise ValueError('Resume tailoring changed; prepare and review a fresh document pair before automatic use.')
        inventory = self.inventory()
        if inventory['revision'] != draft['inventory_revision'] or profile_digest(self.profile()) != draft['profile_hash']:
            raise ValueError('Inventory/profile changed; this document approval is stale. Prepare a fresh draft.')
        original_sources = {fact['source'].get('id') for fact in draft['evidence'] if fact['source']['kind'] == 'original_resume'}
        if original_sources:
            original = self.base / 'resumes/resume.pdf'
            if not original.exists() or original.stat().st_size > 4_000_000:
                raise ValueError('Original resume changed or is unavailable; import and review the current source')
            with original.open('rb') as source:
                source_hash = hashlib.sha256(source.read(4_000_001)).hexdigest()
            if original_sources != {source_hash}:
                raise ValueError('Original resume changed; import and review current source facts')
        if self._job(draft['job']['id'])[2] != draft['job_hash']:
            raise ValueError('Job details changed; prepare a fresh draft')

    def approve(self, draft_id, revision, reviewed):
        draft = self.get(draft_id)
        if reviewed is not True or draft['revision'] != revision or draft['status'] == 'revoked':
            raise ValueError('Review both PDFs and warnings, then explicitly approve the current revision')
        self.current(draft)
        for variant in VARIANTS:
            self.file(draft_id, variant)
        draft.update(status='approved', approval_id=draft.get('approval_id') or str(uuid.uuid4()))
        self._save(draft)
        return draft

    def file(self, draft_id, variant, approved=False):
        if variant not in VARIANTS:
            raise ValueError('Unknown document variant')
        draft = self.get(draft_id)
        if approved:
            if draft['status'] != 'approved':
                raise ValueError('Document approval required')
            self.current(draft)
        metadata = draft['artifacts'][variant]
        path = self.root / (metadata['sha256']+'.pdf')
        content = path.read_bytes()
        if len(content) != metadata['bytes'] or hashlib.sha256(content).hexdigest() != metadata['sha256']:
            raise ValueError('Document integrity check failed; regenerate before use')
        return content, metadata

    def receipt(self, draft_id):
        draft = self.get(draft_id)
        for variant in VARIANTS:
            self.file(draft_id, variant, approved=True)
        return dict(schema_version=1, approval_id=draft['approval_id'], job_url=draft['job']['url'],
                    company=draft['job'].get('company'), title=draft['job'].get('title'),
                    files={variant: {key: draft['artifacts'][variant][key] for key in ('filename', 'sha256', 'bytes')} for variant in VARIANTS})

    def approval_check(self, approval_id, variant, job_url, sha256, filename):
        try:
            draft=self.approval_document(approval_id,job_url)
            _, metadata = self.file(draft['id'], variant, approved=True)
            if metadata['sha256'] != sha256 or metadata['filename'] != filename:
                raise ValueError('PDF does not match the approved artifact')
        except (ValueError, OSError):
            return dict(valid=False, message='Job, facts or PDF changed; approval is invalid. Prepare and approve current documents.')
        return dict(valid=True, approval_id=approval_id, variant=variant, job_url=job_url, sha256=sha256, filename=filename,
                    company=draft['job'].get('company'), title=draft['job'].get('title'))

    def application_url(self,value):
        from engine.field_learning import scopes
        scopes(value)
        return canonical_url(value)

    def approval_document(self,approval_id,form_url):
        url=self.application_url(form_url)
        with self.store.connect() as connection:
            row=connection.execute("SELECT data FROM document_drafts WHERE json_extract(data,'$.approval_id')=?",(approval_id,)).fetchone()
            binding=connection.execute('SELECT data FROM document_application_bindings WHERE id=?',(approval_id,)).fetchone()
        if row:
            draft=json.loads(row[0])
            if url!=draft['job']['url']:raise ValueError('Application differs from the approved job; explicit same-job binding is required')
        elif binding:
            binding=json.loads(binding[0]);draft=self.get(binding['draft_id'])
            if binding['expires']<=time.time() or binding['form_url']!=url or binding['revision']!=draft['revision'] or binding['base_approval_id']!=draft.get('approval_id'):
                raise ValueError('Application binding expired or changed; review the current job again')
        else:raise ValueError('Unknown document approval')
        if draft['status']!='approved':raise ValueError('Document approval was revoked or is unavailable')
        self.current(draft)
        return draft

    def for_application(self,form_url):
        url=self.application_url(form_url);output=[];stale=0
        for item in self.listing():
            if item['status']!='approved':continue
            try:
                draft=self.get(item['id']);receipt=self.receipt(draft['id'])
            except (ValueError,OSError):stale+=1;continue
            bound=False
            if url!=draft['job']['url']:
                with self.store.connect() as connection:
                    row=connection.execute("SELECT id,data FROM document_application_bindings WHERE json_extract(data,'$.draft_id')=? AND json_extract(data,'$.form_url')=? AND json_extract(data,'$.expires')>? ORDER BY rowid DESC LIMIT 1",(draft['id'],url,time.time())).fetchone()
                if row:
                    try:self.approval_document(row[0],url);receipt={**receipt,'approval_id':row[0],'job_url':url};bound=True
                    except ValueError:pass
            needs_binding=url!=draft['job']['url'] and not bound
            output.append(dict(draft_id=draft['id'],company=draft['job']['company'],title=draft['job']['title'],source_url=draft['job']['url'],needs_binding=needs_binding,binding='candidate_confirmed' if bound else 'exact_url' if not needs_binding else None,receipt=None if needs_binding else receipt))
        return dict(documents=output,stale_approvals=stale,note='Only approved, current PDFs are available. Different application URLs require explicit same-company/same-job confirmation; nothing uploaded.')

    def bind_application(self,draft_id,form_url,approved):
        if approved is not True:raise ValueError('Confirm that this employer form is for this exact company and role before binding documents')
        url=self.application_url(form_url);draft=self.get(draft_id);receipt=self.receipt(draft_id)
        identifier='bound-'+uuid.uuid4().hex;expires=time.time()+7200
        binding=dict(draft_id=draft_id,revision=draft['revision'],base_approval_id=draft['approval_id'],form_url=url,expires=expires)
        with self.store.connect() as connection:
            connection.execute("DELETE FROM document_application_bindings WHERE json_extract(data,'$.expires')<?",(time.time(),))
            connection.execute('INSERT INTO document_application_bindings VALUES (?,?)',(identifier,json.dumps(binding)))
        return dict(receipt={**receipt,'approval_id':identifier,'job_url':url},source_url=draft['job']['url'],company=draft['job']['company'],title=draft['job']['title'],expires_at=expires,note='Candidate-confirmed URL binding, not independent proof of employer ownership. PDF upload still requires explicit approval.')

    def approved_download(self,approval_id,form_url,variant):
        draft=self.approval_document(approval_id,form_url)
        content,metadata=self.file(draft['id'],variant,approved=True)
        if len(content)>10*1024*1024:raise ValueError('Approved PDF exceeds the extension file-size limit')
        return content,metadata
