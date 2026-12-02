"""Isolated catalogue UI contract: no live employer traffic or activation."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    candidate=dict(id='fixture',company='Fixture Employer',provider='greenhouse',tier='curated',state='unverified',provenance=[dict(commit='fixture')],source_links=['https://employer.example.invalid/careers'])
    payload=dict(stats=dict(source_candidates=62889,company_name_strings=62868,states={'unverified':62889}),candidates=[candidate])
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();requests=[]
        def route(request):
            url=request.request.url
            if '/api/source-catalogue' in url:
                requests.append((request.request.method,url))
                if '/probe/' in url:
                    candidate.update(state='access_or_connector_gap',report=dict(checked_at='2026-12-01',error='Robots restriction; no bypass'))
                    request.fulfill(json=dict(state=candidate['state'],report=candidate['report']))
                else:request.fulfill(json=payload)
            else:request.fulfill(content_type='text/html',body='<title>Fixture</title><section id="sources"></section>')
        page.route('**/*',route)
        page.goto('http://127.0.0.1:8019/')
        page.add_script_tag(content=(BASE/'web/source-catalogue.js').read_text())
        assert not requests
        page.locator('#catalogueQuery').fill('Fixture')
        page.locator('#catalogueSearch').click()
        page.wait_for_function("document.getElementById('catalogueStatus').textContent.includes('62889')")
        assert 'Not a vacancy count' in page.locator('#catalogueStatus').inner_text()
        assert page.get_by_role('link',name='Review source: employer.example.invalid').get_attribute('href')=='https://employer.example.invalid/careers'
        page.get_by_role('button',name='Probe public source').click()
        page.get_by_text('Robots restriction; no bypass',exact=False).wait_for()
        assert not page.get_by_role('button',name='Activate after ownership review').count()
        page.goto('https://fixture.github.io/')
        page.add_script_tag(content=(BASE/'web/source-catalogue.js').read_text())
        count=len(requests);page.locator('#catalogueSearch').click()
        assert 'private local dashboard' in page.locator('#catalogueStatus').inner_text()
        assert len(requests)==count
        browser.close()
    print('PASS: catalogue is lazy, names are not vacancies, ownership links and access failures persist, static pages cannot run probes')


if __name__=='__main__':main()
