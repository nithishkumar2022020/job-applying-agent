"""Local, private PDF drafting and artifact approval endpoints."""
import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response


def document_router(service):
    router = APIRouter(prefix='/api/documents')

    async def body(request, allowed):
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > 64000:
                raise HTTPException(413, 'Document request exceeds 64 KB')
        try:
            value = json.loads(content or b'{}')
            if not isinstance(value, dict) or set(value)-set(allowed):
                raise ValueError
            return value
        except (ValueError, TypeError):
            raise HTTPException(422, 'Invalid document request') from None

    def revision(value):
        result = value.get('revision')
        if type(result) is not int or result < 0:
            raise HTTPException(422, 'An exact current revision is required')
        return result

    async def execute(function, *args):
        try:
            return await asyncio.to_thread(function, *args)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        except (OSError, KeyError, TypeError):
            raise HTTPException(422, 'Document input or artifact is unavailable; private details omitted') from None

    @router.get('/inventory')
    async def inventory():
        return await execute(service.inventory)

    @router.post('/inventory/seed')
    async def seed(request: Request):
        value = await body(request, ['revision'])
        return await execute(service.seed, revision(value))

    @router.post('/inventory/import-original')
    async def original(request: Request):
        value = await body(request, ['revision'])
        return await execute(service.import_original, revision(value))

    @router.post('/inventory/facts')
    async def fact(request: Request):
        value = await body(request, ['revision', 'kind', 'label', 'text'])
        return await execute(service.add_fact, revision(value), value.get('kind'), value.get('label'), value.get('text'))

    @router.post('/inventory/confirm')
    async def confirm(request: Request):
        value = await body(request, ['revision', 'confirmed_ids', 'truth_confirmed'])
        if value.get('truth_confirmed') is not True:
            raise HTTPException(409, 'Confirm the selected facts are accurate and consistent; this is not independent employment verification')
        return await execute(service.confirm, revision(value), value.get('confirmed_ids'))

    @router.post('/inventory/facts/{fact_id}/edit')
    async def edit(fact_id: str, request: Request):
        value = await body(request, ['revision', 'kind', 'label', 'text'])
        return await execute(service.edit_fact, revision(value), fact_id, value.get('kind'), value.get('label'), value.get('text'))

    @router.post('/drafts')
    async def create(request: Request):
        value = await body(request, ['job_id', 'revision'])
        if not isinstance(value.get('job_id'), str) or len(value['job_id']) > 200:
            raise HTTPException(422, 'A saved job ID is required')
        return await execute(service.create, value['job_id'], revision(value))

    @router.get('/drafts/{draft_id}')
    async def draft(draft_id: str):
        return await execute(service.review, draft_id)

    @router.get('/drafts')
    async def drafts():
        return await execute(service.listing)

    @router.post('/drafts/{draft_id}/revoke')
    async def revoke(draft_id: str, request: Request):
        await body(request, [])
        return await execute(service.revoke, draft_id)

    @router.post('/drafts/{draft_id}/approve')
    async def approve(draft_id: str, request: Request):
        value = await body(request, ['revision', 'reviewed'])
        return await execute(service.approve, draft_id, revision(value), value.get('reviewed'))

    @router.get('/drafts/{draft_id}/{variant}.pdf')
    async def pdf(draft_id: str, variant: str, download: bool = False):
        content, metadata = await execute(service.file, draft_id, variant, download)
        return Response(content, media_type='application/pdf', headers={'Cache-Control': 'no-store',
                        'Content-Disposition': ('attachment' if download else 'inline')+'; filename="'+metadata['filename']+'"',
                        'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer'})

    @router.get('/drafts/{draft_id}/receipt')
    async def receipt(draft_id: str):
        value = await execute(service.receipt, draft_id)
        return Response(json.dumps(value), media_type='application/json', headers={'Cache-Control': 'no-store',
                        'Content-Disposition': 'attachment; filename="roleatlas-document-approval.json"'})

    @router.post('/approval-check')
    async def check(request: Request):
        value = await body(request, ['approval_id', 'variant', 'job_url', 'sha256', 'filename'])
        if not all(isinstance(value.get(key), str) and len(value[key]) <= 2048 for key in ('approval_id', 'variant', 'job_url', 'sha256', 'filename')):
            raise HTTPException(422, 'Invalid approval metadata; PDF contents are not accepted')
        return await execute(service.approval_check, value['approval_id'], value['variant'], value['job_url'], value['sha256'], value['filename'])

    return router
