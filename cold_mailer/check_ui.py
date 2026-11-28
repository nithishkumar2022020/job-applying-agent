"""Optional isolated Chromium smoke check. Uses synthetic contacts, never mail."""

import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from cold_mailer.server import PRODUCT_DIR, create_app


def main():
    screenshots = PRODUCT_DIR / "data/checks"
    screenshots.mkdir(parents=True, exist_ok=True)
    errors = []
    external_requests = []
    with tempfile.TemporaryDirectory(prefix="correspond-ui-") as directory:
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        server = uvicorn.Server(uvicorn.Config(create_app(base_dir=directory), log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            if not server.started:
                raise RuntimeError("Isolated UI test server did not start")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, executable_path=os.environ.get("CORRESPOND_BROWSER_EXECUTABLE"))
                context = browser.new_context(viewport={"width": 1440, "height": 1120}, accept_downloads=True)
                def local_only(route):
                    if route.request.url.startswith(base + "/"):
                        route.continue_()
                    else:
                        external_requests.append(route.request.url)
                        route.abort()
                context.route("**/*", local_only)
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base)
                expect(page.locator("#identityEmail")).to_have_text("candidate@example.com")
                expect(page.locator("#connectionAlert")).to_be_hidden()
                expect(page.locator("#refinementStatus")).to_contain_text("Cloud disabled")
                expect(page.locator("#cloudRefineButton")).to_be_disabled()
                assert page.locator("#metricContacts").inner_text() == "0"
                page.screenshot(path=str(screenshots / "desktop-empty.png"), full_page=True)
                page.get_by_role("button", name="Contact library", exact=True).click()
                expect(page.locator("#sourceTotal")).to_have_text("3")
                page.locator('[data-source="xrise-careers"]').click()
                expect(page.locator('#contactForm [name="email"]')).to_have_value("career@xriseai.com")
                expect(page.locator('#contactForm [name="attestation"]')).not_to_be_checked()
                page.locator('#contactForm [data-close="contactDialog"]').first.click()
                expect(page.locator("#metricContacts")).to_have_text("0")
                page.get_by_role("button", name="Draft studio", exact=False).first.click()
                page.get_by_role("button", name="Add your first contact", exact=True).click()
                form = page.locator("#contactForm")
                form.locator('[name="company"]').fill("Fixture Studio")
                form.locator('[name="email"]').fill("careers@fixture.example")
                form.locator('[name="source_url"]').fill("https://fixture.example/careers")
                form.locator('[name="attestation"]').check()
                form.get_by_role("button", name="Save contact", exact=True).click()
                expect(page.locator("#contactDialog")).not_to_be_visible()
                expect(page.locator("#metricContacts")).to_have_text("1")
                page.get_by_role("button", name="New introduction", exact=True).click()
                page.locator('#draftForm [name="role"]').fill("Generative AI Engineer")
                page.locator("#draftForm").get_by_role("button", name="Create draft", exact=True).click()
                expect(page.locator("#editorForm")).to_be_visible()
                expect(page.locator("#approveButton")).to_be_disabled()
                body = page.locator('#editorForm [name="body"]')
                assert "6 months of full-time" in body.input_value()
                assert "Separately" in body.input_value()
                page.locator('#factsConfirmed').check()
                page.locator('#localRefineButton').click()
                expect(page.locator('#reviewQueue')).to_contain_text('Local deterministic layout · not AI · ready')
                expect(page.locator('#reviewQueue')).to_contain_text('pending → ready')
                page.locator('#reviewQueue summary').click()
                expect(page.locator('#reviewQueue pre').last).to_contain_text('6 months of full-time')
                page.on('dialog', lambda dialog: dialog.accept())
                page.locator('[data-review-action="apply"]').click()
                expect(page.locator('#editorPane small').first).to_contain_text('Revision 2')
                expect(page.locator('#reviewQueue')).to_contain_text('applied')
                expect(page.locator('#reviewedCheckbox')).not_to_be_checked()
                expect(page.locator('#approveButton')).to_be_disabled()
                page.reload()
                expect(page.locator('#reviewQueue')).to_contain_text('pending → ready → applied')
                expect(page.locator('#factsConfirmed')).not_to_be_checked()
                page.screenshot(path=str(screenshots / "desktop-review.png"), full_page=True)
                page.locator("#reviewedCheckbox").check()
                page.locator("#approveButton").click()
                expect(page.locator("#downloadButton")).to_be_enabled()
                with page.expect_download() as download_info:
                    page.locator("#downloadButton").click()
                downloaded = download_info.value
                assert "X-Unsent: 1" in Path(downloaded.path()).read_text()
                expect(page.locator("#metricExports")).to_have_text("1")
                body = page.locator('#editorForm [name="body"]')
                body.fill(body.input_value() + "\n\nFixture review edit.")
                expect(page.locator("#downloadButton")).to_be_disabled()
                page.locator("#saveDraftButton").click()
                expect(page.locator("#approveButton")).to_be_disabled()
                expect(page.locator("#reviewedCheckbox")).not_to_be_checked()
                page.locator("#rejectButton").click()
                expect(page.locator("#editorPane .status-badge")).to_have_text("Rejected")
                page.get_by_role("button", name="Contact library", exact=True).click()
                page.locator("[data-suppress]").click()
                page.locator("#suppressForm").get_by_role("button", name="Suppress contact", exact=True).click()
                expect(page.locator("#suppressionTotal")).to_have_text("1")
                page.get_by_role("button", name="Draft studio", exact=False).first.click()
                expect(page.locator("#editorPane .status-badge")).to_have_text("Suppressed")
                expect(page.locator("#approveButton")).to_be_disabled()
                expect(page.locator('#editorForm [name="body"]')).to_be_disabled()
                page.get_by_role("button", name="Contact library", exact=True).click()
                page.get_by_role("button", name="Add contact", exact=True).click()
                form = page.locator("#contactForm")
                form.locator('[name="company"]').fill('Fixture <img src=x onerror="alert(1)">')
                form.locator('[name="email"]').fill("welcomes-career-enquiries@gmail.com")
                form.locator('[name="source_url"]').fill("https://fixture.example/team/invitation")
                form.locator('[name="attestation"]').check()
                form.get_by_role("button", name="Save contact", exact=True).click()
                expect(page.locator("#contactError")).to_contain_text("explicit career-enquiry permission")
                form.locator('[name="address_type"]').select_option("consented_personal")
                expect(page.locator("#personalEvidence")).to_be_visible()
                form.locator('[name="consent_note"]').fill("Explicit invitation for career enquiries at this personal address")
                form.locator('[name="permission_url"]').fill("https://fixture.example/team/career-invitation")
                form.get_by_role("button", name="Save contact", exact=True).click()
                expect(page.locator("#contactDialog")).not_to_be_visible()
                expect(page.locator("#metricContacts")).to_have_text("2")
                assert page.locator(".contact-grid img").count() == 0
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.screenshot(path=str(screenshots / "mobile-contacts.png"), full_page=True)
                page.get_by_role("button", name="Consent & protection", exact=True).click()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.screenshot(path=str(screenshots / "mobile-protection.png"), full_page=True)
                page.get_by_role("button", name="Draft studio", exact=False).first.click()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.screenshot(path=str(screenshots / "mobile-studio.png"), full_page=True)
                page.set_viewport_size({"width": 1680, "height": 1100})
                assert page.locator(".draft-desk").evaluate("element => getComputedStyle(element).gridTemplateColumns").startswith("340px")
                assert not errors, errors
                assert not external_requests, external_requests
                context.close()
                browser.close()
            print("PASS: isolated desktop/mobile UI, local refinement/review/apply/restart, non-importing source references, contact provenance and personal consent, edit/approve/reject, .eml download, suppression, XSS escaping; no external requests or JavaScript errors.")
            print(f"Screenshots: {screenshots}")
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            listener.close()


if __name__ == "__main__":
    main()
