"""Private graph and evidence lookup; never an approval or execution endpoint."""
import json
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field,StrictBool,StrictStr,ValidationError
from engine.profile_sync import client_origin


class KnowledgeQuery(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    key:StrictStr|None=Field(default=None,max_length=100)
    question:StrictStr|None=Field(default=None,max_length=500)
    record_id:StrictStr|None=Field(default=None,max_length=140)
    country:StrictStr|None=Field(default=None,max_length=100)
    employer:StrictStr|None=Field(default=None,max_length=200)
    include_private:StrictBool=False


def knowledge_router(factory,pairing):
    router=APIRouter(prefix='/api/knowledge')
    def access(request):
        declared=request.headers.get('x-roleatlas-extension');origin=request.headers.get('origin');caller=client_origin(origin,declared)
        if caller and pairing().authorised(caller,request.headers.get('authorization')):return
        if not declared and origin==str(request.base_url).rstrip('/'):return
        if not declared and not origin and request.method=='GET' and request.headers.get('sec-fetch-site')=='same-origin':return
        raise HTTPException(403,'Use the local dashboard or paired extension')
    @router.get('/graph')
    async def graph(request:Request,include_private:bool=False):
        access(request)
        return JSONResponse(factory().graph(include_private),headers={'Cache-Control':'no-store'})
    @router.post('/query')
    async def query(request:Request):
        access(request);content=bytearray()
        async for part in request.stream():
            content.extend(part)
            if len(content)>4000:raise HTTPException(413,'Knowledge query too large')
        try:
            value=KnowledgeQuery.model_validate(json.loads(content))
            if not value.key and not value.question:raise ValueError
        except (ValueError,ValidationError,TypeError):raise HTTPException(422,'Provide a bounded fact key or question') from None
        return JSONResponse(factory().query(**value.model_dump()),headers={'Cache-Control':'no-store'})
    return router
