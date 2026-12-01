from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from engine.profile_sync import client_origin, synced_profile


def profile_sync_router(service, load_profile):
    router = APIRouter(prefix='/api/extension-sync')

    def local(request):
        origin = request.headers.get('origin')
        if request.headers.get('x-roleatlas-extension') or (request.method != 'GET' or origin) and origin != str(request.base_url).rstrip('/'):
            raise HTTPException(403, 'Use the local dashboard to manage connections')

    @router.post('/connection-code')
    async def challenge(request: Request):
        local(request)
        return JSONResponse(service().challenge(), headers={'Cache-Control': 'no-store'})

    @router.get('/connections')
    async def clients(request: Request):
        local(request)
        return JSONResponse(dict(clients=service().clients()), headers={'Cache-Control': 'no-store'})

    @router.post('/revoke')
    async def revoke(request: Request):
        local(request)
        service().revoke()
        return JSONResponse(dict(revoked=True), headers={'Cache-Control': 'no-store'})

    @router.post('/pair')
    async def pair(request: Request):
        origin = client_origin(request.headers.get('origin'), request.headers.get('x-roleatlas-extension'))
        if not origin:
            raise HTTPException(403, 'A browser extension origin is required')
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > 300:
                raise HTTPException(413, 'Connection request too large')
        try:
            import json
            body = json.loads(content)
            if not isinstance(body, dict) or set(body) != {'code'}:
                raise ValueError
            value = service().pair(origin, body['code'])
        except (ValueError, TypeError):
            raise HTTPException(403, 'Invalid, used or expired connection code') from None
        return JSONResponse(value, headers={'Cache-Control': 'no-store'})

    @router.get('/profile')
    async def profile(request: Request):
        origin = client_origin(request.headers.get('origin'), request.headers.get('x-roleatlas-extension'))
        if not service().authorised(origin, request.headers.get('authorization')):
            raise HTTPException(403, 'Connect this extension through the local dashboard')
        return JSONResponse(synced_profile(load_profile()), headers={'Cache-Control': 'no-store'})

    return router
