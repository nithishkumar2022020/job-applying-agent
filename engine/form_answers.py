"""Local evidence-bound answer drafting, explicit correction and scoped reuse."""
import json
import re
import time
import uuid

from engine.agent_assistant import SENSITIVE
from engine.application_documents import digest, letter_statement
from engine.authorization_answers import AUTHORIZATION, authorization_facts, compose_authorization, saved_authorization, validate_authorization_answer
from engine.compensation_answers import compensation_facts, compose_compensation, saved_compensation, validate_answer
from engine.candidate_facts import answer_facts
from engine.field_learning import scopes
from engine.job_evidence import role_sections


PROTECTED=re.compile(r'\b(sponsor\w*|work permit|right to work|attest|certif\w*|declar\w*|criminal|convict\w*|relocat\w*|signature|ssn|pan|tax|identity|disclos\w*|work authori\w*)\b',re.I)


def clean(value,maximum=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum or any(ord(character)<32 and character not in '\n\t' for character in value):
        raise ValueError('Text must be nonempty and within the stated length limit')
    return value.strip()


def question_signature(field):
    return digest({key:value for key,value in field.items() if key!='id'})


class FormAnswers:
    def __init__(self,store,profile,documents):
        self.store,self.profile,self.documents=store,profile,documents
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS form_answer_drafts (id TEXT PRIMARY KEY,data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS form_answer_rules (id TEXT PRIMARY KEY,data TEXT NOT NULL);
            ''')

    def context(self,url,job_id=None,binding_confirmed=False,include_compensation=False,include_work_authorization=False):
        scopes(url)
        profile=self.profile();inventory=self.documents.inventory();facts=answer_facts(profile,inventory)
        compensation=saved_compensation(profile) if include_compensation else None
        if include_compensation:facts.extend(compensation_facts(compensation))
        authorization=saved_authorization(profile) if include_work_authorization else None
        if include_work_authorization:facts.extend(authorization_facts(authorization))
        evidence=[];job=None
        if job_id:
            if binding_confirmed is not True:raise ValueError('Confirm that this application belongs to the selected job before using job evidence')
            job=self.store.get_job(job_id,profile)
            if not job or not job.get('active') or job.get('status')=='excluded':raise ValueError('Choose an active, non-excluded job; test fixtures must not override discovery requirements')
            for section in role_sections(job):
                if section['kind']=='company':continue
                for clause in re.split(r'(?<=[.!?;])\s+|\n',section['text']):
                    if clause.strip():evidence.append(dict(id='job:'+str(len(evidence)),text=clause.strip()[:800],heading=section['heading']))
                    if len(evidence)>=40:break
                if len(evidence)>=40:break
        snapshot=dict(form_scope=scopes(url)[2],profile_hash=digest(profile),inventory_revision=inventory['revision'],facts=facts,
                      job=dict(id=job['id'],company=job['company'],title=job['title'],active=job.get('active'),role=evidence) if job else None)
        if include_compensation:snapshot['compensation']=compensation
        if include_work_authorization:snapshot['work_authorization']=authorization
        result=dict(hash=digest(snapshot),form_scope=snapshot['form_scope'],facts=facts,evidence=evidence,job=snapshot['job'],warnings=list(job.get('warnings',[])) if job else [])
        if include_compensation:result['compensation']=compensation
        if include_work_authorization:result['work_authorization']=authorization
        return result

    def compose(self,field,context):
        label=field['label']+' '+field.get('context','');kind=field.get('type','text')
        if SENSITIVE.search(label) or PROTECTED.search(label) or AUTHORIZATION.search(label) or kind in ('password','checkbox','radio','file','hidden'):
            return dict(state='manual',answer=None,reason='Sensitive decision, declaration or upload: complete this on the employer page',fact_ids=[],job_evidence_ids=[])
        if kind not in ('text','textarea') or field.get('options'):
            return dict(state='manual',answer=None,reason='Structured or unsupported control: deterministic matching or explicit native control handling is required',fact_ids=[],job_evidence_ids=[])
        facts=context['facts'];selected=[];job_ids=[];sentences=[]
        if re.search(r'\b(project|built|developed)\b',label,re.I) and re.search(r'describe|explain|tell|share|project',label,re.I):
            selected=[fact for fact in facts if fact['kind']=='project'][:2]
        elif re.search(r'educational background|academic background|describe (?:your )?education',label,re.I):
            selected=[fact for fact in facts if fact['kind']=='education' and fact['source']['kind']=='confirmed_history'][:2] or [fact for fact in facts if fact['kind']=='education'][:1]
        elif re.search(r'\b(skills?|technologies|tech stack)\b',label,re.I) and not re.search(r'\b(years?|months?|expert|rate|rating|level)\b',label,re.I):
            selected=[fact for fact in facts if fact['kind']=='skill'][:8]
        elif re.search(r'tell us about yourself|professional (?:summary|background)|why (?:this|the) (?:role|position|job)|why should we hire you|why do you want to (?:join|apply|work)|why are you interested|why would you be (?:a )?good fit|describe (?:your )?(?:background|experience)|introduce yourself',label,re.I):
            selected=[fact for fact in facts if fact['id'] in ('profile:education','profile:full_time_months')]
            concise=bool(re.search(r'2\s*[-–]\s*3\s*lines',label,re.I))
            aligned=[]
            for fact in facts:
                if fact['kind']!='skill':continue
                hits=[item for item in context['evidence'] if re.search(r'(?<!\w)'+re.escape(fact['text'])+r'(?!\w)',item['text'],re.I)]
                if hits:aligned.append(fact);job_ids.extend(item['id'] for item in hits)
            maximum=3 if concise else 6
            selected.extend(aligned[:maximum] or [fact for fact in facts if fact['kind']=='skill'][:maximum])
            if not concise:
                selected.extend([fact for fact in facts if fact['kind']=='project'][:1])
                selected.extend([fact for fact in facts if fact['source']['kind']=='confirmed_history' and fact['kind'] in ('experience','internship')][:1])
        else:
            return dict(state='missing',answer=None,question='What is your truthful answer to: '+field['label']+'?',reason='No approved fact or supported answer pattern matches this question',fact_ids=[],job_evidence_ids=[])
        if not selected:
            return dict(state='missing',answer=None,question='Please provide confirmed facts for: '+field['label']+'.',reason='The necessary experience/project facts have not been confirmed',fact_ids=[],job_evidence_ids=[])
        for fact in selected:
            if fact['kind']=='skill':continue
            if fact['source']['kind']=='confirmed_inventory':
                statement=letter_statement(dict(text=fact['text'],kind=fact['kind'],source={}))
            else:statement=fact['text']
            sentences.append(statement if statement.endswith(('.', '!', '?')) else statement+'.')
        skills=[fact['text'] for fact in selected if fact['kind']=='skill']
        if skills:sentences.append('My listed technical skills include '+', '.join(dict.fromkeys(skills))+'.')
        answer=' '.join(sentences)
        if len(answer)>field.get('max_length',2000):
            return dict(state='missing',answer=None,question='Please provide a concise answer within '+str(field['max_length'])+' characters for: '+field['label'],reason='Grounded answer exceeds this field length; it was not silently truncated',fact_ids=[],job_evidence_ids=[])
        return dict(state='proposed',answer=answer,fact_ids=[fact['id'] for fact in selected],job_evidence_ids=list(dict.fromkeys(job_ids)),reason='Locally composed from saved/confirmed facts; no expertise, tenure or company familiarity invented',review_required=True)

    def create(self,url,fields,job_id=None,binding_confirmed=False,reuse_approved=False,include_compensation=False,include_work_authorization=False):
        if type(reuse_approved) is not bool:raise ValueError('Approved answer reuse must be an explicit boolean')
        if type(include_compensation) is not bool:raise ValueError('Compensation proposals must be an explicit boolean')
        if type(include_work_authorization) is not bool:raise ValueError('Work authorization proposals must be an explicit boolean')
        if not isinstance(fields,list) or not 1<=len(fields)<=30:raise ValueError('Supply 1–30 unresolved fields')
        if len({field['id'] for field in fields})!=len(fields):raise ValueError('Field IDs must be unique')
        context=self.context(url,job_id,binding_confirmed,include_compensation,include_work_authorization);answers=[]
        signatures=[question_signature(field) for field in fields]
        for field in fields:
            result=compose_authorization(field,context) if include_work_authorization else None
            if result is None and include_compensation:result=compose_compensation(field,context)
            if result is None:result=self.compose(field,context)
            signature=question_signature(field)
            with self.store.connect() as connection:
                row=connection.execute('SELECT data FROM form_answer_rules WHERE id=?',(digest([context['hash'],signature]),)).fetchone()
            rememberable=signatures.count(signature)==1 and not result.get('requires_fresh_review',False)
            if row and rememberable and result['state']!='manual' and not result.get('requires_fresh_review'):
                rule=json.loads(row[0])
                if rule.get('source')=='explicit_candidate_approval' and rule.get('form_scope')==context['form_scope']:
                    answer=clean(rule['answer'],field.get('max_length',2000))
                    result=dict(state='approved' if reuse_approved else 'proposed',answer=answer,fact_ids=[],job_evidence_ids=[],reason='Your previously approved answer for this exact application/question and unchanged facts',review_required=not reuse_approved,learned=True)
                    if reuse_approved:result.update(approval_source='previously_approved_same_context_reuse',approved_at=rule.get('updated'),reused_at=time.time())
            answers.append(dict(field=field,signature=signature,rememberable=rememberable,**result))
        draft=dict(id=uuid.uuid4().hex,revision=1,url=url,job_id=job_id,binding_confirmed=binding_confirmed,context_hash=context['hash'],context=context,answers=answers,created=time.time(),engine='local_grounded_composer',external_model_calls=0,status='review_required',submission_enabled=False)
        draft['include_compensation']=include_compensation
        draft['include_work_authorization']=include_work_authorization
        self.save(draft);return draft

    def save(self,draft):
        with self.store.connect() as connection:connection.execute('INSERT OR REPLACE INTO form_answer_drafts VALUES (?,?)',(draft['id'],json.dumps(draft)))

    def get(self,identifier):
        with self.store.connect() as connection:row=connection.execute('SELECT data FROM form_answer_drafts WHERE id=?',(identifier,)).fetchone()
        if not row:raise ValueError('Unknown answer draft')
        draft=json.loads(row[0])
        if time.time()-draft['created']>1800:raise ValueError('Answer draft expired; scan and draft again')
        if self.context(draft['url'],draft['job_id'],draft['binding_confirmed'],draft.get('include_compensation',False),draft.get('include_work_authorization',False))['hash']!=draft['context_hash']:raise ValueError('Profile, confirmed facts or job evidence changed; scan and draft again')
        return draft

    def stage_model_proposals(self,identifier,revision,proposals):
        from engine.answer_bridge import packet_for, render_plans
        draft=self.get(identifier)
        if type(revision) is not int or draft['revision']!=revision:
            raise ValueError('Draft revision changed; reason about the current questions again')
        if not isinstance(proposals,dict) or not proposals:
            raise ValueError('Expected evidence-backed field proposals')
        plans=[]
        for field_id,item in proposals.items():
            if not isinstance(item,dict) or item.get('state') not in ('proposed','missing'):
                raise ValueError('Model proposals cannot approve answers')
            plans.append(dict(field_id=field_id,action='facts' if item['state']=='proposed' else 'ask_user',
                              fact_ids=item.get('fact_ids',[]),job_evidence_ids=item.get('job_evidence_ids',[])))
        replacements=render_plans(plans,packet_for(draft))
        for item in draft['answers']:
            replacement=replacements.get(item['field']['id'])
            if replacement is None:continue
            replacement.update(engine='gemini_fact_selector',external_model_calls=1,
                               reason='Model selected existing evidence or requested input; candidate review remains required')
            item.update(replacement)
        draft.update(revision=revision+1,status='review_required',engine='gemini_fact_selector',
                     generated_prose=False,external_model_calls=1)
        with self.store.connect() as connection:
            updated=connection.execute("UPDATE form_answer_drafts SET data=? WHERE id=? AND json_extract(data,'$.revision')=? AND json_extract(data,'$.context_hash')=?",
                                       (json.dumps(draft),identifier,revision,draft['context_hash'])).rowcount
            if updated!=1:raise ValueError('Draft changed; no model proposal was staged')
        return draft

    def approve(self,identifier,revision,field_id,answer=None,truth_confirmed=False):
        if truth_confirmed is not True:raise ValueError('Explicit factual review is required')
        draft=self.get(identifier)
        if type(revision) is not int or draft['revision']!=revision:raise ValueError('Draft revision changed; reload before approval')
        item=next((item for item in draft['answers'] if item['field']['id']==field_id),None)
        if not item or item['state']=='manual':raise ValueError('This field must be handled on the employer page')
        value=clean(answer if answer is not None else item.get('answer'),item['field'].get('max_length',2000))
        if item.get('requires_fresh_review'):
            if item.get('answer_kind')=='work_authorization':validate_authorization_answer(item['field'],value)
            else:validate_answer(item['field'],value)
            item['rememberable']=False
        if value!=item.get('answer'):
            item.update(fact_ids=[],job_evidence_ids=[])
        item.update(answer=value,state='approved',review_required=False,approved_at=time.time(),approval_source='candidate_confirmed_correction' if answer is not None else 'candidate_confirmed_proposal')
        draft['revision']+=1
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            actual=connection.execute('SELECT data FROM form_answer_drafts WHERE id=?',(identifier,)).fetchone()
            if not actual or json.loads(actual[0])['revision']!=revision:raise ValueError('Draft revision changed; reload before approval')
            connection.execute('UPDATE form_answer_drafts SET data=? WHERE id=?',(json.dumps(draft),identifier))
            if item.get('rememberable',True) and not item.get('requires_fresh_review'):
                connection.execute('INSERT OR REPLACE INTO form_answer_rules VALUES (?,?)',(digest([draft['context_hash'],item['signature']]),json.dumps(dict(answer=value,source='explicit_candidate_approval',form_scope=scopes(draft['url'])[2],updated=time.time()))))
        return draft

    def forget(self,url):
        scope=scopes(url)[2]
        with self.store.connect() as connection:
            removed=connection.execute("DELETE FROM form_answer_rules WHERE json_extract(data,'$.form_scope')=?",(scope,)).rowcount
            if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='answer_bridge_tasks'").fetchone():
                connection.execute("DELETE FROM answer_bridge_tasks WHERE draft_id IN (SELECT id FROM form_answer_drafts WHERE json_extract(data,'$.context.form_scope')=?)",(scope,))
            connection.execute("DELETE FROM form_answer_drafts WHERE json_extract(data,'$.context.form_scope')=?",(scope,))
        return dict(forgotten=removed,scope='this application only')
