"""Fixture-only browser notification checks. These do not prove real OS delivery."""
import argparse
import json

from playwright.sync_api import sync_playwright

MOCK = '''
window.notificationRequests=0;window.testNotifications=[];window.failNotification=false;
class FixtureNotification {
  static permission='granted';
  static async requestPermission(){window.notificationRequests++;return FixtureNotification.permission;}
  constructor(title,options){if(window.failNotification)throw new Error('Fixture notification failure');this.title=title;this.options=options;window.testNotifications.push(this);}
  close(){}
}
window.Notification=FixtureNotification;
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8012')
    parser.add_argument('--executable')
    args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        context = browser.new_context(viewport={'width': 1600, 'height': 1100})
        context.add_init_script(MOCK)
        rows, claims, acknowledgements = [], [], []

        def route(request):
            path = request.request.url.split('/api/', 1)[1]
            if path == 'engine':
                body = dict(running=True, enabled=True, reason='Waiting for next search', next_scan=None, next_research=None)
            elif path == 'alerts/claim':
                pending = [item for item in rows if item['delivery'] == 'pending']
                for item in pending:
                    item['delivery'] = 'claimed'
                claims.append(len(pending))
                body = dict(token='fixture-token', items=pending)
            elif path == 'alerts/ack':
                data = request.request.post_data_json
                acknowledgements.append(data)
                for item in rows:
                    if item['id'] in data['ids']:
                        if data['action'] == 'read':
                            item['read_at'] = '2026-11-28T09:00:00Z'
                        else:
                            item['delivery'] = 'pending' if data['action'] == 'release' else 'requested'
                body = dict(status='ok')
            elif path.startswith('alerts'):
                body = dict(items=list(reversed(rows)), unread=sum(not item['read_at'] for item in rows), next_cursor=None)
            else:
                request.continue_()
                return
            request.fulfill(status=200, content_type='application/json', body=json.dumps(body))

        context.route('**/api/**', route)
        first = context.new_page()
        first.goto(args.url)
        first.wait_for_selector('#results article.job')
        identifier = first.locator('#results article.job').first.get_attribute('data-job')

        def append(identifier_number):
            rows.append(dict(id=identifier_number, kind='strong', job_id=identifier, title='Fixture job', company='<img src=x>', body='Experience and office confirmed; pay unverified', created_at='2026-11-28T09:00:00Z', read_at=None, delivery='pending'))

        append(1)
        first.evaluate("showTab('sources')")
        first.evaluate('RoleAtlasAlerts.refresh()')
        assert first.evaluate('notificationRequests') == 0
        assert first.evaluate('testNotifications.length') == 0
        assert first.locator('#alertList img').count() == 0
        first.locator('#browserAlerts').click()
        first.wait_for_function('testNotifications.length===1')
        first.wait_for_function("document.getElementById('browserAlerts').textContent==='Disable browser alerts'")
        assert rows[0]['read_at'] is None
        second = context.new_page()
        second.goto(args.url)
        second.wait_for_selector('#results article.job')
        second.evaluate('RoleAtlasAlerts.refresh()')
        assert first.evaluate('testNotifications.length') + second.evaluate('testNotifications.length') == 1
        first.evaluate('testNotifications[0].onclick()')
        first.wait_for_selector('#jobDialog[open]')
        assert rows[0]['read_at'] is not None
        first.keyboard.press('Escape')
        first.wait_for_function("!document.getElementById('jobDialog').open")
        append(2)
        append(3)
        first.evaluate('RoleAtlasAlerts.refresh()')
        first.wait_for_function('testNotifications.length===2')
        assert first.evaluate('testNotifications[1].title') == '2 RoleAtlas updates'
        second.close()
        first.evaluate('window.failNotification=true')
        append(4)
        first.evaluate('RoleAtlasAlerts.refresh()')
        assert rows[-1]['delivery'] == 'pending'
        assert rows[-1]['read_at'] is None
        first.evaluate("window.failNotification=false;Notification.permission='denied'")
        first.evaluate('RoleAtlasAlerts.refresh()')
        assert rows[-1]['delivery'] == 'pending'
        assert 'blocked' in first.locator('#browserAlertStatus').inner_text()
        first.evaluate("Notification.permission='granted'")
        first.evaluate('RoleAtlasAlerts.refresh()')
        first.wait_for_function("!document.getElementById('testBrowserAlerts').disabled")
        count = first.evaluate('testNotifications.length')
        first.evaluate("showTab('sources')")
        first.locator('#testBrowserAlerts').click()
        assert first.evaluate('testNotifications.length') == count + 1
        assert first.evaluate('testNotifications.at(-1).title') == 'RoleAtlas notification test'
        first.evaluate("showTab('sources')")
        for width in (1600, 768, 390):
            first.set_viewport_size({'width': width, 'height': 1000})
            assert first.evaluate('document.documentElement.scrollWidth<=innerWidth'), width
        assert any(item['action'] == 'release' for item in acknowledgements)
        context.close()
        browser.close()
    print('PASS: opt-in, multi-tab suppression, catch-up batching, click-to-read/open, escaped inbox, permission denial, constructor failure recovery and responsive panel. OS delivery not asserted.')


if __name__ == '__main__':
    main()
