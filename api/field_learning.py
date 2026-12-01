import json
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from engine.profile_sync import client_origin, synced_profile


def learning_router(service,pairing,load_profile,save_profile):
    router=APIRouter(prefix='/api/learning')
    def access(request):
        origin=request.headers.get('origin');declared=request.headers.get('x-roleatlas-extension')
        if origin or declared:
            caller=client_origin(origin,declared)
            if caller and pairing().authorised(caller,request.headers.get('authorization')):return
            if not declared and origin==str(request.base_url).rstrip('/'):return
            raise HTTPException(403,'Connect your extension to the local website first')
        if request.method!='GET':raise HTTPException(403,'Local dashboard or paired extension approval is required')
    async def body(request,allowed,required):
        access(request);content=bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content)>48000:raise HTTPException(413,'Learning request too large')
        try:
            value=json.loads(content)
            if not isinstance(value,dict) or set(value)-set(allowed) or set(required)-set(value):raise ValueError
            return value
        except (ValueError,TypeError):raise HTTPException(422,'Invalid learning request') from None
    def response(value):return JSONResponse(value,headers={'Cache-Control':'no-store'})
    @router.post('/observe')
    async def observe(request:Request):
        value=await body(request,('job_url','fields'),('job_url','fields'))
        try:return response(dict(questions=service().observe(value['job_url'],value['fields'])))
        except (ValueError,TypeError,AttributeError):raise HTTPException(422,'Invalid or private field metadata; nothing learned') from None
    @router.post('/approve')
    async def approve(request:Request):
        value=await body(request,('question_id','revision','kind','value','approved'),('question_id','revision','kind','value','approved'))
        if value['approved'] is not True:raise HTTPException(409,'Explicit approval is required')
        try:return response(dict(rule=service().approve(value['question_id'],value['revision'],value['kind'],value['value'])))
        except (ValueError,TypeError):raise HTTPException(409,'Field, scope or revision is unsuitable; scan again or complete manually') from None
    @router.post('/profile-value')
    async def profile_value(request:Request):
        value=await body(request,('question_id','key','value','profile_revision','approved'),('question_id','key','value','profile_revision','approved'))
        if value['approved'] is not True:raise HTTPException(409,'Explicit approval to save this missing detail is required')
        try:updated=service().missing_value(load_profile(),value['question_id'],value['key'],value['value'],value['profile_revision'])
        except (ValueError,TypeError,OverflowError):raise HTTPException(409,'Profile changed, detail already exists or needs website review') from None
        await save_profile(updated)
        service().profile_updated(value['question_id'])
        return response(synced_profile(load_profile()))
    @router.get('/questions')
    async def questions(request:Request):
        access(request);return response(dict(questions=service().listing()))
    @router.post('/forget')
    async def forget(request:Request):
        value=await body(request,('rule_id','approved'),('rule_id','approved'))
        if value['approved'] is not True or not isinstance(value['rule_id'],str):raise HTTPException(409,'Explicit forget approval is required')
        try:service().forget(value['rule_id'])
        except ValueError:raise HTTPException(422,'Invalid saved rule identifier') from None
        return response(dict(forgotten=True))
    return router
