"""Local discovery API. Searching never opens a browser or submits."""
import asyncio
import json
import os
import re
from pathlib import Path
from threading import Event

import yaml
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect, Query, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from core.storage import ApplicationStore
from engine.discovery import DiscoveryStore, scan_sources
from engine.apply_profile import export_apply_profile, extension_archive, validate_extra_profile
from fastapi.responses import JSONResponse, Response
from engine.employers import employer_directory
from engine.employer_discovery import expand_coverage
from pydantic import BaseModel, Field
import hashlib
from datetime import datetime, timedelta, timezone
from threading import Lock
from contextlib import asynccontextmanager, suppress
from typing import Literal
from engine.continuous import ContinuousEngine, DiscoveryLease
from engine.alerts import AlertStore
from engine.events import EventLog, redact
from engine.agent_assistant import AgentConfig, FieldAgent
from engine.local_credentials import load_local_credentials
from engine.profile_sync import ProfileSync, extension_origin as valid_extension_origin, client_origin
from api.profile_sync import profile_sync_router
from api.field_learning import learning_router
from engine.field_learning import FieldLearning
from api.upstream_catalogue import upstream_router
from api.form_answers import form_answers_router
from api.candidate_knowledge import knowledge_router
from engine.candidate_knowledge import CandidateKnowledge
from engine.form_answers import FormAnswers
from api.extension_documents import extension_documents_router
from api.agent_assistant import agent_router
from api.site_assistant import site_assistant_router
from api.assistant_chat import assistant_chat_router
from engine.job_feedback import JobFeedback
from api.research import research_router
from engine.research_runner import ResearchEngine
from engine.application_documents import ApplicationDocuments
from api.documents import document_router
from engine.application_workspace import ApplicationWorkspace
from api.application_workspace import application_workspace_router


@asynccontextmanager
async def lifespan(application):
    global engine
    adaptive.stopping = False
    engine = ContinuousEngine(base_dir, discovery, load_profile, start_search, scheduled_research,
                              lambda: state.is_running or worker_running('scan') or worker_running('coverage_progress') or adaptive.running, stop, adaptive)
    task = asyncio.create_task(engine.run()) if os.environ.get('ROLEATLAS_BACKGROUND') == '1' else None
    try:
        activity = EventLog(discovery)
        if not discovery.meta('log_source_health_baseline'):
            activity.write('Persistent logging begins here. Earlier session events are unavailable; following source-health snapshots are not new fetches.', category='service')
            for name, check in (discovery.meta('sources') or {}).items():
                if check.get('status') in ('error', 'partial'):
                    activity.write('Prior source-health snapshot, not a new fetch: ' + (check.get('error') or check['status']),
                                   'error' if check['status'] == 'error' else 'warning', 'discovery', name, details=dict(last_checked=check.get('checked_at')))
            discovery.meta('log_source_health_baseline', True)
        activity.write('Local API started; persistent activity log available', category='service')
        yield
    finally:
        adaptive.stopping = True
        if adaptive.running:
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(asyncio.shield(adaptive.task), 60)
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if state.active_task and not state.active_task.done():
            state.stop.set()
            discovery.meta('scan_stop', True)
            discovery.meta('coverage_stop', True)
            await state.active_task
        EventLog(discovery).write('Local API stopped', 'warning', 'service')

base_dir = Path(__file__).resolve().parent.parent
load_local_credentials(base_dir)
app = FastAPI(title="India job discovery", version="2.0", lifespan=lifespan)
engine = None
origins = ["http://localhost:8000", "http://127.0.0.1:8000"]
origins += [value for value in os.environ.get("DASHBOARD_ORIGINS", "").split(",") if value]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
storage = ApplicationStore(os.environ.get('ROLEATLAS_APPLICATIONS_DB', str(base_dir / "data/applications.db")))
discovery = DiscoveryStore(os.environ.get('ROLEATLAS_DISCOVERY_DB', str(base_dir / "data/discovery.db")))
snapshot_cache = {}
snapshot_lock = Lock()


class AgentState:
    def __init__(self):
        self.is_running = False
        self.current_mode = "idle"
        self.active_task = None
        self.stop = Event()
        self.websocket_clients = set()
        self.log_history = []
        self.lease = None


state = AgentState()


def load_config(name):
    return yaml.safe_load((base_dir / f"config/{name}.yaml").read_text()) or {}


def load_profile():
    return load_config("profile")


adaptive = ResearchEngine(base_dir, discovery, load_profile)


def worker_running(key):
    progress = discovery.meta(key) or {}
    if progress.get('status') != 'running':
        return False
    pid = progress.get('worker_pid')
    if isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            progress.update(status='interrupted', error='Worker process ended before completion; start a new run to continue.')
            discovery.meta(key, progress)
            EventLog(discovery).write('Worker exited before completion; interrupted state retained, not proof of job closure', 'error', 'service', source=progress.get('current_source') or progress.get('current', ''))
            return False
        except PermissionError:
            pass
    return True


@app.middleware("http")
async def protect_mutations(request: Request, call_next):
    origin = request.headers.get("origin")
    extension_origin = AgentConfig.from_environment().extension_origin()
    agent_access = bool(extension_origin and origin == extension_origin and request.url.path in ('/api/agent/status', '/api/agent/field-matches', '/api/documents/approval-check', '/api/workspace/observations'))
    sync_paths = ('/api/extension-sync/profile', '/api/agent/status', '/api/agent/field-matches', '/api/documents/approval-check', '/api/workspace/observations', '/api/learning/observe', '/api/learning/approve', '/api/learning/profile-value', '/api/learning/questions', '/api/learning/forget', '/api/agent/answers/draft', '/api/agent/answers/approve')
    if request.method in ('GET','OPTIONS') and re.fullmatch(r'/api/agent/answers/draft/[a-f0-9]{32}',request.url.path):
        sync_paths=(*sync_paths,request.url.path)
    sync_paths=(*sync_paths,'/api/agent/answers/forget')
    sync_paths=(*sync_paths,'/api/agent/answers/assistant/request','/api/agent/answers/assistant/cancel')
    if request.method in ('GET','OPTIONS') and re.fullmatch(r'/api/agent/answers/assistant/task/[a-f0-9]{32}',request.url.path):
        sync_paths=(*sync_paths,request.url.path)
    sync_paths=(*sync_paths,'/api/extension-documents/catalogue','/api/extension-documents/bind','/api/extension-documents/file')
    sync_paths=(*sync_paths,'/api/knowledge/graph','/api/knowledge/query')
    sync_preflight = request.method == 'OPTIONS' and valid_extension_origin(origin) and request.url.path in (*sync_paths, '/api/extension-sync/pair')
    caller = client_origin(origin, request.headers.get('x-roleatlas-extension'))
    sync_access = bool(caller) and (request.url.path == '/api/extension-sync/pair' or request.url.path in sync_paths and ProfileSync(discovery).authorised(caller, request.headers.get('authorization')))
    if sync_access or sync_preflight:
        extension_origin = caller or origin
        agent_access = True
    if request.method == 'OPTIONS' and agent_access:
        return Response(status_code=204, headers={'Access-Control-Allow-Origin': extension_origin,
                        'Access-Control-Allow-Methods': 'GET, POST', 'Access-Control-Allow-Headers': 'Content-Type, Authorization, X-RoleAtlas-Extension', 'Cache-Control': 'no-store', 'Vary': 'Origin'})
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and not agent_access and origin not in origins and origin != str(request.base_url).rstrip("/"):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    try:
        response = await call_next(request)
    except Exception as error:
        EventLog(discovery).write(f'{request.method} {request.url.path}: {type(error).__name__}; request bodies and private values omitted', 'error', 'api')
        raise
    if response.status_code >= 500:
        EventLog(discovery).write(f'{request.method} {request.url.path}: HTTP {response.status_code}', 'error', 'api')
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    if agent_access:
        response.headers['Access-Control-Allow-Origin'] = extension_origin
        response.headers['Vary'] = 'Origin'
    return response


async def broadcast_log(message, level="info", persist=True):
    entry = await asyncio.to_thread(EventLog(discovery).write, message, level) if persist else dict(message=redact(message), level=level)
    state.log_history.append(entry)
    state.log_history = state.log_history[-200:]
    for client in tuple(state.websocket_clients):
        try:
            await client.send_json(entry)
        except Exception:
            state.websocket_clients.discard(client)


@app.get("/api/status")
async def status():
    profile = load_profile()
    scan_active = worker_running('scan')
    coverage_active = worker_running('coverage_progress')
    mode = state.current_mode if state.is_running else 'discovery' if scan_active else 'employer_research' if coverage_active else 'idle'
    return dict(is_running=state.is_running or scan_active or coverage_active, current_mode=mode,
                chrome_connected=False, discovery_requires_login=False, stats=storage.get_stats(),
                limits=load_config("settings").get("limits", {}),
                candidate_name=profile.get("personal", {}).get("full_name", ""),
                target_roles=profile.get("career_details", {}).get("target_roles", []))


@app.get("/api/jobs")
async def jobs(include_excluded: bool = False, include_hidden: bool = False):
    profile = load_profile()
    def snapshot():
        key = (discovery.path, Path(discovery.path).stat().st_mtime_ns, include_excluded,
               hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest())
        with snapshot_lock:
            if key not in snapshot_cache:
                if len(snapshot_cache) > 5:
                    snapshot_cache.clear()
                snapshot_cache[key] = discovery.snapshot(profile, include_excluded)
            return snapshot_cache[key]
    result = await asyncio.to_thread(snapshot)
    return await asyncio.to_thread(JobFeedback(discovery).snapshot, result, include_hidden)


@app.get('/api/jobs/{job_id}')
async def job_detail(job_id: str):
    if len(job_id) > 200:
        raise HTTPException(404, 'Saved listing not found')
    result = await asyncio.to_thread(discovery.get_job, job_id, load_profile())
    if result is None:
        raise HTTPException(404, 'Listing unavailable; absence is not proof that it closed')
    result['user_feedback'] = JobFeedback.effect(result, JobFeedback(discovery).state())
    return result


@app.get('/api/employers')
async def employers():
    return await asyncio.to_thread(employer_directory, base_dir, discovery)


@app.get('/api/coverage')
async def coverage():
    return discovery.meta('coverage_progress') or {'status': 'idle', 'completed': 0, 'total': 0}


class CoverageRequest(BaseModel):
    limit: int = Field(default=40, ge=1, le=700)


async def run_coverage(limit, targets=None):
    loop = asyncio.get_running_loop()
    def notify(message):
        asyncio.run_coroutine_threadsafe(broadcast_log(message, persist=False), loop)
    try:
        if targets:
            before = json.loads((base_dir / 'config/discovery_sources.json').read_text())
            names = {source['name'] for source in before['sources']}
            result = await asyncio.to_thread(expand_coverage, base_dir, discovery, state.stop, limit, notify, targets, False)
            registry = json.loads((base_dir / 'config/discovery_sources.json').read_text())
            candidates = [dict(source, enabled=True, detail_limit=0) for source in registry['sources'] if source['name'] not in names or (source.get('employer_id') in targets and source.get('activation_status') in ('pending_retrieval', 'retrieval_failed'))]
            candidate_names = {source['name'] for source in candidates}
            if candidates and not state.stop.is_set():
                await asyncio.to_thread(scan_sources, base_dir, discovery, load_profile(), state.stop, notify, candidates)
                checks = discovery.meta('sources') or {}
                for source in registry['sources']:
                    if source['name'] in candidate_names:
                        check = checks.get(source['name'], {})
                        source['enabled'] = check.get('status') in ('ok', 'partial') and check.get('coverage', {}).get('listings_complete', False)
                        source['activation_status'] = 'retrieval_verified' if source['enabled'] else 'retrieval_failed'
                path = base_dir / 'config/discovery_sources.json'
                temporary = path.with_suffix('.tmp')
                temporary.write_text(json.dumps(registry, indent=2, ensure_ascii=False))
                temporary.replace(path)
                AlertStore(discovery).observe(await asyncio.to_thread(discovery.snapshot, load_profile()))
        else:
            result = await asyncio.to_thread(expand_coverage, base_dir, discovery, state.stop, limit, notify)
        await broadcast_log(f"Employer research {result['status']}: {result['completed']} companies checked; {result['boards_found']} new linked feeds. Refresh job discovery to assess their listings.", 'success')
    except Exception as error:
        await broadcast_log(f'Employer research failed: {error}', 'error')
        progress = discovery.meta('coverage_progress') or {}
        progress.update(status='error', error=str(error))
        discovery.meta('coverage_progress', progress)
    finally:
        state.is_running = False
        state.current_mode = 'idle'
        release_lease()


def acquire_lease():
    if state.is_running or worker_running('scan') or worker_running('coverage_progress'):
        raise HTTPException(409, 'A discovery or employer research run is already active')
    lease = DiscoveryLease(discovery.path)
    if not lease.acquire():
        raise HTTPException(409, 'Another process is already searching or researching employers')
    state.lease = lease


def release_lease():
    if state.lease:
        state.lease.release()
        state.lease = None


async def scheduled_research(targets):
    acquire_lease()
    state.stop.clear()
    state.is_running = True
    state.current_mode = 'employer_research'
    state.active_task = asyncio.create_task(run_coverage(len(targets), targets))


@app.post('/api/coverage/start')
async def start_coverage(request: CoverageRequest):
    acquire_lease()
    state.stop.clear()
    state.is_running = True
    state.current_mode = 'employer_research'
    state.active_task = asyncio.create_task(run_coverage(request.limit))
    return {'status': 'ok', 'message': 'Researching official employer pages. A linked feed is not an eligibility guarantee.'}


@app.get("/api/discovery/sources")
async def sources():
    return json.loads((base_dir / "config/discovery_sources.json").read_text())


@app.get('/api/apply-assistant/profile')
async def apply_profile():
    return JSONResponse(export_apply_profile(load_profile()), headers={
        'Cache-Control': 'no-store',
        'Content-Disposition': 'attachment; filename="private-apply-profile.json"',
    })


@app.get('/api/apply-assistant/extension')
async def apply_extension():
    return Response(extension_archive(base_dir), media_type='application/zip', headers={
        'Content-Disposition': 'attachment; filename="review-and-fill.zip"',
        'Cache-Control': 'no-store',
    })


async def run_discovery():
    loop = asyncio.get_running_loop()
    def notify(message):
        asyncio.run_coroutine_threadsafe(broadcast_log(message, persist=False), loop)
    try:
        snapshot = await asyncio.to_thread(scan_sources, base_dir, discovery, load_profile(), state.stop, notify)
        await asyncio.to_thread(AlertStore(discovery).observe, snapshot)
        counts = snapshot["counts"]
        schedule = discovery.meta('engine_schedule') or {}
        schedule['next_scan'] = (datetime.now(timezone.utc) + timedelta(hours=0 if snapshot.get('scan', {}).get('status') == 'stopped' else 6)).isoformat()
        discovery.meta('engine_schedule', schedule)
        await broadcast_log(f'Discovery {snapshot["scan"]["status"]}: {counts["candidates"]} candidates for review; {counts["excluded"]} excluded. No applications submitted.', "success")
    except Exception as error:
        scan = discovery.meta("scan") or {}
        scan.update(status="error", error=str(error))
        discovery.meta("scan", scan)
        await broadcast_log(f"Discovery failed: {error}", "error")
    finally:
        state.is_running = False
        state.current_mode = "idle"
        release_lease()


@app.post("/api/discovery/start")
@app.post("/api/run/search")
async def start_search():
    acquire_lease()
    state.stop.clear()
    state.is_running = True
    state.current_mode = "discovery"
    state.active_task = asyncio.create_task(run_discovery())
    await broadcast_log("Searching public employer feeds by employer priority. No login, Chrome, AI key or application required.")
    return dict(status="ok", mode="discovery")


@app.post("/api/stop")
async def stop():
    state.stop.set()
    discovery.meta('coverage_stop', True)
    discovery.meta('scan_stop', True)
    if state.is_running:
        state.current_mode = "stopping"
    await broadcast_log("Stop requested. Finishing current employer request; saved jobs remain visible.", "warning")
    return dict(status="ok", message="Stop requested; current source may take time to finish")


@app.post("/api/run/copilot")
async def copilot():
    raise HTTPException(409, "Legacy browser automation is paused. Use Apply assistant for supervised extension drafts; searching and autofill never auto-submit.")


@app.get("/api/applications")
async def applications(limit: int = 25):
    return storage.get_recent_applications(limit=max(1, min(limit, 200)))


@app.get("/api/profile")
async def profile(response: Response):
    value=load_profile()
    response.headers['ETag']='"'+hashlib.sha256(json.dumps(value,sort_keys=True,default=str).encode()).hexdigest()+'"'
    return value


@app.get("/api/settings")
async def settings():
    return load_config("settings")


@app.post("/api/profile")
async def update_profile(updated: dict, expected_revision: str | None = Header(default=None, alias='If-Match')):
    if isinstance(expected_revision,str):
        current='"'+hashlib.sha256(json.dumps(load_profile(),sort_keys=True,default=str).encode()).hexdigest()+'"'
        if expected_revision!=current:raise HTTPException(409,'Your profile changed in another window or through learning. Refresh Profile before saving to avoid overwriting those details.')
    if not isinstance(updated.get("career_details"), dict) or not isinstance(updated.get("skills_and_experience"), dict):
        raise HTTPException(422, "Career details and skills are required")
    try:
        validate_extra_profile(updated)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    import math
    career = updated['career_details']
    experience = updated['skills_and_experience']
    for value in [career.get('minimum_ctc_inr', 500000), career.get('stretch_years', 1), career.get('maximum_required_years', 1), experience.get('total_years_experience', 0.5)]:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise HTTPException(422, 'Salary and experience must be non-negative finite numbers')
    for value in [career.get('preferred_work_types', []), career.get('excluded_states', []), career.get('role_keywords', []), career.get('salary_floor_exempt_categories', ['mnc', 'product']), experience.get('skills', [])]:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise HTTPException(422, 'Work types, excluded states and skills must be lists of strings')
    import tempfile
    profile_path = base_dir / 'config/profile.yaml'
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=profile_path.parent, prefix='.profile-save-', suffix='.tmp', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(yaml.safe_dump(updated, sort_keys=False, allow_unicode=True))
        os.replace(temporary, profile_path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    etag='"'+hashlib.sha256(json.dumps(updated,sort_keys=True,default=str).encode()).hexdigest()+'"'
    return JSONResponse(dict(status="ok", message="Profile saved; existing jobs re-evaluated on refresh"),headers={'ETag':etag})


@app.post("/api/settings")
async def update_settings(updated: dict):
    (base_dir / "config/settings.yaml").write_text(yaml.safe_dump(updated, sort_keys=False, allow_unicode=True))
    return dict(status="ok")


@app.post("/api/resume/upload")
async def upload_resume():
    raise HTTPException(409, "Automatic external AI parsing is paused. Discovery uses the verified profile and needs no resume upload.")


@app.websocket("/ws/logs")
async def websocket_logs(websocket: WebSocket):
    if websocket.headers.get("origin") not in origins and websocket.headers.get("origin") != f"http://{websocket.headers.get('host')}":
        await websocket.close(code=1008)
        return
    await websocket.accept()
    state.websocket_clients.add(websocket)
    try:
        for entry in state.log_history[-40:]:
            await websocket.send_json(entry)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        state.websocket_clients.discard(websocket)


@app.get('/api/engine')
async def engine_status():
    return engine.status() if engine else dict(running=False, enabled=False, reason='Background service not running')


class EngineSettings(BaseModel):
    enabled: bool


@app.post('/api/engine/settings')
async def engine_settings(request: EngineSettings):
    discovery.meta('engine_settings', dict(enabled=request.enabled))
    await broadcast_log('Scheduled discovery resumed by user' if request.enabled else 'Scheduled discovery paused by user')
    if not request.enabled:
        await stop()
        if engine:
            engine.assert_power(False)
    return dict(enabled=request.enabled)


@app.get('/api/alerts')
async def alerts(before: int | None = None):
    return await asyncio.to_thread(AlertStore(discovery).listing, before)


@app.post('/api/alerts/claim')
async def claim_alerts():
    alerts_store = AlertStore(discovery)
    await asyncio.to_thread(alerts_store.digest)
    with discovery.connect() as connection:
        pending = connection.execute("SELECT 1 FROM alerts WHERE (state='pending' AND delivery_at<=?) OR (state='claimed' AND lease_until<?) LIMIT 1", (datetime.now(timezone.utc).isoformat(), datetime.now(timezone.utc).isoformat())).fetchone()
    if not pending:
        return dict(token=None, items=[])
    snapshot = await asyncio.to_thread(discovery.snapshot, load_profile())
    return await asyncio.to_thread(alerts_store.claim, snapshot['jobs'])


class AlertAction(BaseModel):
    ids: list[int] = Field(max_length=100)
    token: str = Field(default='', max_length=100)
    action: Literal['read', 'requested', 'release']


@app.post('/api/alerts/ack')
async def acknowledge_alerts(request: AlertAction):
    alerts_store = AlertStore(discovery)
    if request.action == 'read':
        await asyncio.to_thread(alerts_store.read, request.ids)
    else:
        await asyncio.to_thread(alerts_store.acknowledge, request.ids, request.token, request.action == 'release')
    return dict(status='ok')


@app.get('/api/logs')
async def logs(after: int = Query(default=0, ge=0, le=9223372036854775807), before: int | None = Query(default=None, ge=1, le=9223372036854775807),
               level: str = Query(default='', max_length=20), category: str = Query(default='', max_length=40),
               source: str = Query(default='', max_length=100), q: str = Query(default='', max_length=200), download: bool = False):
    result = await asyncio.to_thread(EventLog(discovery).listing, after, before, level, category, source, q, 20000 if download else 200)
    if download:
        return Response('\n'.join(json.dumps(item, ensure_ascii=False) for item in result['items']), media_type='application/x-ndjson',
                        headers={'Content-Disposition': 'attachment; filename="roleatlas-events.ndjson"'})
    result['heartbeat'] = engine.heartbeat if engine else None
    return result


@app.get('/api/apply-assistant/extension-info')
async def extension_info():
    manifest = json.loads((base_dir / 'extension/manifest.json').read_text())
    return dict(version=manifest['version'], folder=str(base_dir / 'extension'), distribution='unpacked', automatic_updates=False)


app.include_router(agent_router(lambda: FieldAgent(discovery, AgentConfig.from_environment(load_config('settings'))),
                                lambda: EventLog(discovery)))
app.include_router(research_router(base_dir, discovery, load_profile, lambda: EventLog(discovery), adaptive))
app.include_router(document_router(ApplicationDocuments(base_dir, discovery, load_profile)))
app.include_router(application_workspace_router(ApplicationWorkspace(discovery, load_profile)))
app.include_router(profile_sync_router(lambda: ProfileSync(discovery), load_profile))
app.include_router(learning_router(lambda: FieldLearning(discovery),lambda: ProfileSync(discovery),load_profile,update_profile))
app.include_router(upstream_router(base_dir,discovery))
app.include_router(form_answers_router(lambda:FormAnswers(discovery,load_profile,ApplicationDocuments(base_dir,discovery,load_profile)),lambda:ProfileSync(discovery)))
app.include_router(knowledge_router(lambda:CandidateKnowledge(load_profile,ApplicationDocuments(base_dir,discovery,load_profile).inventory),lambda:ProfileSync(discovery)))
app.include_router(extension_documents_router(lambda:ApplicationDocuments(base_dir,discovery,load_profile),lambda:ProfileSync(discovery)))
app.include_router(site_assistant_router(discovery, load_profile, update_profile, base_dir))
app.include_router(assistant_chat_router(discovery, load_profile))
app.mount("/", StaticFiles(directory=str(base_dir / "web"), html=True), name="static")
