"""Strict, local application workspace API; no submission action exists."""
import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.routing import APIRoute

from engine.application_workspace import WorkspaceConflict, WorkspaceMissing


class PrivateRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        async def private(request):
            try:
                response = await handler(request)
            except HTTPException as error:
                error.headers = {**(error.headers or {}), 'Cache-Control': 'no-store'}
                raise
            response.headers['Cache-Control'] = 'no-store'
            return response
        return private


def application_workspace_router(service):
    router = APIRouter(prefix='/api/workspace', route_class=PrivateRoute)

    async def body(request, allowed, required):
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > 12000:
                raise HTTPException(413, 'Workspace request exceeds 12 KB')
        def pairs(entries):
            result = {}
            for key, value in entries:
                if key in result:
                    raise ValueError
                result[key] = value
            return result
        try:
            value = json.loads(content, object_pairs_hook=pairs)
            if not isinstance(value, dict) or set(value)-set(allowed) or set(required)-set(value):
                raise ValueError
            return value
        except (ValueError, TypeError, RecursionError):
            raise HTTPException(422, 'Invalid workspace request') from None

    async def execute(function, *args, **kwargs):
        try:
            return await asyncio.to_thread(function, *args, **kwargs)
        except WorkspaceMissing as error:
            raise HTTPException(404, str(error)) from None
        except WorkspaceConflict as error:
            raise HTTPException(409, str(error)) from None
        except ValueError:
            raise HTTPException(422, 'Invalid workspace input; private details omitted') from None
        except (OSError, KeyError, TypeError):
            raise HTTPException(422, 'Workspace data unavailable; private details omitted') from None

    @router.get('/applications')
    async def listing():
        return await execute(service.listing)

    @router.post('/observations')
    async def observation(request: Request):
        value = await body(request, ('job_url', 'event', 'idempotency_key', 'approval_id'), ('job_url', 'event', 'idempotency_key'))
        if 'approval_id' in value and not isinstance(value['approval_id'], str):
            raise HTTPException(422, 'Invalid observation approval ID')
        return await execute(service.record_observation, **value)

    @router.post('/applications')
    async def create(request: Request):
        value = await body(request, ('job_id',), ('job_id',))
        return await execute(service.create, value['job_id'])

    @router.get('/applications/{application_id}')
    async def get(application_id: str):
        return await execute(service.get, application_id)

    @router.post('/applications/{application_id}/events')
    async def event(application_id: str, request: Request):
        value = await body(request, ('revision', 'event', 'note', 'confirmed', 'idempotency_key'), ('revision', 'event'))
        for key, kind in (('note', str), ('confirmed', bool), ('idempotency_key', str)):
            if key in value and type(value[key]) is not kind:
                raise HTTPException(422, 'Invalid optional workspace field')
        return await execute(service.record_event, application_id, **value)

    return router
