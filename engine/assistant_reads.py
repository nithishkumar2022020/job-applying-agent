"""Shared local read tools. No networking, profile mutation or MCP invocation."""
from engine.job_feedback import JobFeedback

READ_ACTIONS=frozenset(('details','search','rules','history','profile_summary'))
READ_TOOLS=frozenset(('inspect_listing','search_listings','list_rules','action_history','profile_summary'))


def read_action(action,service):
    store,profile_loader=service.store,service.profile_loader
    kind=action['action']
    if kind not in READ_ACTIONS:
        raise ValueError('This action is not an automatic local read')
    if kind=='details':
        job=store.get_job(action['job_id'],profile_loader())
        if job is None:
            raise ValueError('Listing no longer resolves')
        job={**job,'user_feedback':JobFeedback.effect(job,service.feedback.state())}
        return dict(job=job,message='Stored employer evidence only. Missing or stale facts are not independently verified by this answer.')
    if kind=='search':
        scope=action.get('scope','candidates')
        if scope=='candidates':
            source=store.snapshot(profile_loader())
        elif scope in ('all_cached','archived'):
            records=store._records(profile_loader())
            source=dict(jobs=[job for job in records if scope!='archived' or not job.get('active')],counts={})
        else:
            raise ValueError('Unknown search scope')
        snapshot=service.feedback.snapshot(source,action['include_hidden'])
        query=action['query'].casefold()
        jobs=[job for job in snapshot['jobs'] if (not action.get('only_hidden') or job['user_feedback']['hidden']) and
              (not query or query in ' '.join([job['company'],job['title'],*(job.get('matched_skills') or [])]).casefold())]
        result=dict(jobs=jobs[:30],total=len(jobs),scope=scope,message='Cached employer listings; this is not a new web search.'+(' Historical/excluded records are included for retrieval, not as current eligible recommendations.' if scope!='candidates' else ''))
        if action['include_hidden']:
            result['rules']=service.feedback.state()['rules']
        return result
    if kind=='rules':
        return service.feedback.state()
    if kind=='history':
        return dict(history=service.history(),message='Recorded assistant actions; browser handoffs are not proof of downstream completion.')
    profile=profile_loader()
    return dict(message='Saved profile facts only; no contact details or document contents.',
                skills=profile.get('skills_and_experience',{}).get('skills',[]),
                full_time_months=profile.get('skills_and_experience',{}).get('full_time_months'),
                education={key:profile.get('education',{}).get(key) for key in ('degree','field_of_study','graduation_year')},
                preferences={key:profile.get('career_details',{}).get(key) for key in ('preferred_work_types','excluded_states','minimum_ctc_inr','maximum_required_years','target_roles')})


def model_observation(call,result):
    value=dict(tool=call['tool'],status='completed',message=result.get('message',''),untrusted_data=True)
    if 'jobs' in result:
        value['jobs']=[{key:job.get(key) for key in ('id','title','company','location','status','active','closure_reason','minimum_years','work_mode','annual_salary_inr','warnings','inclusion_reason')} for job in result['jobs'][:10]]
        value['total']=result['total']
        value['scope']=result.get('scope','candidates')
    if 'job' in result:
        job=result['job']
        value['job']={key:job.get(key) for key in ('id','title','company','location','status','active','closure_reason','minimum_years','work_mode','annual_salary_inr','matched_skills','reasons','warnings','apply_url','freshness')}
        if value['job'].get('apply_url'):
            try:
                from engine.research_workspace import _url
                value['job']['apply_url']=_url(value['job']['apply_url'])
            except ValueError:
                value['job']['apply_url']=None
        value['description_excerpt']=(job.get('description') or '')[:6000]
        value['evidence']=[{**item,'excerpt':str(item.get('excerpt',''))[:600]} for item in job.get('evidence',[])[:6]]
    if call['tool']=='profile_summary':
        value['saved_profile_facts']={key:result.get(key) for key in ('skills','full_time_months','education','preferences')}
    if call['tool']=='action_history':
        value['history']=[dict(action=item['action']['action'],status=item['status'],message=item.get('message','')) for item in result.get('history',[])[:12]]
    if call['tool']=='list_rules':
        value['rules']=[{key:item.get(key) for key in ('id','kind','value','company','explanation','active')} for item in result.get('rules',[])[:20]]
    return value
