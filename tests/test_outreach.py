import copy
import json
import os
import stat
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.outreach import create_outreach_router
from cold_mailer.server import create_app
from engine.outreach import OutreachError, OutreachStore, email_address, factual_template, public_url


PROFILE = {
    "personal": {"full_name": "Candidate Fixture", "email": "candidate@gmail.com", "phone": "PRIVATE PHONE"},
    "education": {"degree": "Bachelor of Technology", "field_of_study": "Electronics and Communication Engineering", "graduation_year": 2025},
    "career_details": {"current_notice_period_days": 0, "target_roles": ["Generative AI Engineer"]},
    "skills_and_experience": {"full_time_months": 6, "total_years_experience": 0.5,
                              "internship_months_minimum": 6, "skills": ["Python", "RAG", "FastAPI"]},
}
CONTACT = {"email": "careers@fixture.example", "company": "Fixture AI", "source_type": "published",
           "source_url": "https://fixture.example/careers", "address_type": "corporate_recruiting"}


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "private/outreach.db"
        self.store = OutreachStore(self.path)
        self.contact = self.store.create_contact(**CONTACT)

    def make_draft(self, **kwargs):
        return self.store.create_draft(self.contact["id"], "GenAI Engineer", PROFILE, **kwargs)

    def assert_error(self, code, function, *args, **kwargs):
        with self.assertRaises(OutreachError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_real_experience_is_separate_and_no_unknown_claims(self):
        draft = self.make_draft(role_url="https://fixture.example/jobs/genai")
        self.assertEqual(draft["status"], "draft")
        for fact in ("6 months of full-time", "Separately, I have at least 6 months of internship",
                     "Electronics and Communication Engineering", "2025", "Python, RAG, FastAPI", "join immediately", "generative AI"):
            self.assertIn(fact, draft["body"])
        for unknown in ("PRIVATE PHONE", "12 months", "1 year", "expert", "salary", "JNTU", "Flutter", "your mission"):
            self.assertNotIn(unknown, draft["body"])
        self.assertIn("Fixture AI", draft["body"])
        self.assertEqual(draft["sender_email"], "candidate@gmail.com")

    def test_unknown_profile_omits_claims_and_requires_sender_before_approval(self):
        draft = self.store.create_draft(self.contact["id"], "Graduate Engineer", {})
        for unknown in ("months", "2025", "Python", "immediately", "Bachelor"):
            self.assertNotIn(unknown, draft["body"])
        self.assert_error("sender_required", self.store.approve_draft, draft["id"], 1)
        self.assertEqual(self.store.stats()["provider"], "unconfigured")

    def test_fractional_experience_is_not_rounded_down_or_combined(self):
        profile = copy.deepcopy(PROFILE)
        del profile["skills_and_experience"]["full_time_months"]
        draft = factual_template(profile, "Fixture", "AI Engineer")
        self.assertIn("6 months of full-time", draft["body"])
        self.assertNotIn("12 months", draft["body"])

    def test_profile_sections_and_sender_names_are_validated(self):
        self.assert_error("invalid_profile", factual_template, {"personal": "invalid"}, "Fixture", "AI Engineer")
        self.assert_error("invalid_header", factual_template, {"personal": {"first_name": 5}}, "Fixture", "AI Engineer")

    def test_addresses_reject_injection_lists_display_names_and_bad_domains(self):
        for address in ("careers@fixture.example\r\nBcc: other@fixture.example", "Recruiter <careers@fixture.example>",
                        "first@fixture.example,second@fixture.example", "a..b@fixture.example", ".a@fixture.example",
                        "a.@fixture.example", "a@-fixture.example", "a@fixture", "a@fixture.123", "a@fixture..example", "a b@fixture.example"):
            with self.subTest(address=address):
                with self.assertRaises(OutreachError):
                    email_address(address)
        self.assertEqual(email_address(" Careers+Ai@Fixture.Example "), "careers+ai@fixture.example")

    def test_url_requires_public_http_source_and_rejects_credentials(self):
        for url in ("", "javascript:alert(1)", "file:///tmp/contacts", "https://localhost/careers", "http://127.0.0.1/jobs",
                    "http://127.1/jobs", "http://192.168.1.1/contacts", "http://[::1]/contacts", "https://foo.local/path",
                    "https://user:password@fixture.example/careers", "https://bad!.example/path", "https://fixture.example/\nBcc"):
            with self.subTest(url=url):
                with self.assertRaises(OutreachError):
                    public_url(url)

    def test_provenance_required_no_guessed_or_personal_harvesting_types(self):
        for changes in ({"source_url": ""}, {"source_type": "guessed"}, {"contact_kind": "private"}, {"address_type": "scraped"}):
            with self.subTest(changes=changes):
                with self.assertRaises(OutreachError):
                    self.store.create_contact(**{**CONTACT, "email": "another@fixture.example", **changes})

    def test_personal_address_requires_explicit_permission_note_and_url(self):
        values = {**CONTACT, "email": "permitted.person@gmail.com", "address_type": "consented_personal"}
        for changes in ({}, {"consent_note": "Explicitly welcomes career enquiries"}, {"permission_url": "https://fixture.example/team/invitation"}):
            with self.subTest(changes=changes):
                with self.assertRaises(OutreachError):
                    self.store.create_contact(**{**values, **changes})
        contact = self.store.create_contact(**values, consent_note="Owner explicitly welcomes career enquiries at this address",
                                            permission_url="https://fixture.example/team/career-invitation")
        self.assertEqual(contact["address_type"], "consented_personal")
        draft = self.store.create_draft(contact["id"], "AI Engineer", PROFILE)
        self.assertIn("career enquiries", draft["consent_note"])

    def test_free_email_cannot_be_mislabelled_corporate(self):
        self.assert_error("personal_permission_required", self.store.create_contact,
                          **{**CONTACT, "email": "person@gmail.com"})

    def test_contact_and_role_dedupe_normalize_case_and_whitespace(self):
        self.assert_error("duplicate_contact", self.store.create_contact, **{**CONTACT, "email": " CAREERS@FIXTURE.EXAMPLE "})
        self.make_draft()
        self.assert_error("duplicate_draft", self.store.create_draft, self.contact["id"], "  GENAI   engineer  ", PROFILE)
        self.assertEqual(len(self.store.list_drafts()), 1)

    def test_company_must_match_contact_and_missing_contact_fails(self):
        self.assert_error("company_mismatch", self.make_draft, company="Different company")
        self.assert_error("contact_not_found", self.store.create_draft, "missing", "AI Engineer", PROFILE)

    def test_header_edits_and_creation_reject_injection(self):
        draft = self.make_draft()
        for changes in ({"subject": "Hello\r\nBcc: attacker@fixture.example"}, {"sender_name": "Name\nCc: attacker"},
                        {"sender_email": "me@fixture.example\r\nBcc: attacker@fixture.example"}):
            with self.subTest(changes=changes):
                with self.assertRaises(OutreachError):
                    self.store.update_draft(draft["id"], 1, **changes)
        self.assert_error("invalid_header", self.store.create_draft, self.contact["id"], "AI\nBcc: attacker", PROFILE)

    def test_preview_and_approval_only_export_no_network(self):
        draft = self.make_draft()
        self.assert_error("approval_required", self.store.export_eml, draft["id"])
        with patch("socket.create_connection", side_effect=AssertionError("Network forbidden")), patch("smtplib.SMTP", side_effect=AssertionError("SMTP forbidden")):
            self.store.approve_draft(draft["id"], 1)
            content = self.store.export_eml(draft["id"])
        message = BytesParser(policy=policy.default).parsebytes(content)
        self.assertEqual(message["To"], CONTACT["email"])
        self.assertIn("candidate@gmail.com", message["From"])
        self.assertEqual(message["X-Unsent"], "1")
        self.assertEqual(message["X-Outreach-Status"], "approved-draft-not-sent")
        self.assertIsNone(message["Bcc"])
        self.assertEqual(self.store.get_draft(draft["id"])["status"], "approved")
        self.assertEqual(self.store.stats()["eml_exports"], 1)
        self.assertFalse(self.store.stats()["sending_enabled"])
        self.assertNotIn("sent", self.store.stats()["statuses"])

    def test_unicode_subject_and_body_are_valid_mime_not_extra_headers(self):
        draft = self.make_draft()
        updated = self.store.update_draft(draft["id"], 1, subject="Career enquiry — AI", sender_name="Candidaté",
                                          body="Hello,\r\n\r\nBcc: text in the message only\r\nThank you ✓")
        self.store.approve_draft(draft["id"], updated["revision"])
        message = BytesParser(policy=policy.default).parsebytes(self.store.export_eml(draft["id"]))
        self.assertEqual(message["Subject"], "Career enquiry — AI")
        self.assertIn("✓", message.get_content())
        self.assertIsNone(message["Bcc"])

    def test_content_or_sender_changes_invalidate_approval(self):
        draft = self.make_draft()
        for changes in ({"body": "Updated factual introduction"}, {"subject": "Updated subject"},
                        {"sender_email": "different@fixture.example"}, {"sender_name": "Updated name"}):
            current = self.store.get_draft(draft["id"])
            self.store.approve_draft(draft["id"], current["revision"])
            updated = self.store.update_draft(draft["id"], current["revision"], **changes)
            self.assertEqual(updated["status"], "draft")
            self.assertIsNone(updated["approved_at"])
            self.assertEqual(updated["revision"], current["revision"] + 1)
            self.assert_error("approval_required", self.store.export_eml, draft["id"])

    def test_noop_update_keeps_exact_revision_approval(self):
        draft = self.make_draft()
        self.store.approve_draft(draft["id"], 1)
        result = self.store.update_draft(draft["id"], 1, subject=draft["subject"])
        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["revision"], 1)

    def test_stale_revision_cannot_approve_overwrite_or_reject(self):
        draft = self.make_draft()
        self.store.update_draft(draft["id"], 1, body="New body")
        for function in (self.store.approve_draft, self.store.reject_draft):
            self.assert_error("revision_conflict", function, draft["id"], 1)
        self.assert_error("revision_conflict", self.store.update_draft, draft["id"], 1, body="Stale body")
        self.assert_error("revision_conflict", self.store.approve_draft, draft["id"], True)

    def test_rejection_blocks_export_and_requires_edit_before_approval(self):
        draft = self.make_draft()
        self.store.approve_draft(draft["id"], 1)
        rejected = self.store.reject_draft(draft["id"], 1)
        self.assertIsNone(rejected["approved_at"])
        self.assert_error("approval_required", self.store.export_eml, draft["id"])
        self.assert_error("draft_rejected", self.store.approve_draft, draft["id"], rejected["revision"])
        edited = self.store.update_draft(draft["id"], rejected["revision"], subject="Revised enquiry")
        self.assertEqual(self.store.approve_draft(draft["id"], edited["revision"])["status"], "approved")

    def test_suppression_blocks_existing_approved_and_future_drafts(self):
        draft = self.make_draft()
        self.store.approve_draft(draft["id"], 1)
        second = self.store.create_draft(self.contact["id"], "Python Engineer", PROFILE)
        self.store.suppress("CAREERS@FIXTURE.EXAMPLE", "Recipient requested no contact")
        self.assertTrue(all(item["status"] == "suppressed" for item in self.store.list_drafts()))
        self.assertEqual(self.store.list_contacts()[0]["suppressed"], 1)
        self.assertEqual(self.store.stats()["statuses"]["suppressed"], 2)
        for function, args in ((self.store.export_eml, (draft["id"],)),
                               (self.store.approve_draft, (draft["id"], 2)),
                               (self.store.create_draft, (self.contact["id"], "Another role", PROFILE)),
                               (self.store.reject_draft, (second["id"], 2))):
            self.assert_error("contact_suppressed", function, *args)
        self.assert_error("contact_suppressed", self.store.update_draft, draft["id"], 2, subject="Not allowed")

    def test_unsubscribe_without_contact_blocks_later_contact_creation(self):
        self.store.suppress("future@fixture.example")
        self.assert_error("contact_suppressed", self.store.create_contact, **{**CONTACT, "email": "future@fixture.example"})
        self.store.suppress("future@fixture.example", "Still suppressed")
        self.assertEqual(len(self.store.list_suppressions()), 1)

    def test_persistence_and_private_database_permissions(self):
        draft = self.make_draft()
        reopened = OutreachStore(self.path)
        self.assertEqual(reopened.get_draft(draft["id"])["body"], draft["body"])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_parallel_duplicates_are_atomic(self):
        def attempt():
            try:
                self.make_draft()
                return "created"
            except OutreachError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=5) as executor:
            results = list(executor.map(lambda _: attempt(), range(5)))
        self.assertEqual(results.count("created"), 1)
        self.assertEqual(results.count("duplicate_draft"), 4)

    def test_unknown_edit_fields_empty_body_and_bad_status_fail(self):
        draft = self.make_draft()
        self.assert_error("invalid_edit", self.store.update_draft, draft["id"], 1, recipient_email="attacker@fixture.example")
        self.assert_error("invalid_edit", self.store.update_draft, draft["id"], 1)
        for body in ("", "a" * 20001, "Hello\x00", "Hello\rWorld"):
            self.assert_error("invalid_body", self.store.update_draft, draft["id"], 1, body=body)
        self.assert_error("invalid_status", self.store.list_drafts, "sent")
        self.assert_error("draft_not_found", self.store.get_draft, "missing")


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.client = TestClient(create_app(base_dir=self.base, profile_loader=lambda: copy.deepcopy(PROFILE)))
        self.addCleanup(self.client.close)

    def create_draft(self):
        contact = self.client.post("/api/outreach/contacts", json=CONTACT)
        self.assertEqual(contact.status_code, 201, contact.text)
        draft = self.client.post("/api/outreach/drafts", json={"contact_id": contact.json()["id"], "role": "AI Engineer"})
        self.assertEqual(draft.status_code, 201, draft.text)
        return contact.json(), draft.json()

    def test_complete_api_workflow_and_download_contract(self):
        contact, draft = self.create_draft()
        root = "/api/outreach/drafts/" + draft["id"]
        self.assertEqual(self.client.get(root).json()["status"], "draft")
        self.assertEqual(self.client.get(root + "/eml").json()["detail"]["code"], "approval_required")
        updated = self.client.post(root + "/update", json={"revision": 1, "subject": "Reviewed enquiry"})
        self.assertEqual(updated.json()["revision"], 2)
        approved = self.client.post(root + "/approve", json={"revision": 2})
        self.assertEqual(approved.json()["status"], "approved")
        download = self.client.get(root + "/eml")
        self.assertEqual(download.status_code, 200)
        self.assertIn("message/rfc822", download.headers["content-type"])
        self.assertIn("attachment; filename=", download.headers["content-disposition"])
        self.assertEqual(download.headers["cache-control"], "no-store")
        self.assertEqual(len(self.client.get("/api/outreach/drafts?status=approved").json()["drafts"]), 1)
        self.assertEqual(self.client.get("/api/outreach/contacts").json()["contacts"][0]["email"], CONTACT["email"])
        self.client.post("/api/outreach/suppress", json={"email": contact["email"]})
        self.assertEqual(self.client.get(root + "/eml").status_code, 409)
        self.assertEqual(len(self.client.get("/api/outreach/suppressions").json()["suppressions"]), 1)

    def test_gmail_is_not_connected_and_has_no_send_or_bulk_routes(self):
        stats = self.client.get("/api/outreach/stats").json()
        self.assertEqual(stats["provider"], "gmail")
        self.assertEqual(stats["provider_status"], "not_connected")
        self.assertFalse(stats["sending_enabled"])
        self.assertEqual(stats["sender_email"], "candidate@gmail.com")
        for path in ("/api/outreach/send", "/api/outreach/bulk", "/api/outreach/connect", "/api/run/search"):
            self.assertIn(self.client.post(path, json={}).status_code, (404, 405))

    def test_invalid_json_unknown_fields_and_bad_types_have_friendly_errors(self):
        cases = [("/contacts", {**CONTACT, "smtp_password": "must not be accepted"}),
                 ("/drafts", {"contact_id": 3, "role": "AI"}),
                 ("/contacts", {**CONTACT, "address_type": "guessed"}),
                 ("/drafts/missing/approve", {"revision": True}),
                 ("/drafts/missing/approve", {})]
        for path, data in cases:
            with self.subTest(path=path, data=data):
                response = self.client.post("/api/outreach" + path, json=data)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"]["code"], "invalid_request")
                self.assertIn("message", response.json()["detail"])
        malformed = self.client.post("/api/outreach/contacts", content="{bad")
        self.assertEqual(malformed.json()["detail"]["code"], "invalid_json")
        huge = self.client.post("/api/outreach/contacts", content="x" * 100001)
        self.assertEqual(huge.status_code, 413)

    def test_api_stale_approval_and_recipient_mutation_are_rejected(self):
        _, draft = self.create_draft()
        root = "/api/outreach/drafts/" + draft["id"]
        self.client.patch(root, json={"revision": 1, "body": "Changed body"})
        stale = self.client.post(root + "/approve", json={"revision": 1})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["detail"]["code"], "revision_conflict")
        self.assertEqual(self.client.patch(root, json={"revision": 2, "recipient_email": "attacker@fixture.example"}).status_code, 422)

    def test_server_is_standalone_private_and_static_assets_are_local(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Correspond", page.text)
        self.assertIn('src="/app.js"', page.text)
        self.assertNotIn("cdn.", page.text)
        self.assertIn("frame-ancestors 'none'", page.headers["content-security-policy"])
        for asset in ("/app.js", "/styles.css", "/mark.svg"):
            self.assertEqual(self.client.get(asset).status_code, 200)
        self.assertEqual(self.client.get("/api/health").json()["product"], "Correspond")
        self.assertEqual(self.client.get("/config/profile.yaml").status_code, 404)
        self.assertEqual(self.client.get("/data/outreach.db").status_code, 404)
        self.assertEqual(self.client.get("/", headers={"Host": "attacker.example"}).status_code, 400)

    def test_cross_origin_mutations_blocked_but_same_origin_works(self):
        for headers in ({"Origin": "https://attacker.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "null"}):
            response = self.client.post("/api/outreach/contacts", json=CONTACT, headers=headers)
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post("/api/outreach/contacts", json=CONTACT, headers={"Origin": "http://testserver"}).status_code, 201)

    def test_profile_endpoint_omits_private_fields(self):
        result = self.client.get("/api/profile")
        self.assertNotIn("PRIVATE PHONE", result.text)
        self.assertEqual(result.json()["skills_and_experience"]["full_time_months"], 6)

    def test_public_sources_are_references_only_and_have_explicit_career_provenance(self):
        result = self.client.get("/api/recruiting-sources")
        self.assertEqual(result.status_code, 200)
        sources = result.json()["sources"]
        self.assertEqual(len(sources), 3)
        for source in sources:
            self.assertEqual(source["address_type"], "corporate_recruiting")
            self.assertEqual(source["source_type"], "published")
            self.assertTrue(source["source_url"].startswith("https://"))
            self.assertTrue(source["invitation_summary"])
            self.assertTrue(source["fit_warnings"])
            self.assertNotIn(source["email"].split("@")[0], ("support", "info", "sales"))
        self.assertEqual(self.client.get("/api/outreach/contacts").json()["contacts"], [])
        self.assertEqual(self.client.get("/api/outreach/drafts").json()["drafts"], [])

    def test_invalid_profile_configuration_returns_friendly_error(self):
        with TestClient(create_app(base_dir=self.base / "bad", profile_loader=lambda: "invalid")) as client:
            self.assertEqual(client.get("/api/outreach/stats").status_code, 503)
            self.assertEqual(client.get("/api/profile").json()["detail"]["code"], "profile_unavailable")

    def test_default_profile_is_generic_and_private_override_preserves_identity_and_facts(self):
        with TestClient(create_app(base_dir=self.base / "default")) as client:
            profile = client.get("/api/profile").json()
            self.assertEqual(profile["personal"]["email"], "candidate@example.com")
            self.assertEqual(profile["personal"]["full_name"], "Candidate Name")
            self.assertEqual(profile["education"]["graduation_year"], 2025)
            self.assertEqual(profile["skills_and_experience"]["full_time_months"], 6)
            self.assertNotIn("Flutter", str(profile))
        base = self.base / "private"
        (base / "config").mkdir(parents=True)
        (base / "config/profile.yaml").write_text(json.dumps(PROFILE))
        with TestClient(create_app(base_dir=base)) as client:
            profile = client.get("/api/profile").json()
            self.assertEqual(profile["personal"]["email"], PROFILE["personal"]["email"])
            self.assertEqual(profile["skills_and_experience"]["full_time_months"], 6)
            self.assertEqual(profile["skills_and_experience"]["internship_months_minimum"], 6)
            self.assertEqual(client.get("/api/outreach/stats").json()["provider_status"], "not_connected")
        workflow = (Path(__file__).resolve().parent.parent / ".github/workflows/deploy-pages.yml").read_text()
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn("github.ref == 'refs/heads/master'", workflow)

    def test_router_environment_configuration_supports_temp_storage(self):
        from fastapi import FastAPI
        database = self.base / "env/isolated.db"
        with patch.dict(os.environ, {"OUTREACH_BASE_DIR": str(self.base), "OUTREACH_DB_PATH": str(database)}):
            app = FastAPI()
            app.include_router(create_outreach_router(profile_loader=lambda: {}, default_sender_email=""))
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/outreach/stats").json()["provider"], "unconfigured")
        self.assertTrue(database.exists())


if __name__ == "__main__":
    unittest.main()
