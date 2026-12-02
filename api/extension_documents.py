"""Paired, private approved-PDF delivery; no export files or remote document URLs."""
import asyncio
import json
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import Response
from pydantic import BaseModel,ConfigDict,Field,ValidationError
from engine.profile_sync import client_origin


class ApplicationRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    form_url:str=Field(min_length=1,max_length=2048)


class BindRequest(ApplicationRequest):
    draft_id:str=Field(min_length=1,max_length=100)
    approved:bool


class FileRequest(ApplicationRequest):
    approval_id:str=Field(min_length=1,max_length=300)
    variant:str=Field(min_length=1,max_length=30)


def extension_documents_router(factory,pairing):
    router=APIRouter(prefix='/api/extension-documents')
    async def payload(request,model):
        origin=request.headers.get('origin');declared=request.headers.get('x-roleatlas-extension');caller=client_origin(origin,declared)
        if not (caller and pairing().authorised(caller,request.headers.get('authorization'))) and not (not declared and origin==str(request.base_url).rstrip('/')):
            raise HTTPException(403,'Connect your extension or use the private local dashboard')
        content=bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content)>6000:raise HTTPException(413,'Document selection metadata too large')
        try:return model.model_validate(json.loads(content))
        except (ValueError,ValidationError,TypeError):raise HTTPException(422,'Invalid document selection; credentials, file paths and PDF bytes are not accepted') from None
    async def run(method,*args):
        try:return await asyncio.to_thread(method,*args)
        except (ValueError,OSError) as error:raise HTTPException(409,str(error) if isinstance(error,ValueError) else 'Approved document unavailable; review it on the local website') from None
    @router.post('/catalogue')
    async def catalogue(request:Request):
        value=await payload(request,ApplicationRequest)
        return await run(factory().for_application,value.form_url)
    @router.post('/bind')
    async def bind(request:Request):
        value=await payload(request,BindRequest)
        return await run(factory().bind_application,value.draft_id,value.form_url,value.approved)
    @router.post('/file')
    async def file(request:Request):
        value=await payload(request,FileRequest)
        content,metadata=await run(factory().approved_download,value.approval_id,value.form_url,value.variant)
        return Response(content,media_type='application/pdf',headers={'Cache-Control':'no-store','Content-Disposition':'attachment; filename="'+metadata['filename']+'"','X-Content-Type-Options':'nosniff'})
    return router
