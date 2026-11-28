"""Local recruitment drafts. This module never sends mail or fetches contacts."""

import ipaddress
import math
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime, formataddr, make_msgid
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4


class OutreachError(ValueError):
    def __init__(self, code, message, status_code=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def header_text(value, field, maximum=200, required=True):
    if not isinstance(value, str) or any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise OutreachError("invalid_header", f"{field} must be plain text without line breaks or control characters.")
    value = value.strip()
    if (required and not value) or len(value) > maximum:
        raise OutreachError("invalid_field", f"{field} must contain {'1' if required else '0'}–{maximum} characters.")
    return value


def email_address(value):
    value = header_text(value, "Email address", 254).lower()
    if not value.isascii() or value.count("@") != 1:
        raise OutreachError("invalid_email", "Enter one plain ASCII email address, not a display name or recipient list.")
    local, domain = value.split("@")
    valid_local = re.fullmatch(r"[a-z0-9!#$%&'*+/=?^_`{|}~.-]+", local)
    valid_domain = re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+", domain)
    if not valid_local or len(local) > 64 or local.startswith(".") or local.endswith(".") or ".." in local or not valid_domain or domain.rsplit(".", 1)[-1].isdigit():
        raise OutreachError("invalid_email", "Enter a valid plain email address such as careers@company.example.")
    return value


def public_url(value, field="Source URL", required=True):
    value = header_text(value, field, 2000, required)
    if not value and not required:
        return ""
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        raise OutreachError("invalid_url", f"{field} must be a public http(s) URL.") from None
    if parsed.scheme not in ("http", "https") or not hostname or parsed.username or parsed.password or any(character.isspace() for character in value) or "\\" in value or "%" in hostname:
        raise OutreachError("invalid_url", f"{field} must be a public http(s) URL without credentials.")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if (address is not None and not address.is_global) or "." not in hostname or hostname.lower().endswith((".localhost", ".local", ".internal")) or port == 0:
        raise OutreachError("invalid_url", f"{field} must point to a public recruiting or team source, not a local address.")
    if address is None:
        try:
            encoded_host = hostname.encode("idna").decode("ascii")
        except UnicodeError:
            raise OutreachError("invalid_url", f"{field} contains an invalid host name.") from None
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+", encoded_host) or encoded_host.rsplit(".", 1)[-1].isdigit():
            raise OutreachError("invalid_url", f"{field} contains an invalid public host name.")
    return value


def body_text(value):
    if not isinstance(value, str):
        raise OutreachError("invalid_body", "Draft body must be plain text.")
    value = value.replace("\r\n", "\n")
    if any((ord(character) < 32 and character not in "\n\t") or ord(character) == 127 for character in value):
        raise OutreachError("invalid_body", "Draft body contains unsupported control characters.")
    value = value.strip()
    if not value or len(value) > 20000:
        raise OutreachError("invalid_body", "Draft body must contain 1–20000 characters.")
    return value


def positive_number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def factual_template(profile, company, role, role_url=""):
    if any(profile.get(section) is not None and not isinstance(profile[section], dict)
           for section in ("personal", "career_details", "skills_and_experience", "education")):
        raise OutreachError("invalid_profile", "Profile sections must be objects; check the local profile configuration.")
    personal = profile.get("personal") or {}
    career = profile.get("career_details") or {}
    experience = profile.get("skills_and_experience") or {}
    education = profile.get("education") or {}
    name = personal.get("full_name") or " ".join(header_text(value, "Sender name") for value in
                                                 (personal.get("first_name"), personal.get("last_name")) if value)
    name = header_text(name, "Sender name", required=False)
    sender = personal.get("email") or ""
    if sender:
        sender = email_address(sender)
    paragraphs = ["Hello recruiting team,", f"I am interested in the {role} role at {company}."]
    facts = []
    degree = education.get("degree")
    field = education.get("field_of_study")
    year = education.get("graduation_year")
    if degree and field:
        qualification = f"I hold a {header_text(degree, 'Degree')} in {header_text(field, 'Field of study')}"
        if isinstance(year, int) and not isinstance(year, bool) and 1900 <= year <= datetime.now(timezone.utc).year:
            qualification += f", graduating in {year}"
        facts.append(qualification + ".")
    months = positive_number(experience.get("full_time_months"))
    if months is None:
        years = positive_number(experience.get("total_years_experience"))
        months = years * 12 if years is not None and math.isfinite(years * 12) else None
    if months is not None:
        facts.append(f"I have {months:g} months of full-time experience.")
    internship = positive_number(experience.get("internship_months_minimum"))
    if internship is not None:
        facts.append(f"Separately, I have at least {internship:g} months of internship experience.")
    supplied_skills = experience.get("skills") or []
    if not isinstance(supplied_skills, list):
        supplied_skills = []
    known_skills = {str(skill).casefold() for skill in supplied_skills}
    skills = [skill for skill in ("Python", "RAG", "FastAPI", "PyTorch", "LangChain", "Docker") if skill.casefold() in known_skills]
    roles = career.get("target_roles") or []
    if isinstance(roles, list) and any("generative ai" in str(target).casefold() or "genai" in str(target).casefold() for target in roles):
        facts.append("My focus is generative AI.")
    if skills:
        facts.append("My skills include " + ", ".join(skills) + ".")
    notice = career.get("current_notice_period_days")
    if isinstance(notice, (int, float)) and not isinstance(notice, bool) and notice == 0:
        facts.append("I am available to join immediately.")
    if facts:
        paragraphs.append(" ".join(facts))
    if role_url:
        paragraphs.append("Role listing: " + role_url)
    paragraphs.extend([
        "If this opening is relevant to your team, I would appreciate guidance on the application process.",
        "Thank you" + (",\n" + name if name else "."),
        "If you are not the appropriate recruiting/team contact or prefer no further outreach, please let me know.",
    ])
    return dict(subject=header_text(f"Application enquiry: {role} at {company}", "Subject"),
                body=body_text("\n\n".join(paragraphs)), sender_email=sender, sender_name=name)


class OutreachStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS outreach_contacts (
                    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    company TEXT NOT NULL, contact_kind TEXT NOT NULL,
                    source_type TEXT NOT NULL, source_url TEXT NOT NULL,
                    source_note TEXT NOT NULL DEFAULT '', address_type TEXT NOT NULL,
                    consent_note TEXT NOT NULL DEFAULT '', permission_url TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS outreach_suppressions (
                    email TEXT PRIMARY KEY COLLATE NOCASE, reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS outreach_drafts (
                    id TEXT PRIMARY KEY, contact_id TEXT NOT NULL REFERENCES outreach_contacts(id),
                    company TEXT NOT NULL, role TEXT NOT NULL, role_url TEXT NOT NULL,
                    dedupe_key TEXT NOT NULL UNIQUE,
                    subject TEXT NOT NULL, body TEXT NOT NULL,
                    sender_email TEXT NOT NULL, sender_name TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('draft', 'approved', 'rejected', 'suppressed')),
                    revision INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    approved_at TEXT, exported_at TEXT, export_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS outreach_reviews (
                    id TEXT PRIMARY KEY, draft_id TEXT NOT NULL REFERENCES outreach_drafts(id),
                    revision INTEGER NOT NULL, mode TEXT NOT NULL,
                    status TEXT NOT NULL, body TEXT, error_code TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS outreach_review_events (
                    id INTEGER PRIMARY KEY, review_id TEXT NOT NULL REFERENCES outreach_reviews(id),
                    status TEXT NOT NULL, created_at TEXT NOT NULL
                );
            """)
        self.db_path.chmod(0o600)

    @contextmanager
    def _connection(self, write=False):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _allowed(self, connection, address):
        if connection.execute("SELECT 1 FROM outreach_suppressions WHERE email = ?", (address,)).fetchone():
            raise OutreachError("contact_suppressed", "This address is suppressed. No draft or export is permitted.", 409)

    def _contact(self, connection, contact_id):
        contact = connection.execute("SELECT * FROM outreach_contacts WHERE id = ?", (contact_id,)).fetchone()
        if contact is None:
            raise OutreachError("contact_not_found", "Contact not found.", 404)
        return dict(contact)

    def _draft(self, connection, draft_id):
        draft = connection.execute("""SELECT draft.*, contact.email AS recipient_email,
                contact.source_url, contact.source_type, contact.contact_kind,
                contact.address_type, contact.consent_note, contact.permission_url
                FROM outreach_drafts AS draft JOIN outreach_contacts AS contact
                ON draft.contact_id = contact.id WHERE draft.id = ?""", (draft_id,)).fetchone()
        if draft is None:
            raise OutreachError("draft_not_found", "Draft not found.", 404)
        return dict(draft)

    def _revision(self, draft, revision):
        if isinstance(revision, bool) or not isinstance(revision, int) or revision != draft["revision"]:
            raise OutreachError("revision_conflict", "This draft has changed. Reload and review its current revision.", 409)

    def create_contact(self, email, company, source_type, source_url, address_type="corporate_recruiting",
                       contact_kind="recruiting", source_note="", consent_note="", permission_url=""):
        address = email_address(email)
        company = header_text(company, "Company")
        if contact_kind not in ("recruiting", "team"):
            raise OutreachError("invalid_contact_kind", "Only explicitly supplied recruiting or team contact addresses are allowed.")
        if source_type not in ("published", "supplied"):
            raise OutreachError("invalid_source_type", "Choose published or supplied; guessed or harvested addresses are not allowed.")
        if address_type not in ("corporate_recruiting", "consented_personal"):
            raise OutreachError("invalid_address_type", "Choose corporate_recruiting or consented_personal. Private or guessed addresses are not allowed.")
        if address_type == "corporate_recruiting" and address.rsplit("@", 1)[-1] in {
            "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "yahoo.co.in",
            "icloud.com", "proton.me", "protonmail.com", "rediffmail.com", "aol.com", "mail.com",
        }:
            raise OutreachError("personal_permission_required", "Personal-provider addresses require consented_personal and explicit career-enquiry permission evidence.")
        source_url = public_url(source_url)
        source_note = header_text(source_note, "Source note", 1000, False)
        consent_note = header_text(consent_note, "Career-enquiry permission note", 1000, address_type == "consented_personal")
        permission_url = public_url(permission_url, "Career-enquiry permission evidence URL", address_type == "consented_personal")
        with self._connection(write=True) as connection:
            self._allowed(connection, address)
            if connection.execute("SELECT 1 FROM outreach_contacts WHERE email = ?", (address,)).fetchone():
                raise OutreachError("duplicate_contact", "This address is already stored. Use the existing contact.", 409)
            contact_id = uuid4().hex
            connection.execute("""INSERT INTO outreach_contacts
                (id, email, company, contact_kind, source_type, source_url, source_note,
                 address_type, consent_note, permission_url, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                               (contact_id, address, company, contact_kind, source_type, source_url, source_note,
                                address_type, consent_note, permission_url, timestamp()))
            return self._contact(connection, contact_id)

    def list_contacts(self):
        with self._connection() as connection:
            return [dict(row) for row in connection.execute("""SELECT contact.*,
                EXISTS(SELECT 1 FROM outreach_suppressions WHERE email = contact.email) AS suppressed
                FROM outreach_contacts AS contact ORDER BY created_at DESC, id""")]

    def create_draft(self, contact_id, role, profile, role_url="", company=None):
        role = header_text(role, "Role")
        role_url = public_url(role_url, "Role URL", False)
        with self._connection(write=True) as connection:
            contact = self._contact(connection, contact_id)
            self._allowed(connection, contact["email"])
            if company is not None and header_text(company, "Company").casefold() != contact["company"].casefold():
                raise OutreachError("company_mismatch", "The role company must match the contact company.")
            company = contact["company"]
            dedupe_key = contact_id + ":" + " ".join(role.casefold().split())
            if connection.execute("SELECT 1 FROM outreach_drafts WHERE dedupe_key = ?", (dedupe_key,)).fetchone():
                raise OutreachError("duplicate_draft", "A draft already exists for this contact and role. Edit that draft instead.", 409)
            if not isinstance(profile, dict):
                raise OutreachError("invalid_profile", "A profile object is required to prepare a factual draft.")
            template = factual_template(profile, company, role, role_url)
            draft_id = uuid4().hex
            created = timestamp()
            connection.execute("""INSERT INTO outreach_drafts
                (id, contact_id, company, role, role_url, dedupe_key, subject, body,
                 sender_email, sender_name, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?)""",
                (draft_id, contact_id, company, role, role_url, dedupe_key, template["subject"],
                 template["body"], template["sender_email"], template["sender_name"], created, created))
            return self._draft(connection, draft_id)

    def list_drafts(self, status=None):
        if status is not None and status not in ("draft", "approved", "rejected", "suppressed"):
            raise OutreachError("invalid_status", "Choose draft, approved, rejected or suppressed.")
        with self._connection() as connection:
            query = "SELECT id FROM outreach_drafts" + (" WHERE status = ?" if status else "") + " ORDER BY created_at DESC, id"
            rows = connection.execute(query, (status,) if status else ()).fetchall()
            return [self._draft(connection, row["id"]) for row in rows]

    def get_draft(self, draft_id):
        with self._connection() as connection:
            return self._draft(connection, draft_id)

    def update_draft(self, draft_id, revision, **changes):
        allowed = {"subject", "body", "sender_email", "sender_name"}
        if not changes or set(changes) - allowed:
            raise OutreachError("invalid_edit", "Edit subject, body, sender_email or sender_name; recipient and provenance are fixed.")
        normalized = {}
        for field, value in changes.items():
            if field == "body":
                normalized[field] = body_text(value)
            elif field == "sender_email":
                normalized[field] = email_address(value) if value else ""
            else:
                normalized[field] = header_text(value, field, required=field != "sender_name")
        with self._connection(write=True) as connection:
            draft = self._draft(connection, draft_id)
            self._revision(draft, revision)
            self._allowed(connection, draft["recipient_email"])
            if any(value != draft[field] for field, value in normalized.items()):
                setters = ", ".join(f"{field} = ?" for field in normalized)
                connection.execute(f"""UPDATE outreach_drafts SET {setters}, status = 'draft',
                    revision = revision + 1, approved_at = NULL, updated_at = ? WHERE id = ?""",
                    (*normalized.values(), timestamp(), draft_id))
            return self._draft(connection, draft_id)

    def approve_draft(self, draft_id, revision):
        with self._connection(write=True) as connection:
            draft = self._draft(connection, draft_id)
            self._revision(draft, revision)
            self._allowed(connection, draft["recipient_email"])
            if draft["status"] == "rejected":
                raise OutreachError("draft_rejected", "Edit and review this rejected draft before approving it.", 409)
            if not draft["sender_email"]:
                raise OutreachError("sender_required", "Add your sender email address before approval.")
            email_address(draft["sender_email"])
            header_text(draft["sender_name"], "Sender name", required=False)
            header_text(draft["subject"], "Subject")
            body_text(draft["body"])
            if draft["status"] != "approved":
                approved = timestamp()
                connection.execute("UPDATE outreach_drafts SET status = 'approved', approved_at = ?, updated_at = ? WHERE id = ?",
                                   (approved, approved, draft_id))
            return self._draft(connection, draft_id)

    def reject_draft(self, draft_id, revision):
        with self._connection(write=True) as connection:
            draft = self._draft(connection, draft_id)
            self._revision(draft, revision)
            self._allowed(connection, draft["recipient_email"])
            if draft["status"] != "rejected":
                connection.execute("""UPDATE outreach_drafts SET status = 'rejected', approved_at = NULL,
                    revision = revision + 1, updated_at = ? WHERE id = ?""", (timestamp(), draft_id))
            return self._draft(connection, draft_id)

    def suppress(self, email, reason="Unsubscribe / do not contact"):
        address = email_address(email)
        reason = header_text(reason, "Suppression reason", 500)
        with self._connection(write=True) as connection:
            created = timestamp()
            connection.execute("""INSERT INTO outreach_suppressions VALUES (?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET reason = excluded.reason""", (address, reason, created))
            connection.execute("""UPDATE outreach_drafts SET status = 'suppressed', approved_at = NULL,
                revision = revision + 1, updated_at = ? WHERE status != 'suppressed' AND contact_id IN
                (SELECT id FROM outreach_contacts WHERE email = ?)""", (created, address))
            return dict(connection.execute("SELECT * FROM outreach_suppressions WHERE email = ?", (address,)).fetchone())

    def list_suppressions(self):
        with self._connection() as connection:
            return [dict(row) for row in connection.execute("SELECT * FROM outreach_suppressions ORDER BY created_at DESC, email")]

    def export_eml(self, draft_id):
        with self._connection(write=True) as connection:
            draft = self._draft(connection, draft_id)
            self._allowed(connection, draft["recipient_email"])
            if draft["status"] != "approved" or not draft["approved_at"]:
                raise OutreachError("approval_required", "Preview and explicitly approve this draft's current revision before downloading.", 409)
            message = EmailMessage(policy=SMTP)
            message["To"] = email_address(draft["recipient_email"])
            sender = email_address(draft["sender_email"])
            name = header_text(draft["sender_name"], "Sender name", required=False)
            message["From"] = formataddr((name, sender)) if name else sender
            message["Subject"] = header_text(draft["subject"], "Subject")
            message["Date"] = format_datetime(datetime.now(timezone.utc))
            message["Message-ID"] = make_msgid(domain="outreach.local")
            message["X-Unsent"] = "1"
            message["X-Outreach-Status"] = "approved-draft-not-sent"
            message.set_content(body_text(draft["body"]))
            payload = message.as_bytes()
            connection.execute("UPDATE outreach_drafts SET exported_at = ?, export_count = export_count + 1 WHERE id = ?",
                               (timestamp(), draft_id))
            return payload

    def stats(self, sender_email=""):
        with self._connection() as connection:
            counts = {status: 0 for status in ("draft", "approved", "rejected", "suppressed")}
            counts.update({row["status"]: row["total"] for row in connection.execute("SELECT status, COUNT(*) AS total FROM outreach_drafts GROUP BY status")})
            gmail = isinstance(sender_email, str) and sender_email.lower().endswith("@gmail.com")
            return dict(provider="gmail" if gmail else "unconfigured",
                        provider_status="not_connected" if gmail else "unconfigured", sender_email=sender_email,
                        delivery_mode="local_drafts_only", sending_enabled=False,
                        contacts=connection.execute("SELECT COUNT(*) FROM outreach_contacts").fetchone()[0],
                        suppressions=connection.execute("SELECT COUNT(*) FROM outreach_suppressions").fetchone()[0],
                        drafts=sum(counts.values()), statuses=counts,
                        eml_exports=connection.execute("SELECT COALESCE(SUM(export_count), 0) FROM outreach_drafts").fetchone()[0])

    def _review(self, connection, review_id):
        row = connection.execute("SELECT * FROM outreach_reviews WHERE id = ?", (review_id,)).fetchone()
        if row is None:
            raise OutreachError("review_not_found", "Review not found.", 404)
        return dict(row)

    def _review_event(self, connection, review_id, status):
        connection.execute("INSERT INTO outreach_review_events (review_id, status, created_at) VALUES (?, ?, ?)",
                           (review_id, status, timestamp()))

    def _stale_reviews(self, connection):
        rows = connection.execute("""SELECT review.id FROM outreach_reviews AS review
            JOIN outreach_drafts AS draft ON draft.id = review.draft_id
            WHERE review.status IN ('pending', 'ready') AND
            (review.revision != draft.revision OR draft.status IN ('suppressed', 'rejected'))""").fetchall()
        for row in rows:
            connection.execute("UPDATE outreach_reviews SET status = 'stale', updated_at = ? WHERE id = ?",
                               (timestamp(), row["id"]))
            self._review_event(connection, row["id"], "stale")

    def list_reviews(self):
        with self._connection(write=True) as connection:
            self._stale_reviews(connection)
            reviews = [dict(row) for row in connection.execute("SELECT * FROM outreach_reviews ORDER BY created_at DESC, id LIMIT 100")]
            for review in reviews:
                review["events"] = [dict(row) for row in connection.execute(
                    "SELECT status, created_at FROM outreach_review_events WHERE review_id = ? ORDER BY id", (review["id"],))]
            return reviews

    def start_review(self, draft_id, revision, mode, daily_limit):
        with self._connection(write=True) as connection:
            draft = self._draft(connection, draft_id)
            self._revision(draft, revision)
            self._allowed(connection, draft["recipient_email"])
            if draft["status"] == "rejected":
                raise OutreachError("draft_rejected", "Edit rejected drafts before requesting refinement.", 409)
            self._stale_reviews(connection)
            if connection.execute("SELECT 1 FROM outreach_reviews WHERE draft_id = ? AND status IN ('pending', 'ready')", (draft_id,)).fetchone():
                raise OutreachError("review_pending", "Apply or discard the existing review first.", 409)
            created = timestamp()
            if mode == "cloud":
                used = connection.execute("SELECT COUNT(*) FROM outreach_reviews WHERE mode = 'cloud' AND created_at >= ?",
                                          (created[:10],)).fetchone()[0]
                if not 1 <= daily_limit <= 20 or used >= daily_limit:
                    raise OutreachError("request_limit", "Daily Gemini request cap reached. No call made.", 429)
            review_id = uuid4().hex
            connection.execute("""INSERT INTO outreach_reviews
                (id, draft_id, revision, mode, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
                               (review_id, draft_id, revision, mode, created, created))
            self._review_event(connection, review_id, "pending")
            return self._review(connection, review_id)

    def finish_review(self, review_id, body=None, error_code=None):
        with self._connection(write=True) as connection:
            self._stale_reviews(connection)
            review = self._review(connection, review_id)
            if review["status"] != "pending":
                return review
            status = "failed" if error_code else "ready"
            safe_code = error_code if error_code in ("unsafe_plan", "provider_failed", "llm_disabled", "refinement_boundary") else "provider_failed"
            connection.execute("UPDATE outreach_reviews SET status = ?, body = ?, error_code = ?, updated_at = ? WHERE id = ?",
                               (status, body, safe_code if error_code else None, timestamp(), review_id))
            self._review_event(connection, review_id, status)
            return self._review(connection, review_id)

    def decide_review(self, review_id, revision, action):
        if action not in ("apply", "discard"):
            raise OutreachError("invalid_review_action", "Choose apply or discard.")
        with self._connection(write=True) as connection:
            review = self._review(connection, review_id)
            draft = self._draft(connection, review["draft_id"])
            if action == "apply":
                self._revision(draft, revision)
                self._allowed(connection, draft["recipient_email"])
                if review["status"] != "ready" or review["revision"] != revision or draft["status"] == "rejected":
                    raise OutreachError("review_conflict", "This proposal cannot be applied. Reload the review queue.", 409)
                connection.execute("""UPDATE outreach_drafts SET body = ?, revision = revision + 1,
                    status = 'draft', approved_at = NULL, updated_at = ? WHERE id = ?""",
                                   (body_text(review["body"]), timestamp(), draft["id"]))
                status = "applied"
            else:
                if type(revision) is not int or revision != review["revision"] or review["status"] not in ("pending", "ready", "failed", "stale"):
                    raise OutreachError("review_conflict", "This proposal is already resolved or the revision is stale.", 409)
                status = "discarded"
            connection.execute("UPDATE outreach_reviews SET status = ?, updated_at = ? WHERE id = ?",
                               (status, timestamp(), review_id))
            self._review_event(connection, review_id, status)
            return self._review(connection, review_id)
