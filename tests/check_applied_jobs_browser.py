"""Synthetic static-dashboard regression; no employer requests or submissions."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(executable):
    web = Path(__file__).resolve().parents[1] / 'web'
    payload = json.loads((web / 'data/jobs.json').read_text())
    template = payload['jobs'][0]
    payload['jobs'] = [{**template, 'id': 'applied-fixture', 'title': 'Fixture AI Engineer',
                        'company': 'Fixture Employer', 'category': 'product', 'status': 'shortlisted',
                        'active': True, 'states': ['Delhi'], 'work_mode': 'hybrid', 'minimum_years': 0,
                        'annual_salary_inr': None, 'apply_url': 'https://careers.example.invalid/jobs/123'}]
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=executable, headless=True)
        page = browser.new_page()

        def route(request):
            from urllib.parse import urlsplit
            target = urlsplit(request.request.url)
            if target.netloc != 'roleatlas.fixture.invalid':
                request.abort()
                return
            relative = target.path.lstrip('/') or 'index.html'
            if relative == 'data/jobs.json':
                request.fulfill(json=payload)
                return
            path = (web / relative).resolve()
            if not path.is_relative_to(web) or not path.is_file():
                request.fulfill(status=404, body='Not found')
                return
            import mimetypes
            request.fulfill(body=path.read_bytes(), content_type=mimetypes.guess_type(path)[0] or 'application/octet-stream')

        page.route('**/*', route)
        page.goto('https://roleatlas.fixture.invalid/')
        page.wait_for_selector('#results [data-job="applied-fixture"]')
        page.once('dialog', lambda dialog: dialog.dismiss())
        page.click('#results [data-mark-applied]')
        assert page.locator('#results article.job').count() == 1
        page.once('dialog', lambda dialog: dialog.accept())
        page.click('#results [data-mark-applied]')
        page.wait_for_function('document.querySelectorAll("#results article.job").length === 0')
        page.reload()
        page.wait_for_function('state.filters !== null')
        assert page.locator('#results article.job').count() == 0
        page.check('#showAppliedJobs')
        assert page.locator('#results article.job').count() == 1
        assert 'Applied · recorded' in page.locator('#results').inner_text()
        assert page.locator('#results [data-mark-applied]').count() == 0
        assert page.locator('#results a.apply').inner_text() == 'View original listing'
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
        page.click('#results [data-save]')
        page.evaluate('showTab("saved")')
        assert 'Applied · recorded' in page.locator('#savedResults').inner_text()
        browser.close()
    print('PASS: cancel/confirm, persistence after reload, hidden by default, applied badge, saved status; static fixtures only')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    check(parser.parse_args().executable)
