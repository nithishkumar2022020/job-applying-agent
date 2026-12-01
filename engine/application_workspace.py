"""Local application preparation and append-only human attestations; never submits."""
import json
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qsl, unquote, urlsplit

from engine.job_identity import canonical_url, job_identity


EVENTS = ('opened_link', 'fields_reviewed', 'documents_reviewed', 'attachment_reviewed',
          'submission_attempted', 'user_confirmed_submitted', 'response_received', 'withdrawn')
CHECKS = EVENTS[:4]
OBSERVATIONS = ('fields_filled_unconfirmed', 'attachment_attempted_unconfirmed', 'submission_attempted_unconfirmed')
PRIVATE_QUERY_KEYS = ('token', 'secret', 'password', 'email', 'apikey', 'session', 'auth', 'signature',
                      'pdf', 'answer', 'profile', 'resume')


class WorkspaceConflict(ValueError):
    pass


class WorkspaceMissing(ValueError):
    pass


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200 or any(ord(char) < 32 for char in value):
        raise ValueError('A valid saved identifier is required')
    return value


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class ApplicationWorkspace:
    def __init__(self, discovery, profile_loader):
        self.discovery, self.profile_loader = discovery, profile_loader
        with discovery.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS workspace_applications (
                    id TEXT PRIMARY KEY, identity TEXT UNIQUE NOT NULL, job_id TEXT NOT NULL,
                    job TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS workspace_aliases (
                    alias TEXT PRIMARY KEY, application_id TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS workspace_events (
                    application_id TEXT NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL,
                    idempotency_key TEXT, request TEXT NOT NULL,
                    PRIMARY KEY(application_id, revision), UNIQUE(application_id, idempotency_key));
                CREATE TABLE IF NOT EXISTS workspace_observations (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT, application_id TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE NOT NULL, request TEXT NOT NULL, data TEXT NOT NULL);
            ''')

    def create(self, job_id):
        identifier(job_id)
        job = self.discovery.get_job(job_id, self.profile_loader())
        if not job or not job.get('active') or job.get('status') == 'excluded':
            raise WorkspaceConflict('Prepare requires an active, non-excluded saved job. Saved workspaces remain readable.')
        identity = job_identity(job)
        aliases = sorted({identifier(alias) for alias in [job_id, job['id'], *job.get('aliases', [])]})
        with self.discovery.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            matches = {row[0] for row in connection.execute(
                'SELECT id FROM workspace_applications WHERE identity=?', (identity,))}
            for alias in aliases:
                matches.update(row[0] for row in connection.execute(
                    'SELECT application_id FROM workspace_aliases WHERE alias=?', (alias,)))
            if len(matches) > 1:
                raise WorkspaceConflict('Identity aliases conflict; existing histories were preserved for review')
            application_id = next(iter(matches), None)
            if not application_id:
                application_id = str(uuid.uuid4())
                snapshot = {key: job.get(key) for key in ('id', 'title', 'company', 'apply_url', 'source', 'location')}
                snapshot['apply_url'] = canonical_url(snapshot['apply_url'])
                connection.execute('INSERT INTO workspace_applications VALUES (?,?,?,?,?)',
                                   (application_id, identity, job['id'], json.dumps(snapshot), timestamp()))
            for alias in aliases:
                connection.execute('INSERT OR IGNORE INTO workspace_aliases VALUES (?,?)', (alias, application_id))
        return self.get(application_id)

    def listing(self):
        with self.discovery.connect() as connection:
            ids = [row[0] for row in connection.execute('SELECT id FROM workspace_applications ORDER BY created_at DESC, id')]
        return [self.get(application_id) for application_id in ids]

    def record_observation(self, job_url, event, idempotency_key, approval_id=None):
        if not isinstance(job_url, str) or not job_url or len(job_url) > 2048 or any(ord(char) < 33 for char in job_url):
            raise ValueError('Invalid observation job URL')
        parts = urlsplit(job_url)
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None or parts.password is not None:
            raise ValueError('Observation requires an HTTP(S) job URL without credentials')
        if parts.port == 0:
            raise ValueError('Invalid observation job URL port')
        for key, _value in parse_qsl(parts.query, keep_blank_values=True):
            while unquote(key) != key:
                key = unquote(key)
            normalized_key = re.sub(r'[^a-z0-9]', '', key.lower())
            if any(private_key in normalized_key for private_key in PRIVATE_QUERY_KEYS):
                raise ValueError('Observation job URL contains a private query key')
        if not isinstance(event, str) or event not in OBSERVATIONS:
            raise ValueError('Unsupported extension observation')
        if not isinstance(idempotency_key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', idempotency_key):
            raise ValueError('Invalid observation idempotency key')
        if approval_id is not None and (not isinstance(approval_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', approval_id)):
            raise ValueError('Invalid observation approval ID')
        job_url = canonical_url(job_url)
        request = json.dumps(dict(job_url=job_url, event=event, approval_id=approval_id), sort_keys=True)
        with self.discovery.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            previous = connection.execute('SELECT application_id, request, data FROM workspace_observations WHERE idempotency_key=?', (idempotency_key,)).fetchone()
            if previous:
                if previous[1] != request:
                    raise WorkspaceConflict('Observation idempotency key already used for another job or payload')
                return dict(recorded=True, application_id=previous[0], observation=json.loads(previous[2]))
            matches = [row[0] for row in connection.execute('SELECT id, job FROM workspace_applications')
                       if canonical_url(json.loads(row[1]).get('apply_url')) == job_url]
            if not matches:
                return dict(recorded=False, message='Create workspace for this saved job before recording extension observations.')
            if len(matches) != 1:
                raise WorkspaceConflict('Job URL matches conflicting saved workspaces; observation was not recorded')
            observation = dict(id=str(uuid.uuid4()), event=event, job_url=job_url, approval_id=approval_id,
                               at=timestamp(), source='extension_reported', confirmed=False, submission_verified=False)
            connection.execute('INSERT INTO workspace_observations (application_id,idempotency_key,request,data) VALUES (?,?,?,?)',
                               (matches[0], idempotency_key, request, json.dumps(observation)))
        return dict(recorded=True, application_id=matches[0], observation=observation)

    def _documents(self, aliases):
        with self.discovery.connect() as connection:
            exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='document_drafts'").fetchone()
            if not exists:
                return dict(status='missing', draft_id=None, links={}, warning='No saved document pair for this job.')
            selected = None
            for row in connection.execute('SELECT data FROM document_drafts'):
                draft = json.loads(row[0])
                if draft.get('job', {}).get('id') in aliases:
                    if selected is None or (draft.get('created_at', ''), draft.get('id', '')) > (selected.get('created_at', ''), selected.get('id', '')):
                        selected = draft
        if selected is None:
            return dict(status='missing', draft_id=None, links={}, warning='No saved document pair for this job.')
        draft_id = selected.get('id', '')
        links = {}
        if re.fullmatch(r'[A-Za-z0-9_-]{1,200}', draft_id):
            links = {variant: '/api/documents/drafts/'+draft_id+'/'+variant+'.pdf' for variant in ('resume', 'cover_letter')}
        return dict(status=selected.get('status', 'unknown'), draft_id=draft_id, links=links,
                    warning='Recorded document status only; freshness, PDF integrity and approval must be revalidated in Documents. This is not attachment or submission approval.')

    def get(self, application_id):
        identifier(application_id)
        with self.discovery.connect() as connection:
            row = connection.execute('SELECT job_id, job, created_at FROM workspace_applications WHERE id=?', (application_id,)).fetchone()
            if not row:
                raise WorkspaceMissing('Unknown application workspace')
            aliases = [entry[0] for entry in connection.execute('SELECT alias FROM workspace_aliases WHERE application_id=? ORDER BY alias', (application_id,))]
            events = [json.loads(entry[0]) for entry in connection.execute(
                'SELECT data FROM workspace_events WHERE application_id=? ORDER BY revision', (application_id,))]
            observations = [json.loads(entry[0]) for entry in connection.execute(
                'SELECT data FROM workspace_observations WHERE application_id=? ORDER BY sequence', (application_id,))]
        current = self.discovery.get_job(row[0], self.profile_loader())
        if current is None:
            current = next((job for alias in aliases if (job := self.discovery.get_job(alias, self.profile_loader()))), None)
        available = bool(current and current.get('active') and current.get('status') != 'excluded')
        warnings = [] if available else ['Saved history only: listing is archived, missing or excluded. Recheck eligibility; do not prepare or submit from this record.']
        if current and (current.get('source_error') or current.get('freshness', {}).get('status') != 'verified'):
            warnings.append('Discovery is cached, stale or unverified; manually check the official listing.')
        names = {entry['event'] for entry in events}
        status = ('withdrawn' if 'withdrawn' in names else 'response_received' if 'response_received' in names else
                  'user_attested_submitted' if 'user_confirmed_submitted' in names else
                  'attempted_unconfirmed' if 'submission_attempted' in names else 'preparing')
        checklist = {name: name in names for name in CHECKS}
        next_action = ('Review saved history and current eligibility; preparation unavailable.' if not available else
                       'Review your recorded outcome; no portal verification is available.' if status in ('withdrawn', 'response_received') else
                       'Await a response; submission is your attestation, not portal proof.' if status == 'user_attested_submitted' else
                       'Check the portal yourself; only attest submission if you actually saw confirmation.' if status == 'attempted_unconfirmed' else
                       next(('Review '+name.replace('_', ' ')+'.' for name, done in checklist.items() if not done),
                            'Review everything, then submit manually on the employer portal. A click is not proof of submission.'))
        document_aliases = set(aliases) | ({current['id'], *current.get('aliases', [])} if current else set())
        return dict(id=application_id, job=json.loads(row[1]), aliases=aliases, created_at=row[2],
                    revision=len(events), events=events, observations=observations, checklist=checklist, status=status, available=available,
                    warnings=warnings, next_action=next_action, documents=self._documents(document_aliases),
                    submission_verified=False, outcome_source='user_attestation' if names.intersection({'user_confirmed_submitted', 'response_received', 'withdrawn'}) else 'none',
                    source='Local human activity log; no automated portal, browser or email verification.')

    def record_event(self, application_id, revision, event, note=None, confirmed=None, idempotency_key=None):
        identifier(application_id)
        if type(revision) is not int or revision < 0:
            raise ValueError('An exact nonnegative revision is required')
        if not isinstance(event, str) or event not in EVENTS:
            raise ValueError('Unsupported workspace event')
        if note is not None and (not isinstance(note, str) or len(note) > 2000 or any(ord(char) < 32 and char not in '\n\t' for char in note)):
            raise ValueError('Note must contain at most 2000 characters without control bytes')
        note = (note or '').strip()
        if confirmed is not None and type(confirmed) is not bool:
            raise ValueError('Confirmation must be a boolean')
        if idempotency_key is not None and (not isinstance(idempotency_key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', idempotency_key)):
            raise ValueError('Invalid idempotency key')
        if event in ('user_confirmed_submitted', 'response_received', 'withdrawn') and (confirmed is not True or not note):
            raise WorkspaceConflict('Explicit human confirmation and an explanatory note are required; this is an attestation, not portal proof')
        available = self.get(application_id)['available'] if event in CHECKS + ('submission_attempted',) else True
        request = json.dumps(dict(revision=revision, event=event, note=note, confirmed=confirmed), sort_keys=True)
        with self.discovery.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if not connection.execute('SELECT 1 FROM workspace_applications WHERE id=?', (application_id,)).fetchone():
                raise WorkspaceMissing('Unknown application workspace')
            previous = connection.execute('SELECT request FROM workspace_events WHERE application_id=? AND idempotency_key=?', (application_id, idempotency_key)).fetchone() if idempotency_key else None
            if previous:
                if previous[0] != request:
                    raise WorkspaceConflict('Idempotency key already used for another request')
            else:
                if not available:
                    raise WorkspaceConflict('Archived, missing or excluded listing: only historical outcome attestations may be recorded')
                history = [json.loads(row[0]) for row in connection.execute('SELECT data FROM workspace_events WHERE application_id=? ORDER BY revision', (application_id,))]
                if len(history) != revision:
                    raise WorkspaceConflict('Workspace changed; reload before recording an action')
                names = {entry['event'] for entry in history}
                if 'withdrawn' in names or (event in CHECKS + ('submission_attempted',) and names.intersection({'user_confirmed_submitted', 'response_received'})):
                    raise WorkspaceConflict('Outcome already recorded; preparation cannot reset saved history')
                if event == 'submission_attempted' and not set(CHECKS) <= names:
                    raise WorkspaceConflict('Review the link, fields, documents and attachment before recording an attempt')
                entry = dict(revision=revision+1, event=event, note=note, confirmed=confirmed is True,
                             at=timestamp(), source='user_attestation' if event in ('user_confirmed_submitted', 'response_received', 'withdrawn') else 'user_recorded',
                             submission_verified=False)
                connection.execute('INSERT INTO workspace_events VALUES (?,?,?,?,?)',
                                   (application_id, revision+1, json.dumps(entry), idempotency_key, request))
        return self.get(application_id)
