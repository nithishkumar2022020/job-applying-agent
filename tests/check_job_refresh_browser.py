"""Isolated static/live refresh controls; never searches actual employers or triggers GitHub."""
import argparse
import functools
import json
import shutil
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright
from seed_workspace import fixture_store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        shutil.copytree(base / 'web', root / 'web')
        store, profile = fixture_store(root / 'fixture.db')
        snapshot = store.snapshot(profile)
        snapshot['scan']['finished_at'] = '2026-11-29T12:00:00Z'
        (root / 'web/data/jobs.json').write_text(json.dumps(snapshot))
        service = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(SimpleHTTPRequestHandler, directory=str(root / 'web')))
        Thread(target=service.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{service.server_port}'
        try:
            with sync_playwright() as runner:
                browser = runner.chromium.launch(headless=True, executable_path=args.executable)
                page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                errors, starts = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
                page.goto(url)
                page.wait_for_selector('#results article.job')
                assert page.locator('#refreshJobsNow').inner_text() == 'Refresh published jobs'
                assert page.locator('#runCloudSearch').is_visible()
                assert page.locator('#scan').is_disabled()
                snapshot['scan']['finished_at'] = '2026-12-01T12:00:00Z'
                snapshot['jobs'][0]['title'] = 'Newly published fixture AI Engineer'
                page.route('**/data/jobs.json?refresh=*', lambda route: route.fulfill(json=snapshot))
                page.locator('#refreshJobsNow').click()
                page.wait_for_function('document.getElementById("jobRefreshStatus").textContent.includes("Updated published job data")')
                assert 'Newly published fixture' in page.locator('#results').inner_text()
                page.locator('#refreshJobsNow').click()
                page.wait_for_function('document.getElementById("jobRefreshStatus").textContent.includes("No newer scan")')
                page.unroute('**/data/jobs.json?refresh=*')
                page.route('**/data/jobs.json?refresh=*', lambda route: route.fulfill(status=503, body='Unavailable'))
                page.locator('#refreshJobsNow').click()
                page.wait_for_function('document.getElementById("jobRefreshStatus").textContent.includes("failed")')
                assert 'Newly published fixture' in page.locator('#results').inner_text()
                for width in (390, 768, 1440):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                page.evaluate('''() => {state.live=true;state.running=false;window.poll=async()=>{state.running=true;};}''')
                page.wait_for_function('document.getElementById("refreshJobsNow").textContent === "Search jobs now"')
                def start(route):
                    starts.append(route.request.method)
                    route.fulfill(json={'status': 'ok'})
                page.route('**/api/discovery/start', start)
                page.locator('#refreshJobsNow').click()
                page.wait_for_function('document.getElementById("refreshJobsNow").textContent === "Searching…"')
                assert starts == ['POST']
                assert page.locator('#refreshJobsNow').is_disabled()
                assert not page.locator('#runCloudSearch').is_visible()
                assert not errors, errors
                browser.close()
        finally:
            service.shutdown()
            service.server_close()
    print('PASS: visible local search, static snapshot refresh/new-data/unchanged/error retention, workflow handoff and responsive layout; no real search or deployment')


if __name__ == '__main__':
    main()
