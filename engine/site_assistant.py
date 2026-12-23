"""Dashboard command planning. No arbitrary code, HTTP targets or external models."""
import hashlib
import json
import re
import uuid
import os
from datetime import datetime, timedelta, timezone

from engine.job_feedback import JobFeedback

WORKER_NONCE=uuid.uuid4().hex


def profile_revision(profile):
    return '"' + hashlib.sha256(json.dumps(profile, sort_keys=True, default=str).encode()).hexdigest() + '"'


CAPABILITIES = [
    dict(action='document_draft', description='Preview and keep a private text/Markdown draft, with explicit user download and deletion; never submit or send it'),
    dict(action='search', description='Search cached employer listings, including hidden records when requested'),
    dict(action='details', description='Retrieve a listing with source-backed details and unknown facts'),
    dict(action='hide', description='Hide one listing without deleting employer evidence or history'),
    dict(action='irrelevant', description='Hide a listing and automatically learn a visible, reversible similar-role rule'),
    dict(action='restore', description='Restore one hidden listing without overriding hard eligibility filters'),
    dict(action='rules', description='Inspect and disable learned similar-role rules'),
    dict(action='skills', description='Preview add/remove/replace of your saved tech stack'),
    dict(action='navigate', description='Open jobs, companies, saved jobs, applications, sources, profile or Apply assistant'),
    dict(action='site_action', description='Use existing search, map, theme, bookmark and document-workspace controls'),
    dict(action='history', description='Inspect recent assistant actions and their recorded outcomes'),
    dict(action='site_control', description='Preview a typed edit or click of a current website control; personal approvals remain direct-user decisions'),
    dict(action='controls', description='Inspect the current website action catalogue, including prerequisites and manual decisions'),
    dict(action='verify_job', description='Recheck one official listing with ownership/access gates and visible verification status'),
    dict(action='mcp_list', description='Inspect opted-in MCP connections and their approved tools'),
    dict(action='mcp_call', description='Preview an explicit call to an individually approved MCP tool'),
    dict(action='bookmark', description='Preview saving or unsaving a known listing in this browser'),
    dict(action='job_workspace', description='Open selected-role preparation or reveal its stored listing link, without claiming downstream completion'),
    dict(action='disable_rule', description='Preview disabling a learned relevance rule without overriding hard eligibility filters'),
]

CONTROL_ALIASES = {'experience filter':'experienceFilter', 'role focus':'roleTrack', 'apply filters':'applyFilters',
                   'reset filters':'resetFilters', 'search query':'query', 'sort':'sort', 'minimum salary':'profSalary',
                   'save profile':'saveProfile', 'notice days':'profNotice', 'company search':'companyQuery',
                   'apply company filters':'applyCompanyFilters', 'stop discovery':'stop'}


def control_action(text):
    click = re.fullmatch(r'(?:click|press|activate)\s+(.+)', text, re.I)
    setting = re.fullmatch(r'set\s+(.+?)\s+(?:to|=)\s+(.+)', text, re.I)
    if not click and not setting:
        return None
    target = (click[1] if click else setting[1]).strip().strip('"')
    target = CONTROL_ALIASES.get(target.casefold(), target)
    if not re.fullmatch(r'[A-Za-z][\w: .-]{0,199}', target):
        return None
    return dict(action='site_control', operation='click' if click else 'set', target=target,
                **({} if click else dict(value=setting[2].strip().strip('"'))))


class SiteAssistant:
    def __init__(self, store, profile_loader):
        self.store, self.profile_loader = store, profile_loader
        self.feedback = JobFeedback(store)
        with store.connect() as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS site_assistant_plans (id TEXT PRIMARY KEY, data TEXT NOT NULL)')

    def plan(self, text, job_id=None):
        initial_revision=profile_revision(self.profile_loader())
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise ValueError('Enter a request of at most 2000 characters')
        text = text.strip()
        lowered = text.casefold()
        job = self.store.get_job(job_id, self.profile_loader()) if job_id else None
        if job_id and not job:
            raise ValueError('Selected listing could not be resolved; no action taken')
        action = None
        mcp_call = re.fullmatch(r'call\s+mcp\s+([a-f0-9]{32})\s+([A-Za-z0-9_.-]{1,100})\s+(\{.*\})', text, re.I|re.S)
        control = control_action(text)
        skills = re.fullmatch(r'(add|remove|replace|set|update)\s+(?:(?:my\s+)?(?:tech\s+stack|skills?)\s*(?:to|with|:)?\s*)?(.+)', text, re.I)
        skill_context = bool(re.search(r'\b(?:skills?|tech\s+stack)\b', text, re.I))
        if mcp_call:
            from engine.assistant_mcp import MCPRegistry
            try:
                arguments = json.loads(mcp_call[3])
            except (ValueError, RecursionError):
                raise ValueError('MCP arguments must be valid JSON') from None
            action = MCPRegistry(self.store).preview(mcp_call[1],mcp_call[2],arguments)
        elif lowered in ('show connections', 'show mcp tools', 'show mcp connections'):
            action = dict(action='mcp_list')
        elif skills and (skill_context or skills[1].lower() in ('add', 'remove')) and not re.search(r'\b(?:this|selected|jobs?|listings?|companies|rules?|data|note|email|document)\b', skills[2], re.I):
            verb, values = skills[1].lower(), skills[2]
            values = re.sub(r'\s+(?:to|from)\s+(?:my\s+)?(?:tech\s+stack|skills?)\s*$', '', values, flags=re.I)
            values = re.sub(r'^(?:my\s+)?(?:tech\s+stack|skills?)\s*(?:to|with|:)\s*', '', values, flags=re.I)
            if re.fullmatch(r'(?:my\s+)?(?:tech\s+stack|skills?)', values, re.I):
                return dict(status='clarification', message='Which skills should I add, remove or replace? Supply the exact names. Your current stack is unchanged.', external_model_calls=0)
            items = list(dict.fromkeys(value.strip() for value in re.split(r'[,;\n]|\s+and\s+', values) if value.strip()))
            if not items or len(items) > 100 or any(len(value) > 100 for value in items):
                raise ValueError('Supply up to 100 explicit skill names, separated by commas')
            current = self.profile_loader().get('skills_and_experience', {}).get('skills', [])
            if verb == 'add':
                changed = current + [item for item in items if item.casefold() not in {value.casefold() for value in current}]
            elif verb == 'remove':
                changed = [item for item in current if item.casefold() not in {value.casefold() for value in items}]
            else:
                changed = items
            action = dict(action='skills', before=current, after=changed)
        elif control:
            action = control
        elif lowered in ('show controls', 'show actions', 'available actions', 'what can you do', 'help'):
            action = dict(action='site_action', target='catalogue')
        elif re.fullmatch(r'(?:show|list|retrieve|find)\s+(?:my\s+)?hidden\s+(?:jobs|listings)', lowered):
            action = dict(action='search', query='', include_hidden=True, only_hidden=True)
        elif re.fullmatch(r'(?:show\s+)?(?:action\s+|assistant\s+)?(?:history|activity)', lowered):
            action = dict(action='history')
        elif re.search(r'\b(?:irrelevant|not relevant|not interested)\b', lowered):
            action = dict(action='irrelevant')
        elif re.match(r'(?:hide|dismiss|remove)\b', lowered):
            action = dict(action='hide')
        elif re.match(r'(?:restore|unhide|retrieve)\b', lowered):
            action = dict(action='restore') if job else dict(action='search', query='', include_hidden=True, only_hidden=True)
        elif re.search(r'\b(?:rules|learned|feedback|hidden listings|hidden jobs)\b', lowered):
            action = dict(action='rules')
        elif re.match(r'(?:open|go to|show)\s+(?:my\s+)?(profile|companies|saved jobs|applications|sources|activity|apply assistant|jobs)\s*$', lowered):
            target = re.sub(r'^(?:open|go to|show)\s+(?:my\s+)?', '', lowered)
            action = dict(action='navigate', target={'companies':'employers', 'saved jobs':'saved', 'activity':'sources', 'apply assistant':'assistant'}.get(target, target))
        elif lowered in ('search jobs now', 'refresh jobs', 'start discovery', 'find new jobs'):
            action = dict(action='site_action', target='refreshJobsNow')
        elif lowered in ('show map', 'map view', 'list view', 'show list', 'toggle theme', 'dark mode', 'light mode', 'save this job', 'unsave this job', 'prepare documents'):
            action = dict(action='site_action', target={'show map':'mapView', 'map view':'mapView', 'list view':'listView', 'show list':'listView', 'toggle theme':'themeToggle', 'dark mode':'dark', 'light mode':'light', 'save this job':'save', 'unsave this job':'unsave', 'prepare documents':'documents'}[lowered])
        elif re.match(r'(?:verify|investigate|recheck|refresh|check official)\b', lowered):
            action = dict(action='verify_job')
        elif job and re.search(r'\b(?:detail|details|info|information|salary|experience|requirements|explain|about)\b', lowered):
            action = dict(action='details')
        elif re.match(r'(?:search|find|list|show)\b', lowered):
            query = re.sub(r'^(?:search|find|list|show)\s*(?:jobs?\s*)?(?:for\s+)?', '', text, flags=re.I).strip()
            action = dict(action='search', query=query, include_hidden='hidden' in lowered)
        if action is None:
            return dict(status='clarification', message='Choose a listing for job-specific requests. Try “add Kubernetes to my tech stack”, “mark this job irrelevant”, “retrieve hidden jobs”, “search Python”, or use an action below.', capabilities=CAPABILITIES, external_model_calls=0)
        if action['action'] in ('hide', 'irrelevant', 'restore', 'details', 'verify_job') and job is None:
            return dict(status='clarification', message='Which listing? Open a job’s details, then ask again. No listing or preference was changed.', external_model_calls=0)
        if job:
            action['job_id'] = job['id']
            action['job_label'] = job['company'] + ' · ' + job['title']
        if action['action'] == 'verify_job':
            from engine.research_workspace import _url
            action['source_url'] = _url(job['apply_url'])
        if action['action'] == 'irrelevant':
            from engine.job_feedback import similar_rule
            action['similar_rule'] = similar_rule(job)
            action['reason'] = re.split(r'\b(?:because|reason\s*:)\s*', text, maxsplit=1, flags=re.I)[-1] if re.search(r'\b(?:because|reason\s*:)', text, re.I) else ''
        return self.save_action(action,initial_revision)

    def save_action(self, action, expected_revision=None):
        proposal=self.build_action(action,expected_revision)
        with self.store.connect() as connection:
            connection.execute('INSERT INTO site_assistant_plans VALUES (?,?)', (proposal['id'], json.dumps(proposal)))
        return proposal

    def build_action(self, action, expected_revision=None):
        current_revision=profile_revision(self.profile_loader())
        if expected_revision is not None and expected_revision!=current_revision:
            raise ValueError('Profile changed while the preview was being prepared; ask again')
        identifier = uuid.uuid4().hex
        proposal = dict(id=identifier, status='proposed', action=action,
                        profile_revision=current_revision,
                        expires_at=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(), external_model_calls=0)
        return proposal

    def claim(self, identifier):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT data FROM site_assistant_plans WHERE id=?', (identifier,)).fetchone()
            if not row:
                raise ValueError('Unknown action preview')
            plan = json.loads(row[0])
            if plan.get('chat_request'):
                origin=plan['chat_request']
                request=connection.execute('SELECT data FROM assistant_chat_requests WHERE conversation_id=? AND request_id=?',(origin['conversation_id'],origin['request_id'])).fetchone()
                if request is None or json.loads(request[0])['status'] in ('cancel_requested','cancelled','interrupted','failed'):
                    raise ValueError('The originating chat request was stopped or interrupted; create a fresh preview')
            if plan['status'] != 'proposed':
                raise ValueError('Action already used; inspect its result before creating a new preview')
            if datetime.now(timezone.utc) >= datetime.fromisoformat(plan['expires_at']):
                raise ValueError('Action preview expired; ask again')
            if plan['profile_revision'] != profile_revision(self.profile_loader()):
                raise ValueError('Profile changed since preview; ask again before applying this action')
            plan['status'] = 'running'
            plan['worker_pid'] = os.getpid()
            plan['worker_nonce'] = WORKER_NONCE
            connection.execute('UPDATE site_assistant_plans SET data=? WHERE id=?', (json.dumps(plan), identifier))
        return plan

    def get(self, identifier):
        with self.store.connect() as connection:
            row = connection.execute('SELECT data FROM site_assistant_plans WHERE id=?', (identifier,)).fetchone()
            if row is None:
                raise ValueError('Unknown assistant action')
            plan = json.loads(row[0])
            if plan['status'] == 'running' and (plan.get('worker_pid') != os.getpid() or plan.get('worker_nonce') != WORKER_NONCE):
                plan['status'] = 'interrupted'
                plan['result'] = dict(message='The worker restarted before an outcome was recorded. Inspect current state before explicitly retrying; no automatic repeat.')
                connection.execute('UPDATE site_assistant_plans SET data=? WHERE id=?', (json.dumps(plan), identifier))
        return plan

    def finish(self, plan, result, error=False):
        plan.update(status='failed' if error else 'awaiting_client' if result.get('client_action') else 'completed', result=result)
        if result.get('client_action') and not error:
            plan['receipt_token'] = uuid.uuid4().hex
        with self.store.connect() as connection:
            connection.execute('UPDATE site_assistant_plans SET data=? WHERE id=?', (json.dumps(plan), plan['id']))
        from engine.events import EventLog
        EventLog(self.store).write('Dashboard assistant action: ' + plan['action']['action'] + ' · ' + plan['status'] + '; private request and profile values omitted',
                                  level='warning' if error else 'info', category='workspace_assistant')
        return plan

    def receipt(self, identifier, token, state):
        if state not in ('ui_applied', 'dispatched', 'manual_required', 'failed'):
            raise ValueError('Unsupported browser receipt state')
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT data FROM site_assistant_plans WHERE id=?', (identifier,)).fetchone()
            if row is None:
                raise ValueError('Unknown assistant action')
            plan = json.loads(row[0])
            if plan['status'] != 'awaiting_client' or not isinstance(token, str) or plan.get('receipt_token') != token:
                raise ValueError('Invalid or already consumed browser receipt')
            plan['status'] = state
            plan['result']['browser_observation'] = state
            plan['result']['message'] = 'Browser-reported ' + state.replace('_', ' ') + '; not proof of a downstream save, search completion, submission or delivery.'
            connection.execute('UPDATE site_assistant_plans SET data=? WHERE id=?', (json.dumps(plan), identifier))
        return dict(id=identifier, status=state, message=plan['result']['message'])

    def history(self):
        with self.store.connect() as connection:
            rows = connection.execute('SELECT data FROM site_assistant_plans ORDER BY rowid DESC LIMIT 30').fetchall()
        return [dict(id=value['id'], status=value['status'], action=value['action'],
                     message=value.get('result', {}).get('message', 'Not executed' if value['status'] == 'proposed' else 'Check the current workspace state'))
                for value in (self.get(json.loads(row[0])['id']) for row in rows)]
