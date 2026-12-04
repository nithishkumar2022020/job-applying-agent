"""Measure the actual native toolbar popup in an isolated Chromium/Edge profile."""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent


def measure(context, page):
    worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker')
    worker.evaluate('async()=>{await chrome.action.openPopup()}')
    session = context.new_cdp_session(page)
    target = None
    for attempt in range(40):
        page.wait_for_timeout(100)
        target = next((item for item in session.send('Target.getTargets')['targetInfos'] if item['url'].endswith('/popup.html')), None)
        if target:
            break
    assert target, 'Native extension popup target did not open'
    attached = session.send('Target.attachToTarget', {'targetId': target['targetId'], 'flatten': False})
    replies = []
    session.on('Target.receivedMessageFromTarget', lambda event: replies.append(json.loads(event['message'])))
    expression = '''JSON.stringify({width:innerWidth,height:innerHeight,root:document.documentElement.getBoundingClientRect().width,
                      body:document.body.getBoundingClientRect().width,scroll:document.documentElement.scrollWidth,
                      mode:document.documentElement.dataset.roleatlasView})'''
    for attempt in range(40):
        request_id = attempt + 1
        session.send('Target.sendMessageToTarget', {'sessionId': attached['sessionId'], 'message': json.dumps({
            'id': request_id, 'method': 'Runtime.evaluate', 'params': {'expression': expression, 'returnByValue': True}})})
        for wait in range(10):
            page.wait_for_timeout(50)
            response = next((item for item in replies if item.get('id') == request_id), None)
            if response:
                break
        if response and response.get('result', {}).get('result', {}).get('value'):
            metrics = json.loads(response['result']['result']['value'])
            if metrics['mode'] == 'popup' and metrics['height'] > 100:
                return metrics
    raise AssertionError('Native popup layout did not settle')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as runner:
        root = Path(directory)
        shutil.copytree(BASE / 'extension', root / 'extension', ignore=shutil.ignore_patterns('vendor'))
        context = runner.chromium.launch_persistent_context(str(root / 'browser'), headless=True, executable_path=args.executable,
                      args=['--disable-extensions-except=' + str(root / 'extension'), '--load-extension=' + str(root / 'extension'), '--disable-background-networking'])
        try:
            page = context.pages[0]
            page.goto('about:blank')
            metrics = measure(context, page)
            assert 380 <= metrics['width'] <= 410, metrics
            assert metrics['root'] >= 380 and metrics['body'] >= 380, metrics
            assert metrics['scroll'] <= metrics['width'] + 1, metrics
            assert metrics['height'] <= 600, metrics
            print('PASS: actual toolbar popup stays full-width without horizontal overflow:', metrics)
        finally:
            context.close()


if __name__ == '__main__':
    main()
