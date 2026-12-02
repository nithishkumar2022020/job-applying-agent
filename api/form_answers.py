"""Private answer drafting; no browser execution, paid model calls or submission."""
import asyncio
import json
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, ValidationError
from engine.profile_sync import client_origin


class AnswerField(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    id: StrictStr=Field(min_length=1,max_length=100)
    label: StrictStr=Field(min_length=1,max_length=500)
    context: StrictStr=Field(default='',max_length=500)
    type: StrictStr=Field(default='text',max_length=30)
    required: StrictBool=False
    options: list[StrictStr]=Field(default_factory=list,max_length=50)
    max_length: StrictInt=Field(default=2000,ge=1,le=2000)


class DraftRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    form_url: StrictStr=Field(min_length=1,max_length=2048)
    fields: list[AnswerField]=Field(min_length=1,max_length=30)
    job_id: StrictStr|None=Field(default=None,max_length=100)
    binding_confirmed: StrictBool=False


class ApproveRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    draft_id: StrictStr=Field(min_length=1,max_length=100)
    revision: StrictInt=Field(ge=1)
    field_id: StrictStr=Field(min_length=1,max_length=100)
    answer: StrictStr|None=Field(default=None,max_length=2000)
    truth_confirmed: StrictBool


class ForgetRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    form_url:StrictStr=Field(min_length=1,max_length=2048)


def form_answers_router(factory,pairing):
    router=APIRouter(prefix='/api/agent/answers')
    def access(request):
        origin=request.headers.get('origin');declared=request.headers.get('x-roleatlas-extension')
        caller=client_origin(origin,declared)
        if caller and pairing().authorised(caller,request.headers.get('authorization')):return
        if not declared and origin==str(request.base_url).rstrip('/'):return
        raise HTTPException(403,'Use the local dashboard or paired extension')
    async def payload(request,model):
        access(request);content=bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content)>40000:raise HTTPException(413,'Answer request exceeds the local metadata limit')
        try:return model.model_validate(json.loads(content))
        except (ValueError,ValidationError,TypeError):raise HTTPException(422,'Invalid answer draft metadata or approval') from None
    async def run(function,*args):
        try:return await asyncio.to_thread(function,*args)
        except ValueError as error:raise HTTPException(409,str(error)) from None
    @router.post('/draft')
    async def draft(request:Request):
        value=await payload(request,DraftRequest)
        return await run(factory().create,value.form_url,[field.model_dump() for field in value.fields],value.job_id,value.binding_confirmed)
    @router.post('/approve')
    async def approve(request:Request):
        value=await payload(request,ApproveRequest)
        return await run(factory().approve,value.draft_id,value.revision,value.field_id,value.answer,value.truth_confirmed)
    @router.get('/draft/{identifier}')
    async def get(identifier:str,request:Request):
        access(request);return await run(factory().get,identifier)
    @router.post('/forget')
    async def forget(request:Request):
        value=await payload(request,ForgetRequest)
        return await run(factory().forget,value.form_url)
    return router
