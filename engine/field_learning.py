"""Private, explicitly approved mappings/facts; page content is never authority."""
import hashlib
import json
import re
import time
from copy import deepcopy
from urllib.parse import parse_qsl, urlsplit

from engine.agent_assistant import ALLOWED_KEYS, SENSITIVE, clean_metadata, normalized_context
from engine.apply_profile import export_apply_profile
from engine.authorization_answers import AUTHORIZATION
from engine.profile_sync import synced_profile
from engine.job_identity import canonical_url

PROFILE_PATHS = {}
for section, keys in (('personal', 'first_name middle_name last_name full_name email phone phone_country_code address_line1 address_line2 city state country postal_code languages'),
                      ('socials', 'linkedin github portfolio'), ('education', 'degree field_of_study institution graduation_year gpa gpa_scale'),
                      ('employment', 'current_employer current_job_title')):
    PROFILE_PATHS.update({key:(section,key) for key in keys.split()})
PROFILE_PATHS.update(notice_days=('career_details','current_notice_period_days'),available_start_date=('career_details','available_start_date'),full_time_months=('skills_and_experience','full_time_months'))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def scopes(url):
    if not isinstance(url,str) or len(url)>2048:raise ValueError('Invalid application URL')
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.port:
        raise ValueError('A public HTTPS application URL without credentials is required')
    if any(re.search(r'token|secret|password|email|api.?key|session|auth|signature',key,re.I) for key,_ in parse_qsl(parsed.query,keep_blank_values=True)):
        raise ValueError('Private URL parameters cannot enter the learning queue')
    host=parsed.hostname.lower()
    tenant=parsed.path.strip('/').split('/')[0] if host in ('jobs.lever.co','jobs.ashbyhq.com','boards.greenhouse.io','job-boards.greenhouse.io','apply.workable.com','jobs.smartrecruiters.com') else ''
    return host, fingerprint([host,tenant]), fingerprint(canonical_url(url))


def metadata(field):
    allowed={'id','label','context','type','role','adapter','options','constraints','reason_code','suggested_key','history_scope'}
    if not isinstance(field,dict) or set(field)-allowed or not isinstance(field.get('id'),str) or not 1<=len(field['id'])<=100:
        raise ValueError('Invalid unresolved field metadata')
    result={key:clean_metadata(field.get(key,'')) for key in ('label','context','type','role','adapter') if isinstance(field.get(key,''),str)}
    if not result.get('label') or len(result)!=5:
        raise ValueError('Field labels and control metadata are required')
    for key in ('options','constraints'):
        values=field.get(key,[])
        if not isinstance(values,list) or len(values)>50 or not all(value is None or isinstance(value,str) and len(value)<=300 for value in values):
            raise ValueError('Invalid field choices or constraints')
        result[key]=[clean_metadata(value or '') for value in values]
    if 'history_scope' in field:
        scope=field['history_scope']
        if not isinstance(scope,dict) or set(scope)!={'kind','index'} or scope['kind'] not in ('employment','education') or type(scope['index']) is not int or not 1<=scope['index']<=10000:
            raise ValueError('Invalid numbered history scope')
        result['history_scope']=dict(scope)
    return result


def policy(info):
    if info.get('history_scope'):
        return dict(can_map=False,can_answer=False,needs_history=True)
    text=normalized_context([info.get(key,'') for key in ('label','context')])
    protected=bool(SENSITIVE.search(text) or AUTHORIZATION.search(text) or re.search(r'\b(sponsorship|sponsors?|work permit|right to work|referral|certify|declaration|attest|ssn|pan number|company|employer|why|describe|explain|essay|cover letter|tell us)\b',text))
    if re.fullmatch(r'current (?:employer|company)(?: name)?',info['label'].lower()) and not SENSITIVE.search(text) and not AUTHORIZATION.search(text):
        protected=bool(re.search(r'\b(previous|former|prior|past)\b',info.get('context',''),re.I))
    supported=info.get('adapter') in ('input','textarea','select','combobox','dropdown','radio') and info.get('type') not in ('file','checkbox','password','hidden')
    return dict(can_map=supported and not protected,can_answer=supported and not protected and not re.search(r'\b(gpa|cgpa|grade|grading|date|company|employer)\b',text) and info.get('type')!='date')


class FieldLearning:
    def __init__(self,store):
        self.store=store
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS learning_questions (
                    id TEXT PRIMARY KEY, host TEXT, company_scope TEXT, job_scope TEXT,
                    signature TEXT, metadata TEXT, reason TEXT, suggested_key TEXT,
                    seen INTEGER NOT NULL, status TEXT, revision INTEGER NOT NULL, updated REAL);
                CREATE TABLE IF NOT EXISTS learning_rules (
                    id TEXT PRIMARY KEY, question_id TEXT, kind TEXT, payload TEXT, updated REAL);
            ''')

    def question(self,identifier,connection=None):
        if not isinstance(identifier,str) or not re.fullmatch('[a-f0-9]{64}',identifier):raise ValueError('Invalid question identifier')
        if connection is None:
            with self.store.connect() as current:return self.question(identifier,current)
        row=connection.execute('SELECT * FROM learning_questions WHERE id=?',(identifier,)).fetchone()
        if not row:raise ValueError('Question no longer exists; scan again')
        keys=('id','host','company_scope','job_scope','signature','metadata','reason','suggested_key','seen','status','revision','updated')
        result=dict(zip(keys,row));result['metadata']=json.loads(result['metadata']);return result

    def observe(self,url,fields):
        host,company,job=scopes(url)
        if not isinstance(fields,list) or len(fields)>30:raise ValueError('At most 30 unresolved fields per scan')
        output=[]
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            for field in fields:
                info=metadata(field);signature=fingerprint(info);identifier=fingerprint([job,signature])
                suggested=field.get('suggested_key') if field.get('suggested_key') in ALLOWED_KEYS else None
                reason=field.get('reason_code') if field.get('reason_code') in ('needs_user','unsupported_control','missing_profile_value','value_mismatch','unmatched_label','history_review') else 'unmatched_label'
                connection.execute('INSERT INTO learning_questions VALUES (?,?,?,?,?,?,?,?,1,?,1,?) ON CONFLICT(id) DO UPDATE SET seen=seen+1,status="open",updated=excluded.updated',
                                   (identifier,host,company,job,signature,json.dumps(info),reason,suggested,'open',time.time()))
                rule=None
                for kind,scope in (('answer',job),('mapping',company)):
                    row=connection.execute('SELECT id,kind,payload FROM learning_rules WHERE id=?',(fingerprint([kind,scope,signature]),)).fetchone()
                    if row and not info.get('history_scope') and not AUTHORIZATION.search(normalized_context([info.get(key,'') for key in ('label','context')])):rule=dict(id=row[0],kind=row[1],**json.loads(row[2]));break
                if rule and rule['kind']=='mapping' and not suggested:
                    suggested=rule['key'];connection.execute('UPDATE learning_questions SET suggested_key=? WHERE id=?',(suggested,identifier))
                if rule:connection.execute('UPDATE learning_questions SET status="approved" WHERE id=?',(identifier,))
                item=self.question(identifier,connection)
                output.append(dict(field_id=field['id'],question_id=identifier,revision=item['revision'],suggested_key=suggested,can_update_profile=suggested in PROFILE_PATHS and policy(info)['can_map'],rule=rule,**({'history_scope':info['history_scope']} if info.get('history_scope') else {}),**policy(info)))
            connection.execute('DELETE FROM learning_questions WHERE id IN (SELECT id FROM learning_questions WHERE status="open" ORDER BY updated DESC LIMIT -1 OFFSET 2000) AND id NOT IN (SELECT question_id FROM learning_rules)')
        return output

    def approve(self,identifier,revision,kind,value):
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE');question=self.question(identifier,connection)
            if type(revision) is not int or revision!=question['revision']:raise ValueError('Question changed; scan again before approving')
            permission=policy(question['metadata'])
            if kind=='mapping':
                if not permission['can_map'] or value not in ALLOWED_KEYS:raise ValueError('This field cannot learn that profile mapping')
                if value in ('full_time_years','full_time_months') and not re.search(r'full[ -]?time',question['metadata']['label'],re.I):raise ValueError('Experience scope must explicitly mean full-time')
                if value in ('full_time_years','full_time_months'):
                    unit='months?' if value=='full_time_months' else 'years?'
                    if not re.search(unit,question['metadata']['label'],re.I):raise ValueError('Experience units must match')
                payload={'key':value};scope=question['company_scope']
            elif kind=='answer':
                if not permission['can_answer'] or not isinstance(value,str) or not value.strip() or len(value)>300 or any(ord(char)<32 for char in value):raise ValueError('This question needs manual handling, not a reusable answer')
                payload={'answer':value.strip()};scope=question['job_scope']
            else:raise ValueError('Choose mapping or role-specific answer')
            rule_id=fingerprint([kind,scope,question['signature']])
            connection.execute('INSERT OR REPLACE INTO learning_rules VALUES (?,?,?,?,?)',(rule_id,identifier,kind,json.dumps(payload),time.time()))
            connection.execute('UPDATE learning_questions SET status="approved",revision=revision+1 WHERE id=?',(identifier,))
        return dict(id=rule_id,kind=kind,**payload)

    def listing(self):
        with self.store.connect() as connection:
            identifiers=[row[0] for row in connection.execute('SELECT id FROM learning_questions ORDER BY updated DESC LIMIT 100')]
            return [{**self.question(identifier,connection),'rule_ids':[row[0] for row in connection.execute('SELECT id FROM learning_rules WHERE question_id=?',(identifier,))]} for identifier in identifiers]

    def forget(self,rule_id):
        if not isinstance(rule_id,str) or not re.fullmatch('[a-f0-9]{64}',rule_id):raise ValueError('Invalid rule identifier')
        with self.store.connect() as connection:
            row=connection.execute('SELECT question_id FROM learning_rules WHERE id=?',(rule_id,)).fetchone()
            if row:connection.execute('UPDATE learning_questions SET status="open",revision=revision+1 WHERE id=?',(row[0],))
            connection.execute('DELETE FROM learning_rules WHERE id=?',(rule_id,))

    def profile_updated(self,identifier):
        with self.store.connect() as connection:
            connection.execute('UPDATE learning_questions SET status="profile_updated",revision=revision+1 WHERE id=?',(identifier,))

    def missing_value(self,profile,identifier,key,value,revision):
        question=self.question(identifier)
        if not policy(question['metadata'])['can_map'] or key!=question['suggested_key'] or key not in PROFILE_PATHS:
            raise ValueError('Edit this information in your website Profile instead')
        if synced_profile(profile)['revision']!=revision:raise ValueError('Profile changed; refresh before saving')
        if export_apply_profile(profile)['fields'].get(key) not in (None,''):raise ValueError('This profile detail already exists; edit it on the website instead')
        if not isinstance(value,str) or not value.strip() or len(value)>300 or any(ord(character)<32 for character in value):raise ValueError('Enter the missing detail explicitly')
        updated=deepcopy(profile);section,name=PROFILE_PATHS[key]
        if key in ('graduation_year','notice_days','full_time_months'):
            if not re.fullmatch(r'\d+',value):raise ValueError('Enter a non-negative whole number in the stated units')
            value=int(value)
            if key=='graduation_year' and not 1950<=value<=2100:raise ValueError('Enter a valid graduation year')
        elif key in ('gpa','gpa_scale'):value=float(value)
        elif key=='languages':value=[item.strip() for item in value.split(',') if item.strip()]
        updated.setdefault(section,{})[name]=value
        if key=='full_time_months':updated[section]['total_years_experience']=value/12
        if section=='employment' and updated[section].get('status')!='employed':raise ValueError('Confirm employment status on the website first')
        return updated
