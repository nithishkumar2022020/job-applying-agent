"""Provider-independent candidate fact blocks for grounded answer contexts."""
from engine.application_documents import profile_digest
from engine.apply_profile import export_apply_profile
from engine.profile_records import validate_history


def answer_facts(profile,inventory):
    facts=[]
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
    return facts
