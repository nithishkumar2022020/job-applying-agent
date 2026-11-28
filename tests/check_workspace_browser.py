"""Workspace regression against localhost; never opens employers or submits forms."""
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
from engine.employers import employer_directory

BASE = Path(__file__).resolve().parent.parent


def check_pinch(page, selector, zoom_expression):
    bounds = page.locator(selector).bounding_box()
    center_x, center_y = bounds['x'] + bounds['width'] / 2, bounds['y'] + bounds['height'] / 2
    before = page.evaluate(zoom_expression)
    session = page.context.new_cdp_session(page)
    session.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [
        {'x': center_x - 30, 'y': center_y, 'id': 0}, {'x': center_x + 30, 'y': center_y, 'id': 1}]})
    for distance in range(35, 91, 5):
        session.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [
            {'x': center_x - distance, 'y': center_y, 'id': 0}, {'x': center_x + distance, 'y': center_y, 'id': 1}]})
    session.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    page.wait_for_function('(before) => ' + zoom_expression + ' > before', arg=before)
    session.detach()


def check(page, url, snapshot=False):
    errors = []
    external = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url) if not request.url.startswith(('http://127.0.0.1:', 'http://localhost:')) else None)
    page.goto(url)
    page.wait_for_selector('#results article.job', timeout=30000)
    page.evaluate('document.fonts.ready')
    assert page.evaluate('Array.from(document.fonts).every(font => font.status === "loaded")')
    assert page.locator('#states input').count() == 37
    assert page.locator('#filterPanel details').first.locator('#experienceFilter').count() == 1
    assert page.locator('#experienceFilter').input_value() == '1'
    assert page.locator('#salaryException').is_checked()
    assert page.locator('html').get_attribute('data-theme') == 'light'
    page.locator('#results article.job').first.click(position={'x': 6, 'y': 8})
    assert page.locator('#jobDialog').is_visible()
    page.keyboard.press('Escape')
    page.wait_for_function("!document.getElementById('jobDialog').open")
    page.locator('#results .company-name').first.click()
    assert page.locator('#jobDialog').is_visible()
    page.keyboard.press('Escape')
    page.wait_for_function("!document.getElementById('jobDialog').open")
    page.locator('#results .company-name').first.evaluate('''element => {
      const range=document.createRange();range.selectNodeContents(element);
      const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);
      element.dispatchEvent(new MouseEvent('click',{bubbles:true}));
    }''')
    assert not page.locator('#jobDialog').is_visible()
    page.evaluate('window.getSelection().removeAllRanges()')
    page.locator('#results a.apply').first.evaluate("element => element.addEventListener('click',event=>event.preventDefault(),{once:true})")
    page.locator('#results a.apply').first.click()
    assert not page.locator('#jobDialog').is_visible()
    page.locator('#results [data-preview]').first.click()
    assert page.locator('#jobDialog').is_visible()
    bounds = page.locator('#jobDialog').bounding_box()
    assert abs(bounds['x'] + bounds['width'] / 2 - page.viewport_size['width'] / 2) < 12
    assert page.locator('body').evaluate('(element) => getComputedStyle(element).overflow') == 'hidden'
    page.keyboard.press('Escape')
    page.wait_for_function("!document.getElementById('jobDialog').open && !document.body.classList.contains('dialog-open')")
    assert page.evaluate("document.activeElement.hasAttribute('data-preview')")
    page.locator('#results [data-preview]').first.click()
    page.keyboard.press('Tab')
    assert page.evaluate("document.getElementById('jobDialog').contains(document.activeElement)")
    page.mouse.click(5, 5)
    page.wait_for_function("!document.getElementById('jobDialog').open")
    assert page.locator('#results a.apply').first.get_attribute('rel') == 'noopener noreferrer'
    assert 'Public Sans' in page.locator('body').evaluate('(element) => getComputedStyle(element).fontFamily')
    page.locator('#mapView').click()
    page.wait_for_selector('.city-marker')
    page.wait_for_function("document.querySelectorAll('.leaflet-overlay-pane path').length > 20")
    page.wait_for_selector('.state-label:not(.minor-state)')
    assert page.locator('.state-label').count() == 36
    initial_zoom = page.evaluate('jobMapView.map.getZoom()')
    page.locator('#jobMap').hover()
    page.mouse.wheel(0, -300)
    page.wait_for_function('(zoom) => jobMapView.map.getZoom() > zoom', arg=initial_zoom)
    page.locator('#themeToggle').click()
    assert page.evaluate("jobMapView.landLayer.getLayers()[0].options.fillColor === getComputedStyle(document.documentElement).getPropertyValue('--map-land').trim()")
    assert page.evaluate("jobMapView.stateLayer.getLayers()[0].options.fillColor === getComputedStyle(document.documentElement).getPropertyValue('--map-states').trim()")
    page.locator('#themeToggle').click()
    assert page.evaluate("jobMapView.landLayer.getLayers()[0].options.fillColor === getComputedStyle(document.documentElement).getPropertyValue('--map-land').trim()")
    assert 'not verified office addresses' in page.locator('.map-precision').inner_text()
    if snapshot:
        page.locator('#mapCities [data-map-city="unplaced"]').click()
        assert page.locator('#mapJobs article.job').count() == 1
        assert 'Graduate Python Engineer' in page.locator('#mapJobs').inner_text()
        assert 'without a usable city pin' in page.locator('#mapSummary').inner_text()
    page.locator('#mapCities [data-map-city]').nth(1).click()
    assert page.locator('#mapJobs article.job').count() > 0
    page.locator('#mapJobs [data-preview]').first.click()
    assert page.locator('#jobDialog').is_visible()
    page.keyboard.press('Escape')
    page.locator('#clearMapCity').click()
    page.locator('#query').fill('unique-map-no-matches-739351')
    assert page.locator('.city-marker').count() > 0
    page.locator('#applyFilters').click()
    assert page.locator('.city-marker').count() == 0
    assert page.locator('#mapJobs article.job').count() == 0
    page.locator('#resetFilters').click()
    assert page.locator('.city-marker').count() > 0
    page.locator('#fitMap').click()
    page.locator('#listView').click()
    before = page.locator('#results article.job').count()
    page.locator('#query').fill('unique-nonexistent-role-739351')
    assert page.locator('#results article.job').count() == before
    page.locator('#applyFilters').click()
    assert page.locator('#results article.job').count() == 0
    page.locator('#resetFilters').click()
    assert page.locator('#results article.job').count() > 0

    page.locator('#results [data-save]').first.click()
    assert not page.locator('#jobDialog').is_visible()
    page.locator('[data-tab="saved"]').click()
    assert page.locator('#savedResults article.job').count() == 1
    page.locator('[data-tab="jobs"]').click()
    page.locator('#results [data-details]').first.click()
    assert page.locator('#jobDialog').is_visible()
    assert page.locator('#dialogBody .description').is_visible()
    assert page.locator('#dialogBody a.apply').get_attribute('rel') == 'noopener noreferrer'
    page.keyboard.press('Escape')
    assert not page.locator('#jobDialog').is_visible()

    page.locator('[data-tab="employers"]').click()
    assert page.locator('.company-card').count() > 0
    page.locator('#companyQuery').fill('Microsoft')
    page.locator('#applyCompanyFilters').click()
    assert page.locator('.company-card').count() == 1
    assert 'Microsoft' in page.locator('.company-card').inner_text()
    page.locator('#companyQuery').fill('')
    page.locator('#applyCompanyFilters').click()
    page.locator('#moreCompanies').click()
    assert page.locator('.company-card').count() == 60

    for tab in ['assistant', 'applications', 'sources', 'profile']:
        page.locator(f'[data-tab="{tab}"]').click()
        assert page.locator(f'#{tab}').is_visible()
    if snapshot:
        assert page.locator('#profileEditor').is_disabled()
        assert page.locator('#profEmail').input_value() == ''
        assert page.locator('#downloadExtension').is_disabled()
        assert page.locator('#scan').is_disabled()
    else:
        assert page.locator('#profNotice').input_value() == '0'
        assert page.locator('#downloadExtension').is_enabled()

    page.locator('#themeToggle').click()
    assert page.locator('html').get_attribute('data-theme') == 'dark'
    page.locator('#themeToggle').click()
    assert page.locator('html').get_attribute('data-theme') == 'light'
    page.set_viewport_size({'width': 390, 'height': 844})
    page.locator('[data-tab="jobs"]').click()
    page.locator('#mapView').click()
    assert page.locator('#jobMap').is_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.locator('#listView').click()
    for tab in ['jobs', 'employers', 'assistant', 'profile']:
        page.locator('#mobileMenu').click()
        page.locator(f'[data-tab="{tab}"]').click()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), tab
    page.locator('#mobileMenu').click()
    page.locator('[data-tab="jobs"]').click()
    page.locator('#mobileFilters').click()
    assert page.locator('#filterPanel').is_visible()
    page.locator('#filterPanel details').filter(has=page.locator('#stateSearch')).locator('summary').click()
    page.locator('[data-select="states"][data-checked="true"]').click()
    assert page.locator('#states input:not(:checked)').count() == 0
    page.locator('#states input[value="Karnataka"]').uncheck()
    page.locator('#applyFilters').click()
    assert not page.locator('#states input[value="Karnataka"]').is_checked()
    assert not errors, errors
    assert not external, external


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    parser.add_argument('--url', default='http://127.0.0.1:8011')
    args = parser.parse_args()
    temporary = tempfile.TemporaryDirectory()
    static = Path(temporary.name) / 'web'
    shutil.copytree(BASE / 'web', static)
    store, profile = fixture_store(Path(temporary.name) / 'fixture.db')
    (static / 'data').mkdir(exist_ok=True)
    (static / 'data/jobs.json').write_text(json.dumps(store.snapshot(profile)))
    (static / 'data/employers.json').write_text(json.dumps(employer_directory(BASE)))
    server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(SimpleHTTPRequestHandler, directory=str(static)))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as runner:
            browser = runner.chromium.launch(headless=True, args=['--enable-unsafe-swiftshader'], **({'executable_path': args.executable} if args.executable else {}))
            for url, snapshot in [(args.url, False), (f'http://127.0.0.1:{server.server_port}', True)]:
                context = browser.new_context(viewport={'width': 1600, 'height': 1100})
                check(context.new_page(), url, snapshot)
                context.close()
            context = browser.new_context(viewport={'width': 1280, 'height': 900})
            page = context.new_page()
            page.route('**/vendor/leaflet/leaflet.js', lambda route: route.abort())
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.wait_for_selector('#results article.job')
            page.locator('#mapView').click()
            assert 'Interactive map unavailable' in page.locator('#mapNotice').inner_text()
            page.locator('#mapCities [data-map-city="unplaced"]').click()
            assert page.locator('#mapJobs article.job').count() == 1
            context.close()
            context = browser.new_context(viewport={'width': 1600, 'height': 1100})
            page = context.new_page()
            external = []
            page.on('request', lambda request: external.append(request.url) if not request.url.startswith(('http://127.0.0.1:', 'http://localhost:', 'blob:')) else None)
            page.goto(args.url)
            page.wait_for_selector('#results article.job')
            page.locator('#mapView').click()
            page.locator('#toggleMap3d').click()
            page.wait_for_function("!document.getElementById('toggleMap3d').disabled", timeout=25000)
            assert page.locator('#jobMap3d').is_visible(), page.locator('#mapNotice').inner_text()
            page.wait_for_function('jobMapView.threeD.map.loaded()', timeout=20000)
            assert page.evaluate('jobMapView.threeD.map.getPitch()') > 0
            assert page.evaluate("Boolean(jobMapView.threeD.map.getLayer('ra-job-columns'))")
            assert page.locator('.scene-city').count() > 0
            assert 'not buildings or terrain height' in page.locator('#mapNotice').inner_text()
            initial_zoom = page.evaluate('jobMapView.threeD.map.getZoom()')
            page.locator('#jobMap3d').hover()
            page.mouse.wheel(0, -300)
            page.wait_for_function('(zoom) => jobMapView.threeD.map.getZoom() > zoom', arg=initial_zoom)
            page.locator('#themeToggle').click()
            assert page.evaluate("jobMapView.threeD.map.getPaintProperty('water','background-color') === getComputedStyle(document.documentElement).getPropertyValue('--map-water').trim()")
            assert page.evaluate("jobMapView.threeD.map.getPaintProperty('ra-state-fill','fill-color') === getComputedStyle(document.documentElement).getPropertyValue('--map-states').trim()")
            assert page.evaluate('jobMapView.threeD.map.scrollZoom.isEnabled()')
            assert page.evaluate('jobMapView.threeD.map.touchZoomRotate.isEnabled()')
            page.locator('#themeToggle').click()
            assert not external, external
            styles = []
            def mock_style(route):
                styles.append(route.request.url)
                route.fulfill(status=200, content_type='application/json', body=json.dumps({
                    'version': 8, 'sources': {}, 'layers': [{'id': 'fixture-background', 'type': 'background', 'paint': {'background-color': '#eef2f7'}}]}))
            page.route('https://tiles.openfreemap.org/**', mock_style)
            page.locator('.map-detail-settings summary').click()
            page.locator('#streetDetails').check()
            page.wait_for_function("Boolean(jobMapView.threeD.map.getLayer('ra-state-lines'))", timeout=15000)
            assert page.evaluate('jobMapView.threeD.online')
            page.locator('#themeToggle').click()
            page.wait_for_function("Boolean(jobMapView.threeD.map.getLayer('ra-state-lines'))", timeout=15000)
            assert styles[-1].endswith('/dark')
            page.locator('#themeToggle').click()
            page.wait_for_function("Boolean(jobMapView.threeD.map.getLayer('ra-state-lines'))", timeout=15000)
            assert styles[-1].endswith('/liberty')
            page.locator('#streetDetails').uncheck()
            page.wait_for_function("Boolean(jobMapView.threeD.map.getLayer('ra-state-lines'))", timeout=15000)
            assert not page.evaluate('jobMapView.threeD.online')
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.locator('#toggleMap3d').click()
            assert page.locator('#jobMap').is_visible()
            page.locator('#mapJobs [data-preview]').first.click()
            assert page.locator('#jobDialog').is_visible()
            bounds = page.locator('#jobDialog').bounding_box()
            assert bounds['x'] >= 0 and bounds['x'] + bounds['width'] <= 390
            page.locator('#closeDialog').click()
            context.close()
            context = browser.new_context()
            page = context.new_page()
            page.route('**/maplibre-gl.mjs', lambda route: route.abort())
            page.goto(args.url)
            page.wait_for_selector('#results article.job')
            page.locator('#mapView').click()
            page.locator('#toggleMap3d').click()
            page.wait_for_function("!document.getElementById('toggleMap3d').disabled")
            assert '3D rendering unavailable' in page.locator('#mapNotice').inner_text()
            assert page.locator('#jobMap').is_visible()
            context.close()
            context = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
            page = context.new_page()
            page.goto(args.url)
            page.wait_for_selector('#results article.job')
            page.locator('#mapView').click()
            page.locator('#jobMap').scroll_into_view_if_needed()
            check_pinch(page, '#jobMap', 'jobMapView.map.getZoom()')
            page.locator('#toggleMap3d').click()
            page.wait_for_function('jobMapView.threeD && jobMapView.threeD.map.loaded()', timeout=30000)
            page.locator('#jobMap3d').scroll_into_view_if_needed()
            check_pinch(page, '#jobMap3d', 'jobMapView.threeD.map.getZoom()')
            context.close()
            context = browser.new_context(viewport={'width': 1600, 'height': 1100}, reduced_motion='reduce')
            page = context.new_page()
            page.goto(args.url)
            page.wait_for_selector('#results article.job')
            page.evaluate("revealSurface(document.getElementById('jobs'))")
            assert page.evaluate('document.getAnimations().length') == 0
            page.locator('#results article.job').first.click(position={'x': 6, 'y': 8})
            assert page.locator('#jobDialog').is_visible()
            assert page.locator('#jobDialog').evaluate("element => getComputedStyle(element).animationName") == 'none'
            assert page.evaluate('document.getAnimations().length') == 0
            context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        temporary.cleanup()
    print('PASS: whole-row opening, independent Save/Apply, copy selection, reduced motion, centred overlays, dark/light maps, wheel/pinch, live/static mobile, privacy and fallbacks')


if __name__ == '__main__':
    main()
