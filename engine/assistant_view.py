"""User-approved public search-view context, not unrestricted form-value access."""
from typing import Annotated,Literal

from pydantic import BaseModel,ConfigDict,Field,StrictBool,StrictInt,StrictStr,ValidationError


class ViewValue(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


Name=Annotated[StrictStr,Field(min_length=1,max_length=200)]


class SearchFilters(ViewValue):
    query:StrictStr=Field(max_length=300)
    categories:list[Name]=Field(max_length=100)
    states:list[Name]=Field(max_length=100)
    modes:list[Literal['onsite','hybrid','unknown','remote']]=Field(max_length=4)
    status:Literal['candidates','shortlisted','review','all']
    region:Literal['all','north']
    experience:Literal['0.5','1','2','all']
    unknownExperience:StrictBool
    unknownSalary:StrictBool
    salaryException:StrictBool
    track:Literal['all','genai_stack','graduate_technical']
    confirmedFit:StrictBool
    freshness:Literal['all','verified','review']


class SearchView(ViewValue):
    share_confirmed:StrictBool
    tab:Literal['jobs','employers','saved','assistant','applications','sources','profile']
    view_mode:Literal['list','map']
    visible_job_ids:list[Name]=Field(max_length=20)
    rendered_row_count:StrictInt=Field(ge=0,le=100000)
    applied_filters:SearchFilters
    pending_filters:SearchFilters
    sort:Literal['priority','fit','recent']
    company_scope:StrictStr|None=Field(max_length=200)
    show_applied:StrictBool


def validate_view(value):
    if value is None:
        return None
    try:
        parsed=SearchView.model_validate(value)
    except (ValidationError,ValueError,TypeError):
        raise ValueError('Invalid search-view context; share only the explicitly previewed public search state') from None
    if parsed.share_confirmed is not True:
        raise ValueError('Search-view sharing requires explicit approval for this request')
    if len(set(parsed.visible_job_ids))!=len(parsed.visible_job_ids) or parsed.rendered_row_count<len(parsed.visible_job_ids):
        raise ValueError('Search-view listing references must be unique and consistent with the rendered count')
    return parsed.model_dump()


def resolve_view(value,service):
    if value is None:
        return None,set()
    result={key:item for key,item in value.items() if key not in ('visible_job_ids','share_confirmed')}
    result.update(untrusted_data=True,scope='current_request_browser_snapshot',
                  result_scope=('Saved-list' if value['tab']=='saved' else 'Job-list')+' rows in page order; not the map viewport, all cached jobs or a live employer check.',
                  rows_truncated=value['rendered_row_count']>len(value['visible_job_ids']),jobs=[],unresolved_ids=[])
    known=set()
    profile=service.profile_loader()
    feedback=service.feedback.state()
    for identifier in value['visible_job_ids']:
        job=service.store.get_job(identifier,profile)
        if job is None:
            result['unresolved_ids'].append(identifier)
            continue
        if job['id'] in known:
            result.setdefault('duplicate_aliases',[]).append(identifier)
            continue
        projected={key:job.get(key) for key in ('id','title','company','location','status','active','minimum_years','work_mode')}
        warnings=job.get('warnings') or []
        projected['warnings']=[str(item)[:200] for item in warnings[:3]]
        projected['warnings_truncated']=len(warnings)>3 or any(len(str(item))>200 for item in warnings[:3])
        projected['matched_skills']=(job.get('matched_skills') or [])[:10]
        projected['user_feedback']=service.feedback.effect(job,feedback)
        result['jobs'].append(projected)
        known.add(job['id'])
    return result,known
