"""Isolated fixture checks for the soft-design/evidence release; no employer requests."""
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

BASE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        shutil.copytree(BASE / 'web', root / 'web')
        store, profile = fixture_store(root / 'fixture.db')
        snapshot = store.snapshot(profile)
        first = snapshot['jobs'][0]
        first['aliases'] = ['legacy-bookmark']
        second = snapshot['jobs'][1]
        second.update(office_experience_confirmed=False, match_track='graduate_technical')
        second['freshness']['status'] = 'cached'
        (root / 'web/data/jobs.json').write_text(json.dumps(snapshot))
        server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(SimpleHTTPRequestHandler, directory=str(root / 'web')))
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as runner:
                browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
                context = browser.new_context(viewport={'width': 1600, 'height': 1100})
                page = context.new_page()
                page.add_init_script("localStorage.setItem('roleatlas_saved', JSON.stringify(['legacy-bookmark','missing-record']));")
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.wait_for_selector('#results article.job')
                assert page.locator('#results article.job').count() == 3
                page.locator('#confirmedFit').check()
                assert page.locator('#results article.job').count() == 3
                page.locator('#applyFilters').click()
                assert page.locator('#results article.job').count() == 2
                page.locator('#confirmedFit').uncheck()
                page.locator('#roleTrack').select_option('graduate_technical')
                page.locator('#applyFilters').click()
                assert page.locator('#results article.job').count() == 1
                page.locator('#roleTrack').select_option('all')
                page.locator('#freshnessFilter').select_option('review')
                page.locator('#applyFilters').click()
                assert page.locator('#results article.job').count() == 1
                page.locator('#freshnessFilter').select_option('all')
                page.locator('#applyFilters').click()
                page.evaluate("showTab('saved')")
                assert page.locator('#savedResults article.job').count() == 1
                assert page.locator('.saved-unavailable').count() == 1
                assert 'not proof' in page.locator('.saved-unavailable').inner_text()
                assert json.loads(page.evaluate("localStorage.getItem('roleatlas_saved')")) == ['missing-record', first['id']]
                page.locator('[data-unsave="missing-record"]').click()
                assert page.locator('.saved-unavailable').count() == 0
                page.evaluate("showTab('jobs')")
                for theme in ('light', 'dark'):
                    page.evaluate('(theme)=>{document.documentElement.dataset.theme=theme}', theme)
                    page.wait_for_timeout(350)
                    tokens = page.evaluate("Object.fromEntries(['--bg','--ink','--accent'].map(key=>[key,getComputedStyle(document.documentElement).getPropertyValue(key).trim()]))")
                    assert tokens['--accent'] == ('#a3442d' if theme == 'light' else '#e9a789')
                    assert page.evaluate('''() => {
                      const styles=getComputedStyle(document.documentElement);
                      const luminance=key=>{
                        let hex=styles.getPropertyValue(key).trim().slice(1);
                        if(hex.length===3)hex=hex.split('').map(char=>char+char).join('');
                        const values=[0,2,4].map(offset=>parseInt(hex.slice(offset,offset+2),16)/255).map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4);
                        return values[0]*.2126+values[1]*.7152+values[2]*.0722;
                      };
                      return [['--ink','--bg',4.5],['--muted','--surface',4.5],['--faint','--surface',4.5],['--accent','--surface',4.5],['--accent-ink','--accent',4.5],['--control-line','--surface',3]].every(([first,second,minimum])=>(Math.max(luminance(first),luminance(second))+.05)/(Math.min(luminance(first),luminance(second))+.05)>=minimum);
                    }'''), theme
                    for width in (1600, 1024, 800, 768, 390):
                        page.set_viewport_size({'width': width, 'height': 1100})
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (theme, width)
                        if width <= 700 and not page.locator('#filterPanel').is_visible():
                            page.locator('#mobileFilters').click()
                        panel = page.locator('#filterPanel')
                        panel.evaluate("element=>element.querySelectorAll('details').forEach(section=>section.open=true)")
                        assert panel.evaluate("element=>getComputedStyle(element).paddingLeft") == ('16px' if width <= 700 else '24px')
                        for control in ('#experienceFilter', '#roleTrack', '#freshnessFilter'):
                            bounds = page.locator(control).bounding_box()
                            outer = panel.bounding_box()
                            assert bounds and bounds['x'] >= outer['x'] and bounds['x'] + bounds['width'] <= outer['x'] + outer['width'], (theme, width, control)
                            assert page.locator(control).evaluate('element=>parseFloat(getComputedStyle(element).paddingRight)') >= 38
                        if width <= 700:
                            page.locator('#applyFilters').click()
                        page.locator('#results article.job').first.click(position={'x': 6, 'y': 8})
                        dialog = page.locator('#jobDialog')
                        assert dialog.is_visible()
                        bounds = dialog.bounding_box()
                        assert bounds['x'] >= 0 and bounds['x'] + bounds['width'] <= width
                        assert 'Source-backed evidence' in dialog.inner_text()
                        page.keyboard.press('Escape')
                        page.wait_for_function("!document.getElementById('jobDialog').open")
                page.set_viewport_size({'width': 1600, 'height': 1100})
                page.evaluate("document.documentElement.dataset.theme='light'; document.activeElement.blur(); document.getElementById('filterPanel').scrollTop=0; window.scrollTo(0,0)")
                page.wait_for_timeout(350)
                page.screenshot(path='/tmp/roleatlas-soft-light.png', full_page=True)
                page.evaluate("document.documentElement.dataset.theme='dark'")
                page.wait_for_timeout(350)
                page.screenshot(path='/tmp/roleatlas-soft-dark.png', full_page=True)
                context.close()
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
    print('PASS: explicit evidence filters, saved aliases/static unavailable state, shared palette, padded controls, 390/768/800/1024/1600 reflow and centred overlays')


if __name__ == '__main__':
    main()
