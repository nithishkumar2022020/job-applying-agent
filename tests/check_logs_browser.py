"""Test persistent activity UI against an explicit synthetic database, not personal data."""
import argparse
import json
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.discovery import DiscoveryStore
from engine.events import EventLog
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8012')
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--executable')
    args = parser.parse_args()
    if not args.db.exists() or args.db.resolve().is_relative_to(BASE):
        parser.error('Use an existing synthetic DB outside the checkout')
    logs = EventLog(DiscoveryStore(args.db))
    for index in range(230):
        logs.write('Fixture event '+str(index), 'error' if index % 10 == 0 else 'info', 'discovery', 'Fixture employer')
    logs.write('<script>fixture-only</script> token=secret user@example.invalid', 'warning', 'research', 'Other employer')
    expected_errors = len(logs.listing(level='error', source='Fixture employer', query='event 20')['items'])
    expected_warnings = len(logs.listing(level='warning')['items'])
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        context = browser.new_context(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(args.url+'/#sources')
        page.wait_for_selector('#logs .log-line')
        assert page.locator('#logs .log-line').count() == 200
        page.locator('#olderLogs').click()
        page.wait_for_function("document.querySelectorAll('#logs .log-line').length>200")
        assert not page.locator('#followLogs').is_checked()
        page.locator('#logLevel').select_option('error')
        page.locator('#logSource').fill('Fixture employer')
        page.locator('#logQuery').fill('event 20')
        page.locator('#applyLogFilters').click()
        page.wait_for_function("count=>document.querySelectorAll('#logs .log-line').length===count", arg=expected_errors)
        assert page.locator('#logs .log-error').count() == expected_errors
        with page.expect_download() as downloaded:
            page.locator('#downloadLogs').click()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'logs.ndjson'
            downloaded.value.save_as(path)
            assert len([json.loads(line) for line in path.read_text().splitlines()]) == expected_errors
        page.locator('#logLevel').select_option('warning')
        page.locator('#logSource').fill('')
        page.locator('#logQuery').fill('')
        page.locator('#applyLogFilters').click()
        page.wait_for_function("count=>document.querySelectorAll('#logs .log-warning').length===count", arg=expected_warnings)
        assert page.locator('#logs script').count() == 0
        assert 'user@example.invalid' not in page.locator('#logs').inner_text()
        assert 'token=secret' not in page.locator('#logs').inner_text()
        page.route('**/api/logs?**', lambda route: route.abort())
        page.locator('#refreshLogs').click()
        page.wait_for_function("document.getElementById('logStatus').textContent.includes('may be stale')")
        logs.write('Reconnect fixture', 'warning', 'research')
        page.unroute('**/api/logs?**')
        page.locator('#refreshLogs').click()
        page.wait_for_function("document.getElementById('logs').textContent.includes('Reconnect fixture')")
        for theme in ('light', 'dark'):
            page.evaluate('(theme)=>document.documentElement.dataset.theme=theme', theme)
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (theme, width)
        page.evaluate("showTab('assistant')")
        page.wait_for_function("document.getElementById('extensionInstallInfo').textContent.includes('Local version')")
        assert 'not a silent automatic updater' in page.locator('#extensionInstallInfo').inner_text()
        assert not errors, errors
        context.close()
        browser.close()
    print('PASS: persistent history, severity/source/text filters, older pages, pause follow, NDJSON download, redaction/escaping, offline/reconnect, responsive themes and local extension instructions')


if __name__ == '__main__':
    main()
