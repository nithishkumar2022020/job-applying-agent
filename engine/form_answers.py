"""Local evidence-bound answer drafting, explicit correction and scoped reuse."""
import json
import re
import time
import uuid

from engine.agent_assistant import SENSITIVE
from engine.application_documents import digest, letter_statement, profile_digest
from engine.apply_profile import export_apply_profile
from engine.field_learning import scopes
from engine.job_evidence import role_sections
from engine.profile_records import validate_history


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

    def context(self,url,job_id=None,binding_confirmed=False):
        scopes(url)
        profile=self.profile();inventory=self.documents.inventory();facts=[]
        def add(identifier,kind,statement,source):
            if isinstance(statement,str) and statement.strip():facts.append(dict(id=identifier,kind=kind,text=statement.strip(),source=source))
        fields=export_apply_profile(profile)['fields']
        education=', '.join(fields[key] for key in ('degree','field_of_study','institution','graduation_year') if fields.get(key))
        add('profile:education','education','My education: '+education if education else '',dict(kind='saved_profile',key='education'))
        months=profile.get('skills_and_experience',{}).get('full_time_months')
        if type(months) in (int,float) and 0<=months<=1200:
            add('profile:full_time_months','experience',f'I have {months:g} months of full-time experience.',dict(kind='saved_profile',key='skills_and_experience.full_time_months'))
        skills=profile.get('skills_and_experience',{}).get('skills',[])
        for index,skill in enumerate(skills[:60] if isinstance(skills,list) else []):
            if isinstance(skill,str) and 0<len(skill)<=100:add('profile:skill:'+str(index),'skill',skill,dict(kind='saved_profile',key='skills_and_experience.skills'))
        history=validate_history(profile.get('application_history',{}))
        for record in history['employment']:
            if not record['confirmed']:continue
            internship=record.get('employment_type')=='internship'
            statement=('My internship role' if internship else 'My role')+' at '+record['company']+': '+record['title']+'.'
            if record.get('description'):statement+=' '+record['description']
            add('history:'+record['id'],'internship' if internship else 'experience',statement,dict(kind='confirmed_history',record_id=record['id']))
        for record in history['education']:
            if record['confirmed']:add('history:'+record['id'],'education','My education: '+', '.join(record[key] for key in ('degree','field_of_study','institution') if record.get(key)),dict(kind='confirmed_history',record_id=record['id']))
        for fact in inventory.get('facts',[]):
            current=fact.get('source',{}).get('kind')!='profile' or inventory.get('profile_hash')==profile_digest(profile)
            if current and fact.get('confirmed') is True and not fact.get('superseded') and fact['kind'] in ('project','experience','internship','education','skill'):
                add('inventory:'+fact['id'],fact['kind'],fact['text'],dict(kind='confirmed_inventory',fact_id=fact['id']))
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
        return dict(hash=digest(snapshot),form_scope=snapshot['form_scope'],facts=facts,evidence=evidence,job=snapshot['job'],warnings=list(job.get('warnings',[])) if job else [])

    def compose(self,field,context):
        label=field['label']+' '+field.get('context','');kind=field.get('type','text')
        if SENSITIVE.search(label) or PROTECTED.search(label) or kind in ('password','checkbox','radio','file','hidden'):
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

    def create(self,url,fields,job_id=None,binding_confirmed=False):
        if not isinstance(fields,list) or not 1<=len(fields)<=30:raise ValueError('Supply 1–30 unresolved fields')
        if len({field['id'] for field in fields})!=len(fields):raise ValueError('Field IDs must be unique')
        context=self.context(url,job_id,binding_confirmed);answers=[]
        signatures=[question_signature(field) for field in fields]
        for field in fields:
            result=self.compose(field,context);signature=question_signature(field)
            with self.store.connect() as connection:
                row=connection.execute('SELECT data FROM form_answer_rules WHERE id=?',(digest([context['hash'],signature]),)).fetchone()
            rememberable=signatures.count(signature)==1
            if row and rememberable and result['state']!='manual':
                rule=json.loads(row[0]);result=dict(state='proposed',answer=rule['answer'],fact_ids=[],job_evidence_ids=[],reason='Your previously approved answer for this exact application/question and unchanged facts',review_required=True,learned=True)
            answers.append(dict(field=field,signature=signature,rememberable=rememberable,**result))
        draft=dict(id=uuid.uuid4().hex,revision=1,url=url,job_id=job_id,binding_confirmed=binding_confirmed,context_hash=context['hash'],context=context,answers=answers,created=time.time(),engine='local_grounded_composer',external_model_calls=0,status='review_required',submission_enabled=False)
        self.save(draft);return draft

    def save(self,draft):
        with self.store.connect() as connection:connection.execute('INSERT OR REPLACE INTO form_answer_drafts VALUES (?,?)',(draft['id'],json.dumps(draft)))

    def get(self,identifier):
        with self.store.connect() as connection:row=connection.execute('SELECT data FROM form_answer_drafts WHERE id=?',(identifier,)).fetchone()
        if not row:raise ValueError('Unknown answer draft')
        draft=json.loads(row[0])
        if time.time()-draft['created']>1800:raise ValueError('Answer draft expired; scan and draft again')
        if self.context(draft['url'],draft['job_id'],draft['binding_confirmed'])['hash']!=draft['context_hash']:raise ValueError('Profile, confirmed facts or job evidence changed; scan and draft again')
        return draft

    def approve(self,identifier,revision,field_id,answer=None,truth_confirmed=False):
        if truth_confirmed is not True:raise ValueError('Explicit factual review is required')
        draft=self.get(identifier)
        if type(revision) is not int or draft['revision']!=revision:raise ValueError('Draft revision changed; reload before approval')
        item=next((item for item in draft['answers'] if item['field']['id']==field_id),None)
        if not item or item['state']=='manual':raise ValueError('This field must be handled on the employer page')
        value=clean(answer if answer is not None else item.get('answer'),item['field'].get('max_length',2000))
        if value!=item.get('answer'):
            item.update(fact_ids=[],job_evidence_ids=[])
        item.update(answer=value,state='approved',review_required=False,approved_at=time.time(),approval_source='candidate_confirmed_correction' if answer is not None else 'candidate_confirmed_proposal')
        draft['revision']+=1
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            actual=connection.execute('SELECT data FROM form_answer_drafts WHERE id=?',(identifier,)).fetchone()
            if not actual or json.loads(actual[0])['revision']!=revision:raise ValueError('Draft revision changed; reload before approval')
            connection.execute('UPDATE form_answer_drafts SET data=? WHERE id=?',(json.dumps(draft),identifier))
            if item.get('rememberable',True):
                connection.execute('INSERT OR REPLACE INTO form_answer_rules VALUES (?,?)',(digest([draft['context_hash'],item['signature']]),json.dumps(dict(answer=value,source='explicit_candidate_approval',form_scope=scopes(draft['url'])[2],updated=time.time()))))
        return draft

    def forget(self,url):
        scope=scopes(url)[2]
        with self.store.connect() as connection:
            removed=connection.execute("DELETE FROM form_answer_rules WHERE json_extract(data,'$.form_scope')=?",(scope,)).rowcount
            connection.execute("DELETE FROM form_answer_drafts WHERE json_extract(data,'$.context.form_scope')=?",(scope,))
        return dict(forgotten=removed,scope='this application only')
