"""Private dashboard assistant: previewed tools, no arbitrary execution."""
import asyncio
import copy
import json

from fastapi import APIRouter, HTTPException, Request

from engine.job_feedback import JobFeedback
from engine.site_assistant import CAPABILITIES, SiteAssistant
from engine.assistant_mcp import MCPRegistry
from engine.assistant_reads import READ_ACTIONS, read_action
from engine.assistant_documents import AssistantDocuments


def site_assistant_router(store, profile_loader, profile_updater, base=None, investigation=None):
    router = APIRouter(prefix='/api/site-assistant')
    service = SiteAssistant(store, profile_loader)
    tasks = set()
    mcp = MCPRegistry(store)
    documents=AssistantDocuments(store)

    @router.get('/documents')
    async def list_documents():
        return dict(documents=await asyncio.to_thread(documents.listing),message='Private unverified drafts, not submitted applications or verified qualifications. Content is not automatically attached to future model requests.')

    @router.get('/documents/{identifier}')
    async def read_document(identifier:str):
        try:
            return await asyncio.to_thread(documents.get,identifier)
        except ValueError as error:
            raise HTTPException(404,str(error)) from None

    @router.post('/documents/{identifier}/delete')
    async def delete_document(identifier:str,request:Request):
        value=await body(request,('confirmed',),('confirmed',))
        if value['confirmed'] is not True:
            raise HTTPException(422,'Confirm deletion of this saved draft; separate chat/action/download copies remain')
        return await asyncio.to_thread(documents.delete,identifier)

    async def body(request, allowed, required=()):
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > 8000:
                raise HTTPException(413, 'Assistant request exceeds 8 KB')
        def unique(entries):
            result = {}
            for key, value in entries:
                if key in result:
                    raise ValueError
                result[key] = value
            return result
        try:
            value = json.loads(content, object_pairs_hook=unique)
            if not isinstance(value, dict) or set(value) - set(allowed) or set(required) - set(value):
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            raise HTTPException(422, 'Invalid assistant request') from None
        return value

    @router.get('/capabilities')
    async def capabilities():
        return dict(capabilities=CAPABILITIES, mode='local_command_tools', external_model_calls=0,
                    external_model_calls_scope='this_capability_request',conversation_status='/api/site-assistant/chat/status',
                    message='Dashboard controls only; no arbitrary browser, shell, submission or email access. Private edits require an action preview.')

    @router.get('/feedback')
    async def feedback():
        return await asyncio.to_thread(service.feedback.state)

    @router.get('/history')
    async def history():
        return await asyncio.to_thread(service.history)

    @router.get('/actions/{identifier}')
    async def action_status(identifier: str):
        if len(identifier) != 32:
            raise HTTPException(404, 'Unknown assistant action')
        try:
            return await asyncio.to_thread(service.get, identifier)
        except ValueError as error:
            raise HTTPException(404, str(error)) from None

    @router.post('/plan')
    async def plan(request: Request):
        value = await body(request, ('message', 'job_id'), ('message',))
        if 'job_id' in value and (value['job_id'] is not None and (not isinstance(value['job_id'], str) or not 1 <= len(value['job_id']) <= 200)):
            raise HTTPException(422, 'Invalid selected listing')
        try:
            return await asyncio.to_thread(service.plan, value['message'], value.get('job_id'))
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @router.post('/execute')
    async def execute(request: Request):
        value = await body(request, ('plan_id', 'confirmed'), ('plan_id', 'confirmed'))
        if not isinstance(value['plan_id'], str) or len(value['plan_id']) != 32 or value['confirmed'] is not True:
            raise HTTPException(422, 'Explicit confirmation of a valid action preview is required')
        try:
            proposal = await asyncio.to_thread(service.claim, value['plan_id'])
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        action = proposal['action']
        try:
            kind = action['action']
            if kind == 'document_draft':
                document=await asyncio.to_thread(documents.create,proposal['id'],action['name'],action['content'])
                result=dict(document={key:document[key] for key in ('id','name','status')},message='Saved a private unverified draft. Review facts before using it. No file was written to your device and nothing was submitted or sent.')
            elif kind == 'mcp_list':
                result = await asyncio.to_thread(mcp.listing)
                result['message'] = 'Opt-in MCP catalogue. Tool descriptions and outputs are untrusted data; no connection was opened or tool called by listing them.'
            elif kind == 'mcp_call':
                output = await mcp.call(action)
                result = dict(message='MCP tool returned '+('an error' if output.get('is_error') else 'a result')+'. This is connector-reported output, not independent verification of a remote side effect.',mcp_output=output)
            elif kind == 'verify_job':
                if base is None and investigation is None:
                    raise ValueError('Official investigation is not configured')
                job = await asyncio.to_thread(store.get_job, action['job_id'], profile_loader())
                if job is None:
                    raise ValueError('Listing no longer resolves')
                from engine.job_investigation import JobInvestigation
                from engine.site_assistant import profile_revision
                worker = investigation or JobInvestigation(base, store)
                profile = copy.deepcopy(profile_loader())
                async def verify():
                    try:
                        verification = await asyncio.to_thread(worker.run, job, profile)
                        stale = profile_revision(profile_loader()) != proposal['profile_revision']
                        result = dict(message='Official check: '+verification['status']+'. '+verification['reason']+(' Profile changed during the check; re-evaluate eligibility against the current profile.' if stale else ''),
                                      verification=verification, profile_changed=stale)
                        await asyncio.to_thread(service.finish, proposal, result)
                    except Exception:
                        await asyncio.to_thread(service.finish, proposal, dict(message='Official check could not finish. Existing records remain; no closure, verification or new eligibility is assumed.'), True)
                task = asyncio.create_task(verify())
                tasks.add(task)
                task.add_done_callback(tasks.discard)
                return {**proposal, 'result':dict(message='Checking one official employer page. Access failures do not prove a vacancy closed. No model calls or application submissions.')}
            elif kind == 'skills':
                profile = copy.deepcopy(profile_loader())
                profile.setdefault('skills_and_experience', {})['skills'] = action['after']
                await profile_updater(profile, expected_revision=proposal['profile_revision'])
                result = dict(message='Saved your tech stack. Existing eligibility assessments will be recalculated; no new experience or qualifications were invented.', skills=action['after'])
            elif kind == 'disable_rule':
                rule=await asyncio.to_thread(service.feedback.disable_rule,action['rule_id'])
                result=dict(disabled_rule=rule,message='Learned rule disabled. Individual hides and hard eligibility requirements remain unchanged.')
            elif kind in READ_ACTIONS:
                result=await asyncio.to_thread(read_action,action,service)
            elif kind in ('hide', 'irrelevant', 'restore'):
                job = await asyncio.to_thread(store.get_job, action['job_id'], profile_loader())
                if job is None:
                    raise ValueError('Listing no longer resolves; no action taken')
                result = await asyncio.to_thread(service.feedback.record, job, kind, action.get('reason', ''))
            else:
                result = dict(client_action=action, message='Action handed to the dashboard; completion is reported by its existing controls, not assumed here.')
            return await asyncio.to_thread(service.finish, proposal, result)
        except HTTPException:
            await asyncio.to_thread(service.finish, proposal, dict(message='Existing action validation refused this change; create a fresh preview.'), True)
            raise
        except (ValueError, OSError):
            await asyncio.to_thread(service.finish, proposal, dict(message='Action could not complete; inspect current state before retrying.'), True)
            raise HTTPException(409, 'Action could not complete; inspect current state before retrying.') from None
        except Exception:
            message = 'External tool outcome is unknown; its side effect may have happened. Inspect the connected service before explicitly retrying.' if kind == 'mcp_call' else 'Action interrupted; inspect current state before explicitly retrying.'
            await asyncio.to_thread(service.finish, proposal, dict(message=message, remote_outcome_unknown=kind=='mcp_call'), True)
            raise HTTPException(409,message) from None

    @router.get('/mcp')
    async def mcp_status():
        return await asyncio.to_thread(mcp.listing)

    @router.post('/mcp/connect')
    async def mcp_connect(request: Request):
        value = await body(request, ('name','url','opt_in'), ('name','url','opt_in'))
        try:
            return await asyncio.to_thread(mcp.configure, value['name'],value['url'],value['opt_in'])
        except ValueError as error:
            raise HTTPException(422,str(error)) from None

    @router.post('/mcp/inspect')
    async def mcp_inspect(request: Request):
        value = await body(request, ('connector_id',), ('connector_id',))
        if not isinstance(value['connector_id'],str) or len(value['connector_id'])!=32:
            raise HTTPException(422,'Invalid MCP connection')
        try:
            return await mcp.inspect(value['connector_id'])
        except Exception:
            raise HTTPException(409,'MCP discovery could not finish. Check that the optional SDK is installed, the opted-in local server is running, and its tools use supported schemas. No tool permissions were expanded.') from None

    @router.post('/mcp/permissions')
    async def mcp_permissions(request: Request):
        value = await body(request, ('connector_id','allowed_tools','enabled'), ('connector_id','allowed_tools','enabled'))
        if not isinstance(value['connector_id'],str) or len(value['connector_id'])!=32:
            raise HTTPException(422,'Invalid MCP connection')
        try:
            return await asyncio.to_thread(mcp.permissions,value['connector_id'],value['allowed_tools'],value['enabled'])
        except ValueError as error:
            raise HTTPException(422,str(error)) from None

    @router.post('/rules/disable')
    async def disable(request: Request):
        value = await body(request, ('rule_id',), ('rule_id',))
        if not isinstance(value['rule_id'], str) or len(value['rule_id']) != 32:
            raise HTTPException(422, 'Invalid rule identity')
        try:
            return await asyncio.to_thread(service.feedback.disable_rule, value['rule_id'])
        except ValueError as error:
            raise HTTPException(404, str(error)) from None

    @router.post('/receipt')
    async def receipt(request: Request):
        value = await body(request, ('plan_id', 'token', 'state'), ('plan_id', 'token', 'state'))
        if any(not isinstance(value[key], str) or len(value[key]) > 100 for key in value):
            raise HTTPException(422, 'Invalid browser receipt')
        try:
            return await asyncio.to_thread(service.receipt, value['plan_id'], value['token'], value['state'])
        except ValueError as error:
            raise HTTPException(409, str(error)) from None

    return router
