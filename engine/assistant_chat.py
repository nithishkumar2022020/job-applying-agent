"""Durable conversations and reviewed typed tool plans; no automatic mutations."""
import json
import hashlib
import os
import uuid
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from engine.assistant_model import GeminiConversationProvider, ModelUnavailable, gate, settings
from engine.assistant_tools import action_for, catalogue, validate_call
from engine.site_assistant import SiteAssistant, profile_revision
from engine.assistant_reads import READ_TOOLS, read_action, model_observation
from engine.assistant_attachments import attachments as validate_attachments, model_attachments
from engine.assistant_view import validate_view, resolve_view

MAX_MODEL_ROUNDS=3
MAX_LOCAL_READS=5
TURN_SECONDS=50
WORKER_NONCE=uuid.uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat()


class AssistantChat:
    def __init__(self, store, profile_loader, provider=None, clock=None):
        self.store, self.profile_loader = store, profile_loader
        self.provider = provider or GeminiConversationProvider()
        self.clock = clock or (lambda:datetime.now(ZoneInfo('Asia/Kolkata')))
        self.tools = SiteAssistant(store,profile_loader)
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS assistant_conversations (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS assistant_chat_turns (id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(conversation_id,request_id));
                CREATE TABLE IF NOT EXISTS assistant_chat_quota (day TEXT PRIMARY KEY, attempted INTEGER NOT NULL, blocked INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS assistant_chat_steps (turn_id TEXT NOT NULL, position INTEGER NOT NULL,
                    plan_id TEXT NOT NULL, PRIMARY KEY(turn_id,position));
                CREATE TABLE IF NOT EXISTS assistant_chat_requests (conversation_id TEXT NOT NULL, request_id TEXT NOT NULL,
                    data TEXT NOT NULL, PRIMARY KEY(conversation_id,request_id));
            ''')

    def status(self):
        configuration=settings(self.store)
        day=self.clock().date().isoformat()
        with self.store.connect() as connection:
            row=connection.execute('SELECT attempted,blocked FROM assistant_chat_quota WHERE day=?',(day,)).fetchone()
        used,blocked=row if row else (0,0)
        return dict(settings=configuration,gate=gate(configuration,self.clock()),
                    quota=dict(attempted=used,daily_limit=20,remaining=max(0,20-used),provider_exhausted=bool(blocked)),
                    reasoning_limits=dict(model_rounds=MAX_MODEL_ROUNDS,local_reads=MAX_LOCAL_READS,seconds_between_operations=TURN_SECONDS),
                    message='Text-only reasoning with bounded automatic local reads. No grounding, full-profile upload, billing change, automatic mutations or external tool execution. Free-tier content may be used by the provider to improve products.')

    def configure(self, value):
        if not isinstance(value,dict) or set(value)-{'enabled','provider','model','billing_disabled_confirmed','sharing_confirmed','automatic_local_reads'}:
            raise ValueError('Invalid conversation settings')
        if any(type(value[key]) is not bool for key in ('enabled','billing_disabled_confirmed','sharing_confirmed','automatic_local_reads') if key in value):
            raise ValueError('Use explicit booleans for model access and confirmations')
        if 'provider' in value and value['provider']!='gemini':
            raise ValueError('Only the Gemini adapter is implemented; no silent provider switch')
        if 'model' in value and (not isinstance(value['model'],str) or len(value['model'])>100):
            raise ValueError('Enter an exact model identifier')
        previous=settings(self.store)
        merged={**previous,**value}
        if merged['model']!=previous['model']:
            merged['billing_disabled_confirmed']=False
            merged['sharing_confirmed']=False
            merged['enabled']=False
        self.store.meta('assistant_chat_settings',merged)
        return self.status()

    def create(self):
        value=dict(id=uuid.uuid4().hex,title='New conversation',created_at=now())
        with self.store.connect() as connection:
            connection.execute('INSERT INTO assistant_conversations VALUES (?,?)',(value['id'],json.dumps(value)))
        return value

    def listing(self):
        with self.store.connect() as connection:
            rows=connection.execute('SELECT data FROM assistant_conversations ORDER BY rowid DESC LIMIT 50').fetchall()
        return [json.loads(row[0]) for row in rows]

    def enqueue(self,identifier,request_id,text,job_id=None,controls=None,attachments=None,view_context=None):
        if not isinstance(request_id,str) or not 1<=len(request_id)<=80 or not isinstance(text,str) or not text.strip() or len(text)>4000:
            raise ValueError('Supply a bounded message and unique request ID')
        self.get(identifier)
        controls=self.controls(controls or [])
        payload=dict(message=text,job_id=job_id,controls=controls)
        approved=validate_attachments(attachments)
        if approved:
            payload['attachments']=approved
        view=validate_view(view_context)
        if view is not None:
            payload['view_context']=view
        request_hash=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
        configuration=settings(self.store)
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row=connection.execute('SELECT data FROM assistant_chat_requests WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
            if row:
                existing=json.loads(row[0])
                if existing['request_hash']!=request_hash:
                    raise ValueError('Request ID reused for different content; no new worker started')
                return dict(request_id=request_id,created=False,status=existing['status'])
            if not gate(configuration,self.clock())['ready']:
                raise ModelUnavailable('; '.join(gate(configuration,self.clock())['reasons']))
            if connection.execute("SELECT 1 FROM assistant_chat_requests WHERE conversation_id=? AND json_extract(data,'$.status') IN ('queued','running','cancel_requested')",(identifier,)).fetchone():
                raise ValueError('A request is already active in this conversation')
            value=dict(request_id=request_id,conversation_id=identifier,status='queued',created_at=now(),worker_pid=os.getpid(),worker_nonce=WORKER_NONCE,
                       payload=payload,configuration=configuration,request_hash=request_hash,turn_id=None)
            connection.execute('INSERT INTO assistant_chat_requests VALUES (?,?,?)',(identifier,request_id,json.dumps(value)))
        return dict(request_id=request_id,created=True,status='queued')

    def request_status(self,identifier,request_id):
        with self.store.connect() as connection:
            row=connection.execute('SELECT data FROM assistant_chat_requests WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
            if row is None:
                raise ValueError('Unknown conversation request')
            value=json.loads(row[0])
            if value['status'] in ('queued','running','cancel_requested') and (value['worker_pid']!=os.getpid() or value.get('worker_nonce')!=WORKER_NONCE):
                value.update(status='interrupted',error='Worker restarted; no automatic model retry or read replay')
                connection.execute('UPDATE assistant_chat_requests SET data=? WHERE conversation_id=? AND request_id=?',(json.dumps(value),identifier,request_id))
            turn=connection.execute('SELECT data FROM assistant_chat_turns WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
        return dict(request_id=request_id,status=value['status'],error=value.get('error'),turn=json.loads(turn[0]) if turn else None)

    def cancel_request(self,identifier,request_id):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row=connection.execute('SELECT data FROM assistant_chat_requests WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
            if row is None:
                raise ValueError('Unknown conversation request')
            value=json.loads(row[0])
            if value['status'] in ('queued','running','cancel_requested'):
                value['status']='cancel_requested'
                connection.execute('UPDATE assistant_chat_requests SET data=? WHERE conversation_id=? AND request_id=?',(json.dumps(value),identifier,request_id))
        active=value['status']=='cancel_requested'
        return dict(status=value['status'],message='Stop requested. An in-flight bounded request may finish; no new round or unapproved action will start.' if active else 'No active reasoning request remained. Inspect or reject pending action previews separately.')

    def run_request(self,identifier,request_id):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row=connection.execute('SELECT data FROM assistant_chat_requests WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
            if row is None:
                return
            value=json.loads(row[0])
            if value['status']=='cancel_requested':
                value['status']='cancelled'
            elif value['status']!='queued':
                return
            elif value['worker_pid']!=os.getpid() or value.get('worker_nonce')!=WORKER_NONCE:
                value.update(status='interrupted',error='Original worker is no longer available; no automatic request replay')
            else:
                value['status']='running'
            connection.execute('UPDATE assistant_chat_requests SET data=? WHERE conversation_id=? AND request_id=?',(json.dumps(value),identifier,request_id))
        if value['status']!='running':
            return
        try:
            if (datetime.now(timezone.utc)-datetime.fromisoformat(value['created_at'])).total_seconds()>120:
                raise ModelUnavailable('Queued request expired; no backlog model request was started')
            if settings(self.store)!=value['configuration']:
                raise ModelUnavailable('Conversation settings changed while queued; ask again')
            payload=value['payload']
            turn=self.message(identifier,request_id,payload['message'],payload.get('job_id'),payload.get('controls'),request_job=request_id,attachments=payload.get('attachments'),view_context=payload.get('view_context'))
            latest=self.request_status(identifier,request_id)
            if latest['status']=='cancel_requested' and turn['status']!='cancelled':
                turn.update(status='cancelled',phase='complete',reply='Stopped. Completed local reads remain recorded; unexecuted proposals were discarded.',
                            steps=[step for step in turn['steps'] if step.get('plan_id')])
                self._save(turn)
            value.update(status='cancelled' if turn['status']=='cancelled' else 'finished',turn_id=turn['id'])
        except Exception as error:
            value.update(status='failed',error=str(error) if isinstance(error,ModelUnavailable) else 'Request did not complete; inspect chat and configuration before explicitly retrying. No automatic worker restart.')
        with self.store.connect() as connection:
            connection.execute('UPDATE assistant_chat_requests SET data=? WHERE conversation_id=? AND request_id=?',(json.dumps(value),identifier,request_id))

    def _check_stop(self,turn):
        if turn.get('request_job'):
            if self.request_status(turn['conversation_id'],turn['request_job'])['status']=='cancel_requested':
                raise ModelUnavailable('user_cancelled')

    def delete(self, identifier):
        self.get(identifier)
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute("SELECT 1 FROM assistant_chat_requests WHERE conversation_id=? AND json_extract(data,'$.status') IN ('queued','running','cancel_requested')",(identifier,)).fetchone():
                raise ValueError('Wait for the active background request to stop before deleting this chat')
            if connection.execute("SELECT 1 FROM assistant_chat_turns WHERE conversation_id=? AND json_extract(data,'$.status')='running'",(identifier,)).fetchone():
                raise ValueError('Wait for the current model request to finish before deleting this chat')
            connection.execute('DELETE FROM assistant_chat_steps WHERE turn_id IN (SELECT id FROM assistant_chat_turns WHERE conversation_id=?)',(identifier,))
            connection.execute('DELETE FROM assistant_chat_turns WHERE conversation_id=?',(identifier,))
            connection.execute('DELETE FROM assistant_chat_requests WHERE conversation_id=?',(identifier,))
            connection.execute('DELETE FROM assistant_conversations WHERE id=?',(identifier,))
        return dict(deleted=True,message='Chat messages removed. Separate action/application history and request quota records are retained.')

    def get(self, identifier):
        with self.store.connect() as connection:
            row=connection.execute('SELECT data FROM assistant_conversations WHERE id=?',(identifier,)).fetchone()
            turns=connection.execute('SELECT data FROM assistant_chat_turns WHERE conversation_id=? ORDER BY rowid DESC LIMIT 50',(identifier,)).fetchall()[::-1]
        if row is None:
            raise ValueError('Unknown conversation')
        value=json.loads(row[0])
        value['turns']=[]
        with self.store.connect() as connection:
            pending=connection.execute("SELECT request_id FROM assistant_chat_requests WHERE conversation_id=? AND json_extract(data,'$.status') IN ('queued','running','cancel_requested') LIMIT 10",(identifier,)).fetchall()
        value['pending_requests']=[self.request_status(identifier,row[0]) for row in pending]
        for item in turns:
            turn=json.loads(item[0])
            if turn['status']=='running' and (turn.get('worker_pid')!=os.getpid() or turn.get('worker_nonce')!=WORKER_NONCE):
                turn.update(status='interrupted',reply='Worker restarted before a model outcome was recorded. No automatic provider retry or action execution.',calls=[])
                self._save(turn)
            for step in turn.get('steps',[]):
                if step.get('plan_id'):
                    step['outcome']=self.tools.get(step['plan_id'])['status']
            value['turns'].append(turn)
        return value

    def _save(self, turn):
        with self.store.connect() as connection:
            connection.execute('UPDATE assistant_chat_turns SET data=? WHERE id=?',(json.dumps(turn),turn['id']))
        from engine.events import EventLog
        EventLog(self.store).write('Conversation turn: '+turn['status']+'; private messages, results and credentials omitted',
                                  level='warning' if turn['status'] in ('failed','interrupted') else 'info',
                                  category='assistant_chat',details={'count':len(turn.get('steps',[]))})

    def _reserve_round(self,configuration):
        if settings(self.store)!=configuration or not gate(configuration,self.clock())['ready']:
            raise ModelUnavailable('Conversation consent/settings changed; no further provider requests')
        day=self.clock().date().isoformat()
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('INSERT OR IGNORE INTO assistant_chat_quota VALUES (?,0,0)',(day,))
            result=connection.execute('UPDATE assistant_chat_quota SET attempted=attempted+1 WHERE day=? AND attempted<20 AND blocked=0',(day,))
            if result.rowcount!=1:
                raise ModelUnavailable('Conversation request budget exhausted; no fallback')

    def _read(self,turn,call,action):
        plan=self.tools.save_action(action)
        claimed=self.tools.claim(plan['id'])
        index=len(turn['steps'])
        step=dict(index=index,call=call,plan_id=plan['id'],automatic=True,outcome='running')
        turn['steps'].append(step)
        with self.store.connect() as connection:
            connection.execute('INSERT INTO assistant_chat_steps VALUES (?,?,?)',(turn['id'],index,plan['id']))
        self._save(turn)
        try:
            result=read_action(action,self.tools)
            self.tools.finish(claimed,result)
        except Exception:
            self.tools.finish(claimed,dict(message='Local read failed; no remote request or mutation performed'),True)
            step['outcome']='failed'
            self._save(turn)
            raise
        step['outcome']='completed'
        self._save(turn)
        return result

    @staticmethod
    def _bounded_packet(packet):
        while packet.get('recent_context') and len(json.dumps(packet,ensure_ascii=False).encode())>64000:
            packet['recent_context'].pop(0)
        while len(packet.get('observations',[]))>1 and len(json.dumps(packet,ensure_ascii=False).encode())>64000:
            packet['observations'].pop(0)
            packet['observations_truncated']=True
        while packet.get('observed_controls') and len(json.dumps(packet,ensure_ascii=False).encode())>64000:
            packet['observed_controls'].pop()
            packet['controls_truncated']=True
        while packet.get('mcp_tools') and len(json.dumps(packet,ensure_ascii=False).encode())>64000:
            packet['mcp_tools'].pop()
            packet['mcp_tools_truncated']=True
        if len(json.dumps(packet,ensure_ascii=False).encode())>64000:
            raise ValueError('Reasoning context exceeded 64 KB; no further provider request')
        return packet

    def _reason(self,turn,configuration,packet,allowed_jobs,controls):
        deadline=time.monotonic()+TURN_SECONDS
        observed=set()
        reads=0
        packet['observations']=[]
        for round_index in range(MAX_MODEL_ROUNDS):
            self._check_stop(turn)
            if time.monotonic()>deadline-16:
                break
            if settings(self.store)!=configuration or not gate(configuration,self.clock())['ready']:
                raise ModelUnavailable('Conversation consent/settings changed; no further provider requests')
            if round_index:
                self._reserve_round(configuration)
            turn.update(phase='thinking',model_rounds=round_index+1,local_reads=reads)
            self._save(turn)
            answer=self.provider.generate(configuration['model'],self._bounded_packet(packet))
            if not isinstance(answer,dict) or set(answer)!={'reply','needs_clarification','calls'} or not isinstance(answer['reply'],str) or len(answer['reply'])>12000 or type(answer['needs_clarification']) is not bool or not isinstance(answer['calls'],list) or len(answer['calls'])>3:
                raise ValueError('Invalid model response envelope')
            if answer['needs_clarification'] and answer['calls']:
                raise ValueError('Clarification cannot also authorise tool steps')
            calls=[validate_call(value) for value in answer['calls']]
            if not calls:
                turn.update(status='needs_clarification' if answer['needs_clarification'] else 'answered',reply=answer['reply'],phase='complete')
                return
            for position,call in enumerate(calls):
                self._check_stop(turn)
                if settings(self.store)!=configuration or not gate(configuration,self.clock())['ready']:
                    raise ModelUnavailable('Conversation consent/settings changed; no further operation')
                action=action_for(call,self.tools,allowed_jobs,controls)
                if call['tool'] not in READ_TOOLS or not configuration['automatic_local_reads']:
                    pending=calls[position:]
                    for candidate in pending:
                        action_for(candidate,self.tools,allowed_jobs,controls)
                    first_index=len(turn['steps'])
                    turn['steps'].extend(dict(index=first_index+offset,call=candidate,plan_id=None) for offset,candidate in enumerate(pending))
                    turn.update(status='planned',reply=answer['reply'],phase='awaiting_review',allowed_jobs=sorted(allowed_jobs))
                    return
                identity=json.dumps(call,sort_keys=True)
                if identity in observed:
                    packet['repeated_read_omitted']=True
                    continue
                if reads>=MAX_LOCAL_READS or time.monotonic()>deadline:
                    turn.update(status='limit_reached',phase='complete',reply='Local read/reasoning limit reached. Recorded facts are preserved; no changes or external tool calls were made. Continue with a new message if needed.',local_reads=reads)
                    return
                observed.add(identity)
                turn.update(phase='reading '+call['tool'],local_reads=reads)
                self._save(turn)
                result=self._read(turn,call,action)
                reads+=1
                turn['local_reads']=reads
                for job in result.get('jobs',[])+([result['job']] if result.get('job') else []):
                    allowed_jobs.add(job['id'])
                turn['allowed_jobs']=sorted(allowed_jobs)
                packet['observations'].append(model_observation(call,result))
                self._save(turn)
        turn.update(status='limit_reached',phase='complete',reply='Reasoning round/time limit reached. Recorded local reads are preserved; no unapproved changes or external calls were performed.',local_reads=reads)

    @staticmethod
    def controls(values):
        if not isinstance(values,list) or len(values)>180:
            raise ValueError('Supply at most 180 observed website controls')
        result=[]
        for value in values:
            if not isinstance(value,dict) or set(value)-{'target','label','type','tab','options','min','max','step','disabled','manual_reason','options_total','options_truncated'}:
                raise ValueError('Only control metadata, not current field values, may be shared')
            if not isinstance(value.get('target'),str) or not 1<=len(value['target'])<=200:
                raise ValueError('Invalid control reference')
            for name in ('label','type','tab','min','max','step','manual_reason'):
                if name in value and value[name] is not None and (not isinstance(value[name],str) or len(value[name])>250):
                    raise ValueError('Invalid control metadata')
            if 'disabled' in value and type(value['disabled']) is not bool:
                raise ValueError('Invalid control availability')
            if 'options_truncated' in value and type(value['options_truncated']) is not bool:
                raise ValueError('Invalid control choice completeness')
            if 'options_total' in value and (type(value['options_total']) is not int or not 0<=value['options_total']<=100000):
                raise ValueError('Invalid control choice count')
            options=value.get('options',[])
            if not isinstance(options,list) or len(options)>100 or any(not isinstance(option,dict) or set(option)-{'value','label','disabled'} or not isinstance(option.get('value'),str) or not isinstance(option.get('label'),str) or len(option['value'])>200 or len(option['label'])>200 for option in options):
                raise ValueError('Invalid control choices')
            if value.get('options_total',len(options))<len(options):
                raise ValueError('Control choice count contradicts observed choices')
            result.append(value)
        if len({item['target'] for item in result})!=len(result):
            raise ValueError('Observed control references must be unique')
        return result

    def message(self, identifier, request_id, text, job_id=None, controls=None,request_job=None,attachments=None,view_context=None):
        if not isinstance(request_id,str) or not 1<=len(request_id)<=80 or not isinstance(text,str) or not text.strip() or len(text)>4000:
            raise ValueError('Supply a bounded message and unique request ID')
        controls=self.controls(controls or [])
        approved=validate_attachments(attachments)
        payload=dict(message=text,job_id=job_id,controls=controls)
        if approved:
            payload['attachments']=approved
        view=validate_view(view_context)
        if view is not None:
            payload['view_context']=view
        request_hash=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
        conversation=self.get(identifier)
        with self.store.connect() as connection:
            row=connection.execute('SELECT data FROM assistant_chat_turns WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
        if row:
            previous=json.loads(row[0])
            if previous.get('request_hash')!=request_hash:
                raise ValueError('This request ID was already used for different content; no model request repeated')
            return previous
        configuration=settings(self.store)
        eligibility=gate(configuration,self.clock())
        if not eligibility['ready']:
            raise ModelUnavailable('; '.join(eligibility['reasons']))
        context=[]
        allowed_jobs=set()
        for previous in conversation['turns'][-8:]:
            context.append(dict(user=previous['message'],assistant=previous.get('reply','')[:1500]))
            for step in previous.get('steps',[]):
                if not step.get('plan_id'):
                    continue
                plan=self.tools.get(step['plan_id'])
                result=plan.get('result',{})
                context.append(dict(tool=step['call']['tool'],status=plan['status'],message=result.get('message','')))
                for job in result.get('jobs',[])[:8]+([result['job']] if result.get('job') else []):
                    allowed_jobs.add(job['id'])
                    context.append(dict(job={key:job.get(key) for key in ('id','title','company','location')},description_excerpt=(job.get('description') or '')[:1200],untrusted_data=True))
                if result.get('skills'):
                    context.append(dict(saved_skills=result['skills']))
                if result.get('mcp_output'):
                    from engine.events import redact
                    output='\n'.join(item.get('text','') for item in result['mcp_output'].get('content',[]))
                    context.append(dict(reviewed_tool_excerpt=redact(output),untrusted_data=True,source='approved_mcp_call'))
                if result.get('verification'):
                    context.append(dict(official_check=result['verification']['status'],reason=result['verification'].get('reason','')[:1000],untrusted_data=True))
                if step['call']['tool']=='profile_summary':
                    context.append(dict(saved_full_time_months=result.get('full_time_months'),saved_education=result.get('education',{}),saved_search_preferences=result.get('preferences',{})))
        while context and len(json.dumps(context).encode())>24000:
            context.pop(0)
        allowed_jobs={item['job']['id'] for item in context if item.get('job')}
        selected=None
        if job_id:
            selected=self.store.get_job(job_id,self.profile_loader())
            if selected is None:
                raise ValueError('Selected job no longer resolves')
            allowed_jobs.add(selected['id'])
            selected={key:selected.get(key) for key in ('id','title','company','location')}
        from engine.assistant_mcp import MCPRegistry, digest
        mcp=[]
        for connector in MCPRegistry(self.store).listing()['connectors']:
            if connector['enabled']:
                mcp.extend(dict(connector_id=connector['id'],tool=tool,untrusted_data=True) for tool in connector['tools'] if connector['allowed'].get(tool['name'])==digest(tool))
        while mcp and len(json.dumps(mcp).encode())>16000:
            mcp.pop()
        packet=dict(request=text,recent_context=context,selected_job=selected,tools=catalogue(),observed_controls=controls,mcp_tools=mcp,
                    automatic_local_reads=configuration['automatic_local_reads'],reasoning_limits=dict(model_rounds=MAX_MODEL_ROUNDS,local_reads=MAX_LOCAL_READS))
        if approved:
            packet['selected_text_files']=model_attachments(approved)
        if view is not None:
            resolved,visible_jobs=resolve_view(view,self.tools)
            packet['search_view']=resolved
            allowed_jobs.update(visible_jobs)
        self._bounded_packet(packet)
        turn=dict(id=uuid.uuid4().hex,conversation_id=identifier,request_id=request_id,message=text,
                  request_hash=request_hash,status='running',created_at=now(),worker_pid=os.getpid(),worker_nonce=WORKER_NONCE,controls=controls,allowed_jobs=sorted(allowed_jobs),steps=[])
        if approved:
            turn['attachments']=approved
        if view is not None:
            turn['view_context']=view
        if request_job:
            turn['request_job']=request_job
        day=self.clock().date().isoformat()
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            previous=connection.execute('SELECT data FROM assistant_chat_turns WHERE conversation_id=? AND request_id=?',(identifier,request_id)).fetchone()
            if previous:
                existing=json.loads(previous[0])
                if existing.get('request_hash')!=request_hash:
                    raise ValueError('This request ID was already used for different content; no model request repeated')
                return existing
            if connection.execute("SELECT 1 FROM assistant_chat_turns WHERE conversation_id=? AND json_extract(data,'$.status')='running'",(identifier,)).fetchone():
                raise ValueError('A message is still running in this conversation; do not start a duplicate request')
            connection.execute('INSERT OR IGNORE INTO assistant_chat_quota VALUES (?,0,0)',(day,))
            result=connection.execute('UPDATE assistant_chat_quota SET attempted=attempted+1 WHERE day=? AND attempted<20 AND blocked=0',(day,))
            if result.rowcount!=1:
                raise ModelUnavailable('Conversation request budget exhausted or provider quota stopped this day; no fallback')
            connection.execute('INSERT INTO assistant_chat_turns VALUES (?,?,?,?)',(turn['id'],identifier,request_id,json.dumps(turn)))
            if not conversation['turns']:
                header={key:value for key,value in conversation.items() if key not in ('turns','pending_requests')}
                header['title']=text[:60].strip()
                connection.execute('UPDATE assistant_conversations SET data=? WHERE id=?',(json.dumps(header),identifier))
        try:
            self._reason(turn,configuration,packet,allowed_jobs,controls)
        except Exception as error:
            if isinstance(error,ModelUnavailable) and str(error)=='user_cancelled':
                turn.update(status='cancelled',phase='complete',reply='Stopped after the current bounded operation. Completed local reads remain recorded; no further model rounds or changes were started.')
                self._save(turn)
                return turn
            if isinstance(error,ModelUnavailable) and str(error)=='quota_exhausted':
                with self.store.connect() as connection:
                    connection.execute('UPDATE assistant_chat_quota SET blocked=1 WHERE day=?',(day,))
            code=('provider_quota' if isinstance(error,ModelUnavailable) and str(error)=='quota_exhausted' else
                  'daily_budget' if isinstance(error,ModelUnavailable) and 'budget exhausted' in str(error) else
                  'settings_changed' if isinstance(error,ModelUnavailable) and 'changed' in str(error) else
                  'provider_unavailable' if isinstance(error,ModelUnavailable) else 'invalid_plan')
            reason={'provider_quota':'Provider quota exhausted; conversation requests stop for today.',
                    'daily_budget':'Daily conversation request budget exhausted; no further model rounds.',
                    'settings_changed':'Conversation consent or settings changed; no further operation.',
                    'provider_unavailable':'Provider response unavailable; check local credentials, exact model and connection.',
                    'invalid_plan':'The model reply or proposed tool arguments failed validation.'}[code]
            turn.update(status='failed',error_code=code,phase='complete',reply=reason+' No unapproved changes or external calls were executed. Completed local reads remain in the trace; no failed model request was retried.')
        self._save(turn)
        return turn

    def prepare(self, identifier, turn_id, index):
        conversation=self.get(identifier)
        turn=next((value for value in conversation['turns'] if value['id']==turn_id),None)
        if turn is None or type(index) is not int or not 0<=index<len(turn.get('steps',[])):
            raise ValueError('Unknown conversation step')
        if turn['status']=='running':
            raise ValueError('Reasoning is still running; wait before preparing a reviewed action')
        if turn.get('request_job') and self.request_status(identifier,turn['request_job'])['status'] in ('cancel_requested','cancelled'):
            raise ValueError('This request was stopped; no new action preview may be prepared')
        step=turn['steps'][index]
        if step.get('plan_id'):
            return self.tools.get(step['plan_id'])
        for previous in turn['steps'][:index]:
            if not previous.get('plan_id') or self.tools.get(previous['plan_id'])['status'] not in ('completed','ui_applied'):
                raise ValueError('Complete and verify the previous step first; dispatched or unknown outcomes are not assumed successful')
        revision=profile_revision(self.profile_loader())
        action=action_for(step['call'],self.tools,set(turn['allowed_jobs']),turn['controls'])
        plan=self.tools.build_action(action,revision)
        if turn.get('request_job'):
            plan['chat_request']=dict(conversation_id=identifier,request_id=turn['request_job'])
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            existing=connection.execute('SELECT plan_id FROM assistant_chat_steps WHERE turn_id=? AND position=?',(turn_id,index)).fetchone()
            if existing:
                row=connection.execute('SELECT data FROM site_assistant_plans WHERE id=?',(existing[0],)).fetchone()
                return json.loads(row[0])
            row=connection.execute('SELECT data FROM assistant_chat_turns WHERE id=?',(turn_id,)).fetchone()
            latest=json.loads(row[0])
            latest['steps'][index]['plan_id']=plan['id']
            connection.execute('INSERT INTO site_assistant_plans VALUES (?,?)',(plan['id'],json.dumps(plan)))
            connection.execute('INSERT INTO assistant_chat_steps VALUES (?,?,?)',(turn_id,index,plan['id']))
            connection.execute('UPDATE assistant_chat_turns SET data=? WHERE id=?',(json.dumps(latest),turn_id))
        return plan
