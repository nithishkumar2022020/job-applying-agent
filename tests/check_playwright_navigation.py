"""Intercepted full-document POST navigation; no real employer requests."""
import argparse
from pathlib import Path
from urllib.parse import parse_qs

from playwright.sync_api import sync_playwright

from engine.playwright_application import PlaywrightApplication, RunApproval


BASE = Path(__file__).resolve().parent.parent
URL = 'https://application.example.invalid/contact'
NEXT = 'https://application.example.invalid/review'
OTHER = 'https://unapproved.example.invalid/receive'
PROFILE = dict(personal=dict(first_name='Fixture', email='candidate@example.invalid'),
               socials={}, education={}, skills_and_experience=dict(full_time_months=6))
START = '''<title>Fixture application</title><ol><li aria-current=step>Contact</li><li>Review</li></ol>
<form action="TARGET" method=post><label>First name<input name=first required></label>
<label>Email<input type=email name=email required></label><button type=submit>Next</button></form>'''
FINAL = '''<title>Fixture application</title><ol><li>Contact</li><li aria-current=step>Review</li></ol>
<form><label>I certify<input type=checkbox id=consent required></label>
<button type=submit>Submit application</button></form>
<script>window.submissions=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++};</script>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        checks = 0
        def scenario(*, approved=(), target=NEXT, wrong_step=False, redirect=False, interrupt=False, preserved=False):
            page = browser.new_page()
            received = []
            posts = []
            def route(request):
                received.append(request.request.url)
                if request.request.method == 'POST':
                    posts.append((request.request.url, parse_qs(request.request.post_data or '')))
                    if interrupt:
                        request.abort()
                    elif redirect:
                        request.fulfill(status=303, headers={'Location': OTHER})
                    else:
                        request.fulfill(content_type='text/html', body=FINAL.replace('aria-current=step>Review', 'aria-current=step>Payment') if wrong_step else FINAL)
                elif request.request.url == URL:
                    body = START.replace('TARGET', target)
                    if preserved:
                        body = body.replace('name=first required', 'name=first required value="Existing candidate answer"')
                    request.fulfill(content_type='text/html', body=body)
                else:
                    request.abort()
            page.route('**/*', route)
            page.goto(URL)
            runner = PlaywrightApplication(BASE, lambda: PROFILE)
            result = runner.run(page, RunApproval(URL, enter_saved_facts=True, advance_steps=True, step_urls=approved))
            return page, result, received, posts

        page, result, received, posts = scenario()
        assert result['state'] == 'paused' and result['next_clicks'] == 0 and not posts, result
        assert page.locator('[name=first]').input_value() == 'Fixture'
        page.close(); checks += 1

        page, result, received, posts = scenario(approved=(NEXT,))
        assert result['state'] == 'final_review' and result['next_clicks'] == 1, result
        assert posts == [(NEXT, dict(first=['Fixture'], email=['candidate@example.invalid']))], posts
        assert not page.locator('#consent').is_checked()
        assert page.evaluate('window.submissions') == 0
        assert any(item['event'] == 'approved_native_post_step_verified' for item in result['events'])
        page.close(); checks += 1

        page, result, received, posts = scenario(approved=(NEXT,), wrong_step=True)
        assert result['state'] == 'manual' and len(posts) == 1, result
        assert result['handoff_reason'] == 'unexpected_native_step', result
        assert not page.locator('#consent').is_checked()
        assert page.evaluate('window.submissions') == 0
        page.close(); checks += 1

        page, result, received, posts = scenario(approved=(NEXT,), redirect=True)
        assert result['state'] == 'manual' and len(posts) == 1, result
        assert OTHER not in received
        assert any(item['event'] == 'unapproved_navigation_observed' for item in result['events']), result
        page.close(); checks += 1

        page, result, received, posts = scenario(approved=(NEXT,), interrupt=True)
        assert result['state'] == 'manual' and len(posts) == 1, result
        assert result['navigation_outcome_may_be_unknown'] is True
        page.close(); checks += 1

        page, result, received, posts = scenario(target=URL)
        assert result['state'] == 'final_review' and result['next_clicks'] == 1, result
        assert len(posts) == 1 and posts[0][0] == URL
        page.close(); checks += 1

        page, result, received, posts = scenario(approved=(NEXT,), preserved=True)
        assert result['state'] == 'final_review' and len(posts) == 1, result
        assert posts[0][1]['first'] == ['Existing candidate answer']
        assert result['fields_filled'] == 1, result
        page.close(); checks += 1

        try:
            RunApproval(URL, enter_saved_facts=True, step_urls=(OTHER,)).validate()
            raise AssertionError('Cross-origin step approval was accepted')
        except ValueError:
            checks += 1
        browser.close()
    print(f'PASS: {checks} full-document navigation checks, exact URL approvals, native POST evidence, expected-step validation, same-URL reload, preserved answers, unapproved redirect handoff and interrupted no-retry handoff; zero final submissions')


if __name__ == '__main__':
    main()
