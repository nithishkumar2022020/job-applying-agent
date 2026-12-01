"""Private, bounded research bridge; public searches are supplied by the caller."""
import asyncio
import json
import re

from fastapi import APIRouter, HTTPException, Request

from engine.continuous import DiscoveryLease
from engine.discovery import assessment_fingerprint
from engine.research_verifier import ResearchVerifier
from engine.research_workspace import ResearchWorkspace
from engine.research_runner import ResearchEngine
from engine.search_provider import SearchUnavailable, settings


def research_router(base, store, profile_loader, log_factory, research_engine=None):
    router = APIRouter(prefix='/api/research')
    workspace = ResearchWorkspace(store)
    progress = dict(running=False, checked=0, total=0, error=None)
    tasks = set()
    automation = research_engine or ResearchEngine(base, store, profile_loader)

    async def payload(request, allowed):
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 64000:
                raise HTTPException(413, 'Research request exceeds 64 KB')
        try:
            value = json.loads(body or b'{}')
            if not isinstance(value, dict) or set(value) - set(allowed):
                raise ValueError
            return value
        except (ValueError, TypeError):
            raise HTTPException(422, 'Invalid research request') from None

    def current(run_id):
        try:
            run = workspace.get_run(run_id)
        except ValueError as error:
            raise HTTPException(404, str(error)) from None
        profile = profile_loader()
        if run['profile_fingerprint'] != assessment_fingerprint(profile):
            raise HTTPException(409, 'Profile changed. Start a new research plan; old decisions remain available for audit.')
        if progress['running'] or automation.running:
            raise HTTPException(409, 'Verification is running; wait before changing the research plan')
        return run, profile

    @router.get('/status')
    async def status():
        automatic = automation.status()
        return dict(mode='automatic_research' if automation.running else 'manual_research_bridge', unattended_search=bool(automatic['gate']['ready'] and automatic['quota']['remaining'] and not automatic['quota']['provider_exhausted']), run=workspace.latest_run(), progress=progress,
                    automation=automatic, coverage_queue=workspace.coverage_queue(),
                    message='Planned queries are not executed searches. Manual imports remain available. Automatic search requires the free-usage gate; no applications are submitted.')

    @router.get('/pilot')
    async def pilot():
        return store.meta('adaptive_pilot') or dict(status='not_started')

    @router.post('/settings')
    async def configure(request: Request):
        value = await payload(request, ['enabled', 'provider', 'model', 'billing_disabled_confirmed'])
        if any(type(value[key]) is not bool for key in ('enabled', 'billing_disabled_confirmed') if key in value):
            raise HTTPException(422, 'Use explicit booleans for research and billing confirmation')
        if 'provider' in value and value['provider'] != 'gemini':
            raise HTTPException(422, 'Only Gemini search is implemented; no silent provider fallback')
        if 'model' in value and (not isinstance(value['model'], str) or not re.fullmatch(r'[a-zA-Z0-9._-]{0,80}', value['model'])):
            raise HTTPException(422, 'Invalid model identifier')
        old = settings(store)
        if value.get('model', old['model']) != old['model']:
            value['billing_disabled_confirmed'] = False
        store.meta('research_settings', {**old, **value})
        log_factory().write('Private research settings updated; free-usage gate remains authoritative and credentials are not exposed', category='research')
        return automation.status()

    @router.post('/start')
    async def start(request: Request):
        value = await payload(request, ['run_id'])
        if progress['running']:
            raise HTTPException(409, 'Manual verification is running')
        run_id = value.get('run_id')
        if run_id is not None and (not isinstance(run_id, str) or len(run_id) > 80):
            raise HTTPException(422, 'Invalid run ID')
        try:
            return await automation.start(run_id)
        except (SearchUnavailable, ValueError) as error:
            raise HTTPException(409, str(error)) from None

    @router.post('/pause')
    async def pause(request: Request):
        await payload(request, [])
        store.meta('research_settings', {**settings(store), 'enabled': False})
        log_factory().write('Adaptive research paused; current bounded request may finish. Scheduled feeds are unaffected.', category='research')
        return automation.status()

    @router.get('/runs/{run_id}')
    async def read(run_id: str):
        try:
            return workspace.get_run(run_id)
        except ValueError as error:
            raise HTTPException(404, str(error)) from None

    @router.post('/runs')
    async def create(request: Request):
        await payload(request, [])
        if progress['running'] or automation.running:
            raise HTTPException(409, 'Wait for current verification to finish')
        try:
            run = workspace.create_run(profile_loader())
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        log_factory().write('Research query plan created; no searches executed yet', category='research', run_id=run['id'])
        return run

    @router.post('/runs/{run_id}/results')
    async def results(run_id: str, request: Request):
        value = await payload(request, ['items'])
        current(run_id)
        try:
            run = workspace.import_results(run_id, value.get('items'))
        except (ValueError, TypeError) as error:
            raise HTTPException(422, str(error)) from None
        log_factory().write('Search candidates imported; snippets are not accepted as eligibility evidence', category='research', run_id=run_id,
                            details=dict(count=run['counts']['candidates']))
        return run

    @router.post('/runs/{run_id}/complete-query')
    async def complete_query(run_id: str, request: Request):
        value = await payload(request, ['query_id'])
        current(run_id)
        try:
            return workspace.complete_query(run_id, value.get('query_id'))
        except (ValueError, TypeError) as error:
            raise HTTPException(422, str(error)) from None

    @router.post('/runs/{run_id}/next-round')
    async def next_round(run_id: str, request: Request):
        await payload(request, [])
        run, profile = current(run_id)
        try:
            return workspace.next_round(run_id, profile)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None

    def verify_batch(run_id, candidates, profile, lease):
        try:
            verifier = ResearchVerifier(base, store)
            for candidate in candidates:
                if assessment_fingerprint(profile_loader()) != assessment_fingerprint(profile):
                    progress['error'] = 'Profile changed during verification; remaining candidates were not checked'
                    break
                result = verifier.verify(candidate, profile)
                workspace.record_result(run_id, candidate['id'], result)
                progress['checked'] += 1
                log_factory().write(candidate['company'] + ' · ' + result['status'] + ': ' + result['reason'],
                                    category='research', run_id=run_id)
        except Exception:
            progress['error'] = 'Verification interrupted. Unchecked candidates remain pending and can be retried; private errors omitted.'
            log_factory().write(progress['error'], 'error', 'research', run_id=run_id)
        finally:
            lease.release()
            progress['running'] = False

    @router.post('/runs/{run_id}/verify')
    async def verify(run_id: str, request: Request):
        await payload(request, [])
        run, profile = current(run_id)
        candidates = [item for item in run['candidates'] if item['status'] == 'pending'][:3]
        if not candidates:
            raise HTTPException(409, 'No pending candidates. Import actual search results first.')
        lease = DiscoveryLease(store.path)
        if not lease.acquire():
            raise HTTPException(409, 'Scheduled discovery or employer research is busy; try again after it finishes')
        progress.update(running=True, checked=0, total=len(candidates), error=None)
        task = asyncio.create_task(asyncio.to_thread(verify_batch, run_id, candidates, profile, lease))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return dict(started=True, batch_limit=3, progress=progress)

    return router
