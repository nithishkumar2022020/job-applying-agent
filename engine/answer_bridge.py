"""Durable local handoff to active Codex, not an autonomous model service."""
import copy
import json
import time
import uuid

from engine.agent_assistant import SENSITIVE
from engine.application_documents import letter_statement
from engine.authorization_answers import AUTHORIZATION
from engine.form_answers import PROTECTED, clean


ENGINE='active_codex_fact_planner'
KINDS={'education','experience','internship','project','skill'}


def eligible(item):
    field=item['field'];label=field['label']+' '+field.get('context','')
    return item.get('state') in ('proposed','missing') and not item.get('requires_fresh_review') and field.get('type','text') in ('text','textarea') and not field.get('options') and not any(pattern.search(label) for pattern in (SENSITIVE,PROTECTED,AUTHORIZATION))


def packet_for(draft):
    fields=[{key:item['field'][key] for key in ('id','label','context','type','required','max_length') if key in item['field']} for item in draft['answers'] if eligible(item)]
    facts=[]
    for fact in draft['context']['facts']:
        if fact.get('kind') not in KINDS or fact.get('source',{}).get('kind') not in ('saved_profile','confirmed_history','confirmed_inventory'):continue
        if any(pattern.search(fact['text']) for pattern in (SENSITIVE,PROTECTED,AUTHORIZATION)):continue
        facts.append(dict(id=fact['id'],kind=fact['kind'],text=fact['text'],source={key:value for key,value in fact['source'].items() if key in ('kind','key','record_id','fact_id')}))
    evidence=copy.deepcopy(draft['context']['evidence']) if draft.get('job_id') and draft.get('binding_confirmed') is True else []
    return dict(fields=fields,facts=facts,job_evidence=evidence)


def render_plans(plans,packet):
    fields={field['id']:field for field in packet['fields']}
    facts={fact['id']:fact for fact in packet['facts']}
    evidence={item['id'] for item in packet['job_evidence']}
    if not isinstance(plans,list) or len(plans)!=len(fields):raise ValueError('Plans must cover every eligible field exactly once')
    results={}
    for plan in plans:
        if not isinstance(plan,dict) or set(plan)!={'field_id','action','fact_ids','job_evidence_ids'}:raise ValueError('Only fact-selection or ask_user recipes are accepted; no answer prose')
        field_id=plan['field_id']
        if not isinstance(field_id,str) or field_id not in fields or field_id in results:raise ValueError('Unknown or duplicate eligible field ID')
        for key,allowed in (('fact_ids',facts),('job_evidence_ids',evidence)):
            values=plan[key]
            if not isinstance(values,list) or len(values)>100 or not all(isinstance(value,str) and value in allowed for value in values) or len(set(values))!=len(values):raise ValueError('Unknown or duplicate '+key)
        result=dict(review_required=True,fact_ids=plan['fact_ids'],job_evidence_ids=plan['job_evidence_ids'],engine=ENGINE,generated_prose=False,external_model_calls=0)
        if plan['action']=='ask_user':
            if plan['fact_ids'] or plan['job_evidence_ids']:raise ValueError('ask_user cannot select facts or job evidence')
            result.update(state='missing',answer=None,question='Please provide your truthful answer to: '+fields[field_id]['label'],reason='Active Codex requested candidate input; no answer was invented')
        elif plan['action']=='facts':
            if not plan['fact_ids']:raise ValueError('A facts recipe needs at least one approved fact')
            selected=[facts[identifier] for identifier in plan['fact_ids']]
            statements=[letter_statement(dict(text=fact['text'],kind=fact['kind'],source={})) for fact in selected if fact['kind']!='skill']
            skills=[fact['text'] for fact in selected if fact['kind']=='skill']
            if skills:statements.append('My listed technical skills include '+', '.join(dict.fromkeys(skills))+'.')
            answer=clean(' '.join(statements),fields[field_id].get('max_length',2000))
            result.update(state='proposed',answer=answer,reason='Active Codex selected candidate-saved/confirmed fact blocks; job evidence references are context, not candidate claims')
        else:raise ValueError('Only facts or ask_user actions are supported')
        results[field_id]=result
    return results


class AnswerBridge:
    def __init__(self,store,answers):
        self.store,self.answers=store,answers
        with store.connect() as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS answer_bridge_tasks (id TEXT PRIMARY KEY,draft_id TEXT NOT NULL,draft_revision INTEGER NOT NULL,data TEXT NOT NULL,UNIQUE(draft_id,draft_revision))')

    def _load(self,connection,identifier):
        row=connection.execute('SELECT data FROM answer_bridge_tasks WHERE id=?',(identifier,)).fetchone()
        if not row:raise ValueError('Unknown assistant task')
        return json.loads(row[0])

    def _save(self,connection,task):
        connection.execute('UPDATE answer_bridge_tasks SET data=? WHERE id=?',(json.dumps(task),task['id']))

    def _refresh(self,connection,task):
        if task['status']!='pending':return None
        draft=None
        if time.time()>=task['expires_at']:task['status']='expired'
        else:
            try:draft=self.answers.get(task['draft_id'])
            except ValueError:task['status']='stale'
            if draft and (draft['revision']!=task['draft_revision'] or draft['context_hash']!=task['context_hash']):task['status']='stale'
        if task['status']!='pending':
            task['revision']+=1
            self._save(connection,task)
            return None
        return draft

    def _public(self,task):
        return dict(id=task['id'],revision=task['revision'],status=task['status'],draft_id=task['draft_id'],draft_revision=task.get('result_draft_revision',task['draft_revision']),expires_at=task['expires_at'],field_count=len(task['packet']['fields']))

    def request(self,draft_id,revision,approved=False):
        if approved is not True:raise ValueError('Explicit candidate request approval is required')
        if type(revision) is not int:raise ValueError('Draft revision must be an integer')
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row=connection.execute('SELECT data FROM answer_bridge_tasks WHERE draft_id=? AND draft_revision=?',(draft_id,revision)).fetchone()
            if row:
                task=json.loads(row[0]);self._refresh(connection,task)
            else:
                draft=self.answers.get(draft_id)
                if draft['revision']!=revision:raise ValueError('Draft revision changed; request again from the current draft')
                packet=packet_for(draft)
                if not packet['fields']:raise ValueError('No eligible ordinary unanswered fields')
                expires=min(time.time()+300,draft['created']+300)
                if expires<=time.time():raise ValueError('The five-minute application scan has expired; scan again')
                rows=connection.execute('SELECT data FROM answer_bridge_tasks').fetchall();pending=0
                for row in rows:
                    existing=json.loads(row[0]);self._refresh(connection,existing)
                    pending+=existing['status']=='pending'
                if pending>=10:raise ValueError('At most 10 pending assistant tasks are allowed')
                task=dict(id=uuid.uuid4().hex,draft_id=draft_id,draft_revision=revision,context_hash=draft['context_hash'],revision=1,status='pending',expires_at=expires,packet=packet,engine=ENGINE,generated_prose=False,external_model_calls=0)
                connection.execute('INSERT INTO answer_bridge_tasks VALUES (?,?,?,?)',(task['id'],draft_id,revision,json.dumps(task)))
        return self._public(task)

    def status(self,identifier):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            task=self._load(connection,identifier);self._refresh(connection,task)
        return self._public(task)

    def pending(self):
        result=[]
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            for row in connection.execute('SELECT data FROM answer_bridge_tasks ORDER BY rowid').fetchall():
                task=json.loads(row[0]);self._refresh(connection,task)
                if task['status']=='pending':result.append(self._public(task))
        return dict(tasks=result)

    def packet(self,identifier):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            task=self._load(connection,identifier);self._refresh(connection,task)
        if task['status']!='pending':raise ValueError('Assistant task is '+task['status'])
        return dict(self._public(task),**task['packet'])

    def cancel(self,identifier,revision):
        error=None
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            task=self._load(connection,identifier);self._refresh(connection,task)
            if task['status']!='pending':error='Assistant task is '+task['status']
            elif type(revision) is not int or task['revision']!=revision:error='Assistant task revision changed'
            else:
                task.update(status='cancelled',revision=revision+1);self._save(connection,task)
        if error:raise ValueError(error)
        return self._public(task)

    def respond(self,identifier,revision,plans):
        error=None
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            task=self._load(connection,identifier);draft=self._refresh(connection,task)
            if task['status']!='pending':error='Assistant task is '+task['status']
            elif type(revision) is not int or task['revision']!=revision:error='Assistant task revision changed'
            else:
                replacements=render_plans(plans,task['packet'])
                draft=self._refresh(connection,task)
                if draft is None:error='Assistant task is '+task['status']
                else:
                    for item in draft['answers']:
                        if item['field']['id'] not in replacements:continue
                        replacement=replacements[item['field']['id']]
                        for key in ('question','approval_source','approved_at','learned','reused_at'):item.pop(key,None)
                        item.update(replacement)
                    draft.update(revision=draft['revision']+1,engine=ENGINE,generated_prose=False,external_model_calls=0,status='review_required')
                    updated=connection.execute("UPDATE form_answer_drafts SET data=? WHERE id=? AND json_extract(data,'$.revision')=? AND json_extract(data,'$.context_hash')=?",(json.dumps(draft),draft['id'],task['draft_revision'],task['context_hash'])).rowcount
                    if updated!=1:raise ValueError('Draft revision changed; no assistant answer was applied')
                    task.update(status='completed',revision=revision+1,result_draft_revision=draft['revision'])
                    self._save(connection,task)
        if error:raise ValueError(error)
        return self._public(task)
