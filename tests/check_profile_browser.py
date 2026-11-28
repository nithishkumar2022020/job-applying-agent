"""Profile editing regressions with synthetic data and intercepted API requests."""
import argparse
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(SimpleHTTPRequestHandler, directory=str(BASE / 'web')))
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    profile = {
        'personal': {'first_name': 'Fixture', 'full_name': 'Fixture Candidate'},
        'skills_and_experience': {'full_time_months': 6, 'skills': ['Python']},
        'career_details': {'current_notice_period_days': 0, 'minimum_ctc_inr': 500000},
        'education': {'graduation_year': 2025},
    }
    saved = []
    try:
        with sync_playwright() as runner:
            browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
            context = browser.new_context()
            context.add_init_script("localStorage.setItem('wrangler_discovery_backend','http://127.0.0.1:1')")
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))

            def api(route):
                if route.request.url == origin + '/api/profile':
                    if route.request.method == 'POST':
                        saved.append(route.request.post_data_json)
                        route.fulfill(json={'status': 'ok'})
                    else:
                        route.fulfill(json=profile)
                else:
                    route.fulfill(status=503, json={'detail': 'Synthetic feed unavailable'})

            page.route('**/api/**', api)
            page.goto(origin + '/#profile')
            page.wait_for_function("document.getElementById('profileStatus').textContent.includes('Private profile ready')")
            assert page.locator('#profileConnectionHelp').is_hidden()
            assert page.locator('#saveProfile').is_enabled()
            page.locator('#profFirst').fill('Edited Fixture')
            page.locator('#saveProfile').click()
            page.wait_for_function("document.getElementById('profileStatus').textContent.includes('Profile saved')")
            assert saved[0]['personal']['first_name'] == 'Edited Fixture'
            assert page.locator('#exportApplyProfile').is_enabled()
            assert not errors, errors
            context.close()

            context = browser.new_context()
            page = context.new_page()
            page.route('**/api/**', lambda route: route.fulfill(status=503, json={'detail': 'Synthetic backend unavailable'}))
            page.goto(origin + '/#profile')
            page.locator('#profileConnectionHelp').wait_for(state='visible')
            assert page.locator('#profFirst').is_disabled()
            assert page.locator('#saveProfile').is_disabled()
            assert page.locator('#profileConnectionHelp a').get_attribute('href') == 'http://127.0.0.1:8011/#profile'
            assert 'Private profile unavailable' in page.locator('#profileStatus').inner_text()
            context.close()
            browser.close()
        print('PASS: local origin ignores stale backend, editable/saveable profile despite feed failures, unavailable backend shows local recovery link; synthetic data only')
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
