"""Isolated research UI regression; no employer, model or application requests."""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright
from seed_workspace import fixture_store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    parser.add_argument('--regressions', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        store, profile = fixture_store(root / 'jobs.db')
        profile['personal'] = {'full_name': 'Synthetic Candidate'}
        profile['career_details']['current_notice_period_days'] = 0
        with patch.dict(os.environ, ROLEATLAS_DISCOVERY_DB=str(store.path), ROLEATLAS_APPLICATIONS_DB=str(root / 'applications.db'), ROLEATLAS_BACKGROUND='0'):
            from api import server
            original = server.load_config
            listener = socket.socket()
            listener.bind(('127.0.0.1', 0))
            url = 'http://127.0.0.1:' + str(listener.getsockname()[1])
            service = uvicorn.Server(uvicorn.Config(server.app, log_level='error'))
            with patch.object(server, 'load_config', side_effect=lambda name: profile if name == 'profile' else original(name)), patch('api.research.ResearchVerifier.verify', return_value=dict(status='needs_review', reason='Synthetic fixture: details unavailable', evidence=[])):
                thread = Thread(target=service.run, kwargs={'sockets': [listener]}, daemon=True)
                thread.start()
                for attempt in range(100):
                    if service.started:
                        break
                    time.sleep(.05)
                try:
                    with sync_playwright() as runner:
                        browser = runner.chromium.launch(headless=True, executable_path=args.executable)
                        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
                        page.goto(url)
                        page.wait_for_selector('#results article.job')
                        page.locator('[data-tab="sources"]').click()
                        page.wait_for_function('!document.getElementById("researchCreate").disabled')
                        page.locator('#researchAutomatic > summary').click()
                        assert page.locator('#researchRun').is_disabled()
                        page.locator('#researchModel').fill('gemini-2.0-flash')
                        page.locator('#researchEnabled').check()
                        page.locator('#researchBilling').check()
                        page.locator('#researchSaveSettings').click()
                        page.wait_for_function('!document.getElementById("researchBilling").checked')
                        page.wait_for_function('document.getElementById("researchAutomaticStatus").textContent.includes("no current reviewed free-search")')
                        assert page.locator('#researchRun').is_disabled()
                        assert not page.locator('#researchBilling').is_checked()
                        page.locator('#researchPause').click()
                        page.wait_for_function('!document.getElementById("researchEnabled").checked')
                        page.locator('#researchCreate').click()
                        page.wait_for_function('document.getElementById("researchSummary").textContent.includes("0/4")')
                        page.locator('#researchManual > summary').click()
                        assert page.locator('.research-query').count() == 4
                        assert page.locator('#researchNext').is_disabled()
                        page.locator('#researchEmployer').select_option('wipro')
                        page.locator('#researchTitle').fill('<img src=x onerror=alert(1)>')
                        page.locator('#researchUrl').fill('https://careers.wipro.com/job/fixture/123')
                        page.locator('#researchAdd').click()
                        page.wait_for_selector('#researchCandidates article')
                        assert page.locator('#researchCandidates img').count() == 0
                        page.locator('#researchVerify').click()
                        page.wait_for_function('document.getElementById("researchCandidates").textContent.includes("Synthetic fixture")')
                        assert page.locator('#researchCandidates').inner_text().count('Synthetic fixture') == 1
                        page.evaluate('''() => {
                            const original=state.payload.jobs[0];
                            const mixed={...original,id:'mixed-fixture',mixed_locations:true,office_experience_confirmed:false,
                              states:['Karnataka','Telangana'],location:'Bengaluru; Hyderabad, India',
                              warnings:['Mixed locations include excluded states: Telangana; an allowed-city option is not guaranteed. Review before applying']};
                            document.getElementById('researchCandidates').insertAdjacentHTML('beforeend',jobCard(mixed));
                        }''')
                        assert 'not guaranteed' in page.locator('[data-job="mixed-fixture"] .job-evidence').inner_text()
                        for theme in ('dark', 'light'):
                            page.evaluate('(theme)=>document.documentElement.dataset.theme=theme', theme)
                            for width in (1440, 768, 390):
                                page.set_viewport_size({'width': width, 'height': 1000})
                                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), (theme, width)
                        assert not errors, errors
                        browser.close()
                    if args.regressions:
                        for script in ('check_workspace_browser.py', 'check_alerts_browser.py', 'check_logs_browser.py', 'check_release_browser.py'):
                            command = [sys.executable, str(Path(__file__).parent / script), '--executable', args.executable]
                            if script != 'check_release_browser.py':
                                command.extend(['--url', url])
                            if script == 'check_logs_browser.py':
                                command.extend(['--db', str(store.path)])
                            subprocess.run(command, check=True, timeout=180)
                finally:
                    service.should_exit = True
                    thread.join(timeout=5)
                    listener.close()
    print('PASS: research planning, safe candidate rendering, bounded verification, both themes, responsive layout; no external requests')


if __name__ == '__main__':
    main()
