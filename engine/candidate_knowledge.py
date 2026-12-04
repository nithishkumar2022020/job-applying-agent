"""Provider-independent, derived candidate graph; canonical stores stay authoritative."""
import re

from engine.application_documents import digest
from engine.apply_profile import export_apply_profile
from engine.candidate_facts import answer_facts
from engine.profile_records import validate_history


PROFILE_FIELDS={
    'personal':('full_name','first_name','middle_name','last_name','email','phone','phone_country_code','city','state','country','postal_code','address_line1','address_line2','languages'),
    'socials':('portfolio','linkedin','github'),
    'education':('institution','degree','field_of_study','graduation_year','gpa','gpa_scale'),
    'career_details':('current_notice_period_days','available_start_date','current_ctc_inr','expected_ctc_inr','expected_compensation','target_roles','preferred_work_types','excluded_states','minimum_ctc_inr','salary_floor_exempt_categories'),
    'employment':('status','current_employer','current_job_title'),
    'skills_and_experience':('full_time_months','internship_months_minimum','skills'),
    'work_authorization':('authorized_to_work','authorized_countries','requires_sponsorship_now','requires_sponsorship_future','sponsorship_scope_countries'),
}
PRIVATE={'email','phone','postal_code','address_line1','address_line2'}
REVIEW={'current_ctc_inr','expected_ctc_inr','expected_compensation','gpa','gpa_scale','authorized_to_work','authorized_countries','requires_sponsorship_now','requires_sponsorship_future','sponsorship_scope_countries'}
ALIASES={'notice_days':'current_notice_period_days','portfolio_url':'portfolio','school':'institution','major':'field_of_study','current_ctc':'current_ctc_inr'}
QUESTIONS={'first name':'first_name','last name':'last_name','full name':'full_name','email':'email','phone':'phone','phone number':'phone','city':'city','current city':'city','location city':'city','country':'country','portfolio':'portfolio','portfolio url':'portfolio','linkedin':'linkedin','github':'github','degree':'degree','institution':'institution','school or university':'institution','graduation year':'graduation_year','field of study':'field_of_study','notice period days':'current_notice_period_days','months of full time experience':'full_time_months'}


def normalized(value):
    return ' '.join(re.findall(r'[a-z0-9]+',str(value).lower()))


class CandidateKnowledge:
    def __init__(self,profile,inventory):
        self.profile,self.inventory=profile,inventory

    def graph(self,include_private=False):
        profile=self.profile();inventory=self.inventory();history=validate_history(profile.get('application_history',{}))
        nodes=[dict(id='candidate',type='person')];edges=[];assertions=[];unknowns=[]
        def add(identifier,subject,predicate,value,source,status='candidate_saved',record_id=None):
            if value is None or value=='' or value==[]:
                unknowns.append(dict(subject=subject,predicate=predicate,record_id=record_id));return
            sensitivity='private' if predicate in PRIVATE else 'review_required' if predicate in REVIEW or source.get('kind')=='approved_answer' else 'professional'
            if sensitivity in ('private','review_required') and not include_private:return
            assertion=dict(id=identifier,subject=subject,predicate=predicate,value=value,source=source,status=status,sensitivity=sensitivity,requires_review=sensitivity=='review_required')
            if record_id:assertion['record_id']=record_id
            assertions.append(assertion);nodes.append(dict(id=identifier,type='fact',predicate=predicate))
            edges.append(dict(subject=subject,predicate='has_fact',object=identifier))
        for section,keys in PROFILE_FIELDS.items():
            values=profile.get(section,{})
            for key in keys:
                if section=='employment' and key!='status' and values.get('status')!='employed':continue
                add('profile:'+section+'.'+key,'candidate',key,values.get(key),dict(kind='saved_profile',key=section+'.'+key))
        exported=export_apply_profile(profile)['fields']
        if 'full_time_years' in exported:
            add('derived:full_time_years','candidate','full_time_years',float(exported['full_time_years']),dict(kind='explicit_unit_conversion',key='skills_and_experience.full_time_months'),status='derived')
        for kind,records in history.items():
            for record in records:
                if not record['confirmed']:continue
                subject='record:'+kind+':'+record['id'];nodes.append(dict(id=subject,type=kind,record_id=record['id']))
                edges.append(dict(subject='candidate',predicate='held_role' if kind=='employment' else 'studied',object=subject))
                organisation=record.get('company' if kind=='employment' else 'institution')
                entity='organisation:'+digest(normalized(organisation))[:24]
                if not any(node['id']==entity for node in nodes):nodes.append(dict(id=entity,type='organisation',name=organisation))
                edges.append(dict(subject=subject,predicate='at_organisation',object=entity))
                for key in ('company','title','institution','degree','field_of_study','start_month','end_month','employment_type','current','location','city','state','country','description','gpa','gpa_scale'):
                    if key in record or key in ('start_month','end_month'):
                        add('history:'+kind+':'+record['id']+':'+key,subject,key,record.get(key),dict(kind='confirmed_history',record_id=record['id']),status='confirmed',record_id=record['id'])
        evidence=answer_facts(profile,inventory)
        for fact in evidence:
            identifier='evidence:'+digest(fact)[:32]
            if not any(node['id']==identifier for node in nodes):nodes.append(dict(id=identifier,type='evidence',kind=fact['kind'],fact_id=fact['id']))
            edges.append(dict(subject='candidate',predicate='has_evidence',object=identifier))
        for skill in profile.get('skills_and_experience',{}).get('skills',[])[:60]:
            if not isinstance(skill,str) or not skill.strip():continue
            identifier='skill:'+digest(normalized(skill))[:24]
            if not any(node['id']==identifier for node in nodes):nodes.append(dict(id=identifier,type='skill',name=skill))
            edges.append(dict(subject='candidate',predicate='lists_skill',object=identifier))
            for fact in evidence:
                if fact['kind']=='project' and re.search(r'(?<!\w)'+re.escape(skill)+r'(?!\w)',fact['text'],re.I):edges.append(dict(subject='evidence:'+digest(fact)[:32],predicate='mentions_skill',object=identifier))
        result=dict(schema_version=1,nodes=nodes,edges=edges,assertions=assertions,answer_facts=evidence,unknowns=unknowns,
                    source_revision=digest(dict(profile=profile,inventory=inventory)),
                    pending_inventory_count=sum(fact.get('confirmed') is not True and not fact.get('superseded') for fact in inventory.get('facts',[])),
                    policy=dict(closed_world_negatives=False,internships_add_to_full_time=False,external_model_calls=0,automatic_submission=False),
                    private_values_included=include_private)
        result['revision']=digest(result)
        return result

    def query(self,key=None,question=None,record_id=None,country=None,employer=None,include_private=False):
        graph=self.graph(include_private)
        key=ALIASES.get(key,key) if key else QUESTIONS.get(normalized(question))
        result=dict(state='unknown',answer=None,assertion_ids=[],knowledge_revision=graph['revision'],requires_review=True,external_model_calls=0)
        if key=='worked_at':
            if not employer:return dict(result,question='Which employer are you asking about?')
            hits=[item for item in graph['assertions'] if item['predicate']=='company' and normalized(item['value'])==normalized(employer)]
            if hits:return dict(result,state='proposed',answer=True,assertion_ids=[item['id'] for item in hits],reason='Positive confirmed employment record; no negative inference from absence')
            return dict(result,question='Have you worked at '+employer+' before? Absence from saved history does not prove No.')
        if not key:
            terms=set(normalized(question or '').split())-{'the','a','an','your','you','what','is','are','of','to','and','in'}
            relevant=sorted(graph['answer_facts'],key=lambda fact:-len(terms&set(normalized(fact['text']).split())))
            relevant=[fact for fact in relevant if terms&set(normalized(fact['text']).split())][:8]
            return dict(result,question='Please confirm the answer to: '+(question or 'this question'),supporting_facts=relevant,reason='Related facts are context, not proof of the requested answer')
        if key in PRIVATE|REVIEW and not include_private:return dict(result,state='withheld',reason='Request private or screening facts explicitly through the authorised local interface; fresh review still applies')
        subjects=None
        if record_id:
            records=[node for node in graph['nodes'] if node['type'] in ('employment','education') and (node['id']==record_id or node.get('record_id')==record_id)]
            if len(records)>1:return dict(result,state='needs_clarification',question='This record ID occurs in multiple categories. Use its complete graph node ID.')
            subjects={node['id'] for node in records}
        current_keys=set(PROFILE_FIELDS['personal'])|set(PROFILE_FIELDS['employment'])|set(PROFILE_FIELDS['career_details'])|set(PROFILE_FIELDS['work_authorization'])|set(PROFILE_FIELDS['skills_and_experience'])|{'full_time_years'}
        hits=[item for item in graph['assertions'] if item['predicate']==key and (item['subject'] in subjects if subjects is not None else item['subject']=='candidate' if key in current_keys else True)]
        if key in ('authorized_to_work','requires_sponsorship_now','requires_sponsorship_future'):
            scope='authorized_countries' if key=='authorized_to_work' else 'sponsorship_scope_countries'
            countries=next((item['value'] for item in graph['assertions'] if item['predicate']==scope and item['subject']=='candidate'),[])
            if not country or normalized(country) not in {normalized(value) for value in countries}:
                return dict(result,question='Please confirm the '+key+' answer for the application country.',reason='No matching explicit country scope')
        values={digest(normalized(item['value']) if isinstance(item['value'],str) else item['value']) for item in hits}
        if len(values)>1:return dict(result,state='needs_clarification',assertion_ids=[item['id'] for item in hits],question='Multiple saved values match '+key+'. Specify the record or resolve the conflicting facts.')
        if not hits:return dict(result,question='Please provide or confirm '+key+'. No value was inferred.')
        return dict(result,state='proposed',answer=hits[0]['value'],assertion_ids=[item['id'] for item in hits],sources=[item['source'] for item in hits],reason='Retrieved from current candidate-saved or confirmed records; proposal is not entry approval')
