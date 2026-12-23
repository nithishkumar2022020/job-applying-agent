"""Private conversation API; LLM planning never executes a proposed action."""
import asyncio
import json

from fastapi import APIRouter, HTTPException, Request

from engine.assistant_chat import AssistantChat
from engine.assistant_model import ModelUnavailable


def assistant_chat_router(store,profile_loader,provider=None,clock=None):
    router=APIRouter(prefix='/api/site-assistant/chat')
    chat=AssistantChat(store,profile_loader,provider,clock)
    tasks=set()

    async def payload(request,allowed,required=()):
        data=bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data)>64000:
                raise HTTPException(413,'Conversation request exceeds 64 KB')
        def unique(pairs):
            value={}
            for key,item in pairs:
                if key in value:
                    raise ValueError
                value[key]=item
            return value
        try:
            value=json.loads(data or b'{}',object_pairs_hook=unique)
            if not isinstance(value,dict) or set(value)-set(allowed) or set(required)-set(value):
                raise ValueError
            return value
        except (ValueError,TypeError,RecursionError):
            raise HTTPException(422,'Invalid conversation request') from None

    async def run(function,*args,**kwargs):
        try:
            return await asyncio.to_thread(function,*args,**kwargs)
        except ModelUnavailable as error:
            raise HTTPException(409,str(error)) from None
        except ValueError as error:
            raise HTTPException(422,str(error)) from None

    @router.get('/status')
    async def status():
        return await run(chat.status)

    @router.post('/settings')
    async def configure(request:Request):
        return await run(chat.configure,await payload(request,('enabled','provider','model','billing_disabled_confirmed','sharing_confirmed','automatic_local_reads')))

    @router.get('/conversations')
    async def listing():
        return await run(chat.listing)

    @router.post('/conversations')
    async def create(request:Request):
        await payload(request,())
        return await run(chat.create)

    @router.get('/conversations/{identifier}')
    async def get(identifier:str):
        return await run(chat.get,identifier)

    @router.delete('/conversations/{identifier}')
    async def delete(identifier:str):
        return await run(chat.delete,identifier)

    @router.post('/conversations/{identifier}/messages')
    async def message(identifier:str,request:Request):
        value=await payload(request,('request_id','message','job_id','controls','attachments','view_context'),('request_id','message'))
        if value.get('job_id') is not None and (not isinstance(value['job_id'],str) or len(value['job_id'])>200):
            raise HTTPException(422,'Invalid selected job reference')
        return await run(chat.message,identifier,value['request_id'],value['message'],value.get('job_id'),value.get('controls'),attachments=value.get('attachments'),view_context=value.get('view_context'))

    @router.post('/conversations/{identifier}/start')
    async def start(identifier:str,request:Request):
        value=await payload(request,('request_id','message','job_id','controls','attachments','view_context'),('request_id','message'))
        if value.get('job_id') is not None and (not isinstance(value['job_id'],str) or len(value['job_id'])>200):
            raise HTTPException(422,'Invalid selected job reference')
        queued=await run(chat.enqueue,identifier,value['request_id'],value['message'],value.get('job_id'),value.get('controls'),value.get('attachments'),value.get('view_context'))
        if queued['created']:
            task=asyncio.create_task(asyncio.to_thread(chat.run_request,identifier,value['request_id']))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        return queued

    @router.get('/conversations/{identifier}/requests/{request_id}')
    async def progress(identifier:str,request_id:str):
        return await run(chat.request_status,identifier,request_id)

    @router.post('/conversations/{identifier}/cancel')
    async def cancel(identifier:str,request:Request):
        value=await payload(request,('request_id',),('request_id',))
        if not isinstance(value['request_id'],str) or len(value['request_id'])>80:
            raise HTTPException(422,'Invalid request reference')
        return await run(chat.cancel_request,identifier,value['request_id'])

    @router.post('/conversations/{identifier}/prepare')
    async def prepare(identifier:str,request:Request):
        value=await payload(request,('turn_id','step'),('turn_id','step'))
        return await run(chat.prepare,identifier,value['turn_id'],value['step'])

    return router
