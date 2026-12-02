import asyncio
import json
from fastapi import APIRouter, HTTPException, Request
from engine.upstream_catalogue import UpstreamCatalogue
from engine.continuous import DiscoveryLease


def upstream_router(base,store):
    router=APIRouter(prefix='/api/source-catalogue')
    def local(request):
        origin=request.headers.get('origin')
        if request.headers.get('x-roleatlas-extension') or (request.method!='GET' or origin) and origin!=str(request.base_url).rstrip('/'):
            raise HTTPException(403,'Use the local dashboard to review employer sources')
    @router.get('')
    async def listing(request:Request,query:str='',state:str='',offset:int=0):
        local(request)
        catalogue=UpstreamCatalogue(store,base)
        await asyncio.to_thread(catalogue.import_catalogue)
        return dict(stats=catalogue.stats(),candidates=catalogue.listing(query,state,offset))
    @router.post('/probe/{identifier}')
    async def probe(identifier:str,request:Request):
        local(request)
        catalogue=UpstreamCatalogue(store,base)
        def run():
            with DiscoveryLease(store.path):return catalogue.probe(identifier)
        try:return await asyncio.to_thread(run)
        except RuntimeError:raise HTTPException(409,'Another discovery process is running; try after it finishes') from None
        except ValueError:raise HTTPException(404,'Unknown catalogue candidate') from None
    @router.post('/activate/{identifier}')
    async def activate(identifier:str,request:Request):
        local(request)
        body=await request.json()
        if not isinstance(body,dict) or set(body)!={'ownership_confirmed','approved'} or body['ownership_confirmed'] is not True or body['approved'] is not True:
            raise HTTPException(409,'Review official employer ownership and explicitly approve this source')
        catalogue=UpstreamCatalogue(store,base)
        with store.connect() as connection:row=connection.execute('SELECT state,report FROM upstream_candidates WHERE id=?',(identifier,)).fetchone()
        if not row or row[0]!='retrieval_verified':raise HTTPException(409,'A successful bounded retrieval is required before activation')
        try:
            with DiscoveryLease(store.path):
                source=catalogue.source(identifier);source.update(enabled=True,activation_status='user_reviewed_ownership',ownership_evidence='Explicit user review; not independently verified by the catalogue')
                path=base/'config/discovery_sources.json';registry=json.loads(path.read_text())
                if not any(item.get('catalogue_id')==identifier for item in registry['sources']):
                    registry['sources'].append(source)
                    temporary=path.with_suffix('.json.pending');temporary.write_text(json.dumps(registry,indent=2,ensure_ascii=False)+'\n');temporary.replace(path)
                with store.connect() as connection:connection.execute('UPDATE upstream_candidates SET state="active" WHERE id=?',(identifier,))
        except RuntimeError:raise HTTPException(409,'Another discovery process is running') from None
        return dict(activated=True,note='Runs under existing scheduler/profile filters; no application submitted')
    return router
