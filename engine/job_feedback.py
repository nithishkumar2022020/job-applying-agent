"""Private, reversible relevance feedback; never changes public employer facts."""
import json
import re
import uuid
from datetime import datetime, timezone

from engine.job_identity import job_identity
from engine.role_relevance import SPECIALIST_STACKS


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def similar_rule(job):
    for label, pattern in SPECIALIST_STACKS:
        if re.search(pattern, job['title'], re.I):
            return dict(kind='specialist', value=label, company=None,
                        explanation=f'Hide other {label} specialist titles, not incidental mentions in descriptions')
    return dict(kind='same_role', value=job['title'].strip().casefold(), company=job['company'].strip().casefold(),
                explanation='No unambiguous specialist family: hide the same title at the same employer only')


class JobFeedback:
    def __init__(self, store):
        self.store = store
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS private_job_feedback (
                    identity TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS private_relevance_rules (
                    id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS private_feedback_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL);
            ''')

    def state(self):
        with self.store.connect() as connection:
            feedback = [json.loads(row[0]) for row in connection.execute('SELECT data FROM private_job_feedback')]
            rules = [json.loads(row[0]) for row in connection.execute('SELECT data FROM private_relevance_rules')]
            revision = connection.execute('SELECT COALESCE(MAX(id),0) FROM private_feedback_events').fetchone()[0]
        return dict(feedback=feedback, rules=rules, revision=revision, automatically_exclude_similar=True)

    @staticmethod
    def effect(job, state):
        identity = job_identity(job)
        direct = next((item for item in state['feedback'] if item['identity'] == identity), None)
        if direct:
            return dict(hidden=direct['state'] != 'visible', reason=direct['reason'],
                        source='listing_feedback', rule_id=None, state=direct['state'])
        patterns = dict(SPECIALIST_STACKS)
        for rule in state['rules']:
            if not rule['active']:
                continue
            if rule['kind'] == 'specialist':
                match = re.search(patterns.get(rule['value'], r'(?!)'), job['title'], re.I)
            else:
                match = job['title'].strip().casefold() == rule['value'] and job['company'].strip().casefold() == rule['company']
            if match:
                return dict(hidden=True, reason=rule['explanation'], source='similarity_rule', rule_id=rule['id'], state='irrelevant')
        return dict(hidden=False, reason='', source=None, rule_id=None, state=None)

    def record(self, job, action, reason=''):
        if action not in ('hide', 'irrelevant', 'restore'):
            raise ValueError('Unsupported feedback action')
        if not isinstance(reason, str) or len(reason) > 1000:
            raise ValueError('Feedback reason must contain at most 1000 characters')
        identity = job_identity(job)
        record = dict(identity=identity, job_id=job['id'], title=job['title'], company=job['company'],
                      state='visible' if action == 'restore' else action, reason=reason.strip() or ('Restored by you' if action == 'restore' else 'Marked ' + action + ' by you'), updated_at=timestamp())
        rule = None
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('INSERT OR REPLACE INTO private_job_feedback VALUES (?,?)', (identity, json.dumps(record)))
            if action == 'irrelevant':
                proposed = similar_rule(job)
                existing = [json.loads(row[0]) for row in connection.execute('SELECT data FROM private_relevance_rules')]
                rule = next((item for item in existing if all(item[key] == proposed[key] for key in ('kind', 'value', 'company'))), None)
                rule = {**(rule or dict(id=uuid.uuid4().hex, created_at=timestamp())), **proposed, 'active': True}
                connection.execute('INSERT OR REPLACE INTO private_relevance_rules VALUES (?,?)', (rule['id'], json.dumps(rule)))
            connection.execute('INSERT INTO private_feedback_events(data) VALUES (?)', (json.dumps(dict(action=action, job_id=job['id'], at=timestamp(), rule_id=rule['id'] if rule else None)),))
        return dict(feedback=record, rule=rule, message='Restored this listing; your hard eligibility filters still apply.' if action == 'restore' else 'Private feedback saved; employer records and application history are retained.')

    def disable_rule(self, identifier):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT data FROM private_relevance_rules WHERE id=?', (identifier,)).fetchone()
            if row is None:
                raise ValueError('Unknown relevance rule')
            rule = json.loads(row[0])
            rule['active'] = False
            connection.execute('UPDATE private_relevance_rules SET data=? WHERE id=?', (json.dumps(rule), identifier))
            connection.execute('INSERT INTO private_feedback_events(data) VALUES (?)', (json.dumps(dict(action='disable_rule', rule_id=identifier, at=timestamp())),))
        return rule

    def snapshot(self, snapshot, include_hidden=False):
        state = self.state()
        jobs = [dict(job, user_feedback=self.effect(job, state)) for job in snapshot['jobs']]
        visible = [job for job in jobs if include_hidden or not job['user_feedback']['hidden']]
        return {**snapshot, 'jobs': visible,
                'private_feedback': dict(hidden_count=sum(job['user_feedback']['hidden'] for job in jobs), revision=state['revision']),
                'counts': {**snapshot['counts'], 'candidates': sum(job['status'] != 'excluded' for job in visible),
                           'shortlisted': sum(job['status'] == 'shortlisted' for job in visible),
                           'review': sum(job['status'] == 'review' for job in visible)}}
