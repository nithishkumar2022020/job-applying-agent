import asyncio
import fcntl
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from engine.alerts import AlertStore
from engine.job_evidence import parse_date
from engine.employers import company_key


class DiscoveryLease:
    def __init__(self, database):
        self.path = str(database) + '.worker.lock'
        self.handle = None

    def acquire(self):
        self.handle = open(self.path, 'a')
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.handle.close()
            self.handle = None
            return False
        return True

    def release(self):
        if self.handle:
            fcntl.flock(self.handle, fcntl.LOCK_UN)
            self.handle.close()
            self.handle = None

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError('Another discovery or employer research process is already running')
        return self

    def __exit__(self, *args):
        self.release()


def environment():
    if sys.platform != 'darwin':
        return dict(ac=None, online=None, reason='Automatic power detection requires macOS')
    try:
        power = subprocess.run(['/usr/bin/pmset', '-g', 'batt'], capture_output=True, text=True, timeout=5, check=True).stdout
        network = subprocess.run(['/usr/sbin/scutil', '--nwi'], capture_output=True, text=True, timeout=5, check=True).stdout
        return dict(ac='AC Power' in power, online='Reachable' in network, reason=None)
    except (OSError, subprocess.SubprocessError) as error:
        return dict(ac=None, online=None, reason=str(error)[:160])


def research_targets(base, store, clock):
    catalogue = json.loads((Path(base) / 'config/employers.json').read_text())['employers']
    sources = json.loads((Path(base) / 'config/discovery_sources.json').read_text())['sources']
    checks = store.meta('sources') or {}
    live = {company_key(source.get('company', '')) for source in sources if source.get('enabled') and checks.get(source['name'], {}).get('status') in ('ok', 'partial') and source.get('coverage_scope') != 'position_watchlist'}
    verification = store.meta('employer_verification') or {}
    eligible = []
    for item in catalogue:
        previous = verification.get(item['id'], {})
        checked = parse_date(previous.get('checked_at'))
        restricted = any(re.search(r'403|429|robots|permission|certificate', note, re.I) for note in [*previous.get('access_notes', []), previous.get('verification_note', '')])
        cooldown = timedelta(days=7 if restricted else 30)
        upgraded = not restricted and previous.get('inspection_version', 0) < 2
        if company_key(item['name']) not in live and (not checked or clock - checked >= cooldown or upgraded):
            eligible.append(item)
    eligible.sort(key=lambda item: (item['priority_tier'], verification.get(item['id'], {}).get('checked_at', ''), item['name']))
    established = [item for item in eligible if item['category'] in ('mnc', 'product')][:10]
    used = {item['id'] for item in established}
    aligned = [item for item in eligible if item['id'] not in used and re.search(r'\bai\b|artificial|machine learning|\bdata\b|analytics|genai', item['name'] + ' ' + item['industry'], re.I)][:10]
    used.update(item['id'] for item in aligned)
    remaining = [item for item in eligible if item['id'] not in used]
    return [item['id'] for item in (established + aligned + remaining)[:20]]


class ContinuousEngine:
    def __init__(self, base, store, profile, start_scan, start_research, busy, pause_scan=None):
        self.base, self.store, self.profile = Path(base), store, profile
        self.start_scan, self.start_research, self.busy = start_scan, start_research, busy
        self.alerts = AlertStore(store)
        self.running = False
        self.power = dict(ac=None, online=None, reason=None)
        self.heartbeat = None
        self.sleep_assertion = None
        self.pause_scan = pause_scan
        self.auto_stopping = False

    def settings(self):
        return {'enabled': True, **(self.store.meta('engine_settings') or {})}

    def status(self):
        settings = self.settings()
        schedule = self.store.meta('engine_schedule') or {}
        reason = 'Service not running' if not self.running else 'Paused by you' if not settings['enabled'] else 'On battery / power unknown' if not self.power.get('ac') else 'Offline / network unknown' if not self.power.get('online') else 'Searching' if self.busy() else 'Waiting for next search'
        return dict(running=self.running, enabled=settings['enabled'], reason=reason, heartbeat=self.heartbeat,
                    power=self.power, interval_hours=6, next_scan=schedule.get('next_scan'), next_research=schedule.get('next_research'),
                    last_completed=(self.store.meta('scan') or {}).get('finished_at') or next((entry.get('finished_at') for entry in reversed(self.store.meta('scan_history') or []) if entry.get('status') == 'complete'), None), schedule_error=schedule.get('error'), research_note=schedule.get('research_note'))

    def assert_power(self, enabled):
        if self.sleep_assertion and self.sleep_assertion.poll() is not None:
            self.sleep_assertion = None
        if enabled and not self.sleep_assertion and sys.platform == 'darwin':
            self.sleep_assertion = subprocess.Popen(['/usr/bin/caffeinate', '-s', '-w', str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif not enabled and self.sleep_assertion:
            self.sleep_assertion.terminate()
            self.sleep_assertion.wait(timeout=5)
            self.sleep_assertion = None

    async def tick(self, clock=None):
        clock = clock or datetime.now(timezone.utc)
        self.heartbeat = clock.isoformat()
        self.power = await asyncio.to_thread(environment)
        allowed = self.settings()['enabled'] and self.power.get('ac') and self.power.get('online')
        self.assert_power(bool(self.settings()['enabled'] and self.power.get('ac')))
        await asyncio.to_thread(self.alerts.digest, clock)
        busy = self.busy()
        if not allowed and busy and self.pause_scan and not self.auto_stopping:
            await self.pause_scan()
            self.auto_stopping = True
        if allowed or not busy:
            self.auto_stopping = False
        if not allowed or busy:
            return
        schedule = self.store.meta('engine_schedule') or {}
        scan_due = parse_date(schedule.get('next_scan'))
        research_due = parse_date(schedule.get('next_research'))
        if not scan_due or scan_due <= clock:
            await self.start_scan()
            schedule.update(next_scan=(clock + timedelta(hours=6)).isoformat(), error=None)
            self.store.meta('engine_schedule', schedule)
        elif not research_due or research_due <= clock:
            targets = await asyncio.to_thread(research_targets, self.base, self.store, clock)
            if targets:
                await self.start_research(targets)
            schedule.update(next_research=(clock + timedelta(days=1)).isoformat(), error=None,
                            research_note=f'{len(targets)} employer gaps queued' if targets else 'No employer gaps due; cooldowns retained')
            self.store.meta('engine_schedule', schedule)

    async def run(self):
        self.running = True
        try:
            if not self.busy() and (self.store.meta('scan') or {}).get('status') in ('running', 'stopped', 'interrupted'):
                schedule = self.store.meta('engine_schedule') or {}
                schedule['next_scan'] = datetime.now(timezone.utc).isoformat()
                self.store.meta('engine_schedule', schedule)
            snapshot = await asyncio.to_thread(self.store.snapshot, self.profile())
            await asyncio.to_thread(self.alerts.observe, snapshot)
            while True:
                try:
                    await self.tick()
                except Exception as error:
                    schedule = self.store.meta('engine_schedule') or {}
                    schedule['error'] = str(error)[:300]
                    self.store.meta('engine_schedule', schedule)
                await asyncio.sleep(30)
        finally:
            self.running = False
            self.assert_power(False)
