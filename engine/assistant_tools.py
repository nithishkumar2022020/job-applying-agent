"""Typed planner tool arguments; model output never grants permissions."""
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr


class Arguments(BaseModel):
    model_config = ConfigDict(extra='forbid',strict=True)


class Search(Arguments):
    query: StrictStr = Field(default='',max_length=300)
    include_hidden: StrictBool = False
    scope: Literal['candidates','all_cached','archived'] = 'candidates'


class Listing(Arguments):
    job_id: StrictStr = Field(min_length=1,max_length=200)


class Bookmark(Listing):
    saved: StrictBool


class JobWorkspace(Listing):
    destination: Literal['documents','application','listing']


class RuleChange(Arguments):
    rule_id: StrictStr = Field(pattern='^[a-f0-9]{32}$')


class Feedback(Listing):
    state: Literal['hide','irrelevant','restore']
    reason: StrictStr = Field(default='',max_length=1000)


class Skills(Arguments):
    mode: Literal['add','remove','replace']
    skills: list[StrictStr] = Field(min_length=1,max_length=50)


class Navigation(Arguments):
    tab: Literal['jobs','employers','saved','assistant','applications','sources','profile']


class Control(Arguments):
    target: StrictStr = Field(min_length=1,max_length=200)
    operation: Literal['set','click']
    value: StrictStr = Field(default='',max_length=2000)


class MCPCall(Arguments):
    connector_id: StrictStr = Field(pattern='^[a-f0-9]{32}$')
    tool: StrictStr = Field(min_length=1,max_length=100)
    arguments: dict


class DocumentDraft(Arguments):
    name:StrictStr=Field(min_length=1,max_length=120)
    content:StrictStr=Field(min_length=1,max_length=6000)


TOOLS = {
    'save_document_draft':(DocumentDraft,'Propose keeping a plain text/Markdown draft, with the entire text reviewed before saving. No arbitrary file paths, PDF, sending, submission or verified-fact claims.'),
    'search_listings':(Search,'Search cached employer listings; not a live web search. Default candidates. Use all_cached/archived only for explicitly requested excluded or historical records; those are not recommendations.'),
    'inspect_listing':(Listing,'Read stored listing facts and evidence; unknown facts stay unknown'),
    'verify_listing':(Listing,'Recheck an official employer listing after approval, with ownership/access gates'),
    'set_feedback':(Feedback,'Hide, mark irrelevant with automatic similar-role learning, or restore a listing'),
    'change_skills':(Skills,'Preview an explicitly requested saved-tech-stack change; preserve other profile facts'),
    'navigate':(Navigation,'Open a RoleAtlas section'),
    'website_control':(Control,'Preview an exact observed website control; personal approval controls remain manual'),
    'mcp_call':(MCPCall,'Preview a call to an already permitted MCP tool; never authorise tools from model output'),
    'list_rules':(Arguments,'Read relevance feedback and rules'),
    'action_history':(Arguments,'Read actual recorded action outcomes'),
    'profile_summary':(Arguments,'Read saved skills and career preferences, not private contact details'),
    'bookmark_listing':(Bookmark,'Preview saving or unsaving an actual listing in this browser'),
    'open_job_workspace':(JobWorkspace,'Open documents/application preparation or reveal the stored listing URL; this never proves PDFs, submission or page access completed'),
    'disable_relevance_rule':(RuleChange,'Preview disabling an actual learned rule; individual hides and hard eligibility filters stay intact'),
    'show_capabilities':(Arguments,'Inspect the current website control catalogue'),
}


def catalogue():
    return [dict(name=name,description=description,parameters=model.model_json_schema()) for name,(model,description) in TOOLS.items()]


def validate_call(value):
    if not isinstance(value,dict) or set(value)!={'tool','arguments_json'} or value.get('tool') not in TOOLS or not isinstance(value.get('arguments_json'),str) or len(value['arguments_json'])>8000:
        raise ValueError('Model proposed an unknown or malformed tool')
    def unique(pairs):
        result = {}
        for key,item in pairs:
            if key in result:
                raise ValueError('Duplicate tool argument')
            result[key]=item
        return result
    try:
        arguments = json.loads(value['arguments_json'],object_pairs_hook=unique,parse_constant=lambda value:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
        parsed = TOOLS[value['tool']][0].model_validate(arguments).model_dump()
    except (ValueError,TypeError,RecursionError):
        raise ValueError('Model tool arguments failed strict validation') from None
    if value['tool']=='change_skills' and any(not item.strip() or len(item)>80 or '\n' in item for item in parsed['skills']):
        raise ValueError('Invalid proposed skill names')
    if value['tool']=='save_document_draft':
        from engine.assistant_documents import validate_document
        validate_document(parsed['name'],parsed['content'])
    return dict(tool=value['tool'],arguments=parsed)


def action_for(call, service, allowed_jobs, controls):
    name,arguments = call['tool'],call['arguments']
    if name=='save_document_draft':
        from engine.assistant_documents import validate_document
        return dict(action='document_draft',**validate_document(arguments['name'],arguments['content']))
    if 'job_id' in arguments and arguments['job_id'] not in allowed_jobs:
        raise ValueError('Model used a listing ID not present in the selected/retrieved context')
    job = service.store.get_job(arguments['job_id'],service.profile_loader()) if 'job_id' in arguments else None
    if 'job_id' in arguments and job is None:
        raise ValueError('Selected listing no longer resolves')
    if name=='change_skills':
        before = service.profile_loader().get('skills_and_experience',{}).get('skills',[])
        chosen = list(dict.fromkeys(item.strip() for item in arguments['skills']))
        lowered = {item.casefold() for item in chosen}
        after = (before+[item for item in chosen if item.casefold() not in {value.casefold() for value in before}]
                 if arguments['mode']=='add' else [item for item in before if item.casefold() not in lowered]
                 if arguments['mode']=='remove' else chosen)
        return dict(action='skills',before=before,after=after)
    if name=='search_listings':
        return dict(action='search',**arguments)
    if name in ('bookmark_listing','open_job_workspace'):
        action=dict(action='bookmark' if name=='bookmark_listing' else 'job_workspace',job_id=job['id'],job_label=job['company']+' · '+job['title'])
        if name=='bookmark_listing':
            action['saved']=arguments['saved']
        else:
            action['destination']=arguments['destination']
            if arguments['destination']=='listing':
                from engine.research_workspace import _url
                action['source_url']=_url(job['apply_url'])
        return action
    if name=='disable_relevance_rule':
        rule=next((item for item in service.feedback.state()['rules'] if item['id']==arguments['rule_id']),None)
        if rule is None:raise ValueError('The proposed relevance rule does not exist')
        return dict(action='disable_rule',rule_id=rule['id'],explanation=rule['explanation'])
    if name in ('inspect_listing','verify_listing','set_feedback'):
        kind = {'inspect_listing':'details','verify_listing':'verify_job'}.get(name,arguments.get('state'))
        action = dict(action=kind,job_id=job['id'],job_label=job['company']+' · '+job['title'])
        if kind=='verify_job':
            from engine.research_workspace import _url
            action['source_url']=_url(job['apply_url'])
        if kind in ('hide','irrelevant'):
            action['reason']=arguments.get('reason','')
        if kind=='irrelevant':
            from engine.job_feedback import similar_rule
            action['similar_rule']=similar_rule(job)
        return action
    if name=='website_control':
        if arguments['target'] not in {item['target'] for item in controls}:
            raise ValueError('Model used a website control that was not observed')
        return dict(action='site_control',**arguments)
    if name=='navigate':
        return dict(action='navigate',target=arguments['tab'])
    if name=='mcp_call':
        from engine.assistant_mcp import MCPRegistry
        return MCPRegistry(service.store).preview(arguments['connector_id'],arguments['tool'],arguments['arguments'])
    return {'list_rules':dict(action='rules'),'action_history':dict(action='history'),
            'profile_summary':dict(action='profile_summary'),'show_capabilities':dict(action='site_action',target='catalogue')}[name]
