"""Two-way local HTTP bridge between RoleAtlas (job-applying-agent) and ResumeMaker."""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DEFAULT_RESUMEMAKER_URL = "http://127.0.0.1:5174"

SUPPORTED_PLATFORMS = frozenset({
    "greenhouse",
    "lever",
    "ashby",
    "workday",
    "smartrecruiters",
    "workable",
    "recruitee",
    "breezy",
    "pinpoint",
    "generic",
})


def validate_loopback_target(url: str) -> str:
    cleaned = (url or DEFAULT_RESUMEMAKER_URL).strip().rstrip("/")
    parsed = urlsplit(cleaned)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.username or parsed.password:
        raise ValueError("ResumeMaker bridge target must be a loopback http://127.0.0.1 or http://localhost URL")
    return cleaned


def infer_ats_platform_and_external_id(job: dict[str, Any]) -> tuple[str, str, str]:
    raw_url = str(job.get("apply_url") or "").strip()
    source_kind = str(job.get("source_kind") or "").strip().lower()
    ext_id = str(job.get("external_id") or job.get("id") or "").strip()

    try:
        parsed = urlsplit(raw_url)
    except ValueError:
        parsed = None

    host = (parsed.hostname or "").lower().removeprefix("www.") if parsed else ""
    segments = [seg for seg in (parsed.path.split("/") if parsed else []) if seg]

    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io") or host.endswith(".greenhouse.io"):
        if "jobs" in [s.lower() for s in segments]:
            idx = [s.lower() for s in segments].index("jobs")
            if idx >= 1 and idx + 1 < len(segments):
                slug, jid = segments[idx - 1], segments[idx + 1]
                return "greenhouse", f"{slug}:{jid}", f"{parsed.scheme}://{parsed.netloc}/{slug}/jobs/{jid}"
        return "greenhouse", f"greenhouse:{ext_id}", raw_url

    if host == "jobs.lever.co" or host.endswith(".lever.co"):
        if len(segments) >= 2:
            slug, jid = segments[0], segments[1]
            apply_url = raw_url if raw_url.endswith("/apply") else f"{parsed.scheme}://{parsed.netloc}/{slug}/{jid}/apply"
            return "lever", f"{slug}:{jid}", apply_url
        return "lever", f"lever:{ext_id}", raw_url

    if host == "jobs.ashbyhq.com" or host.endswith(".ashbyhq.com"):
        if len(segments) >= 2:
            slug, jid = segments[0], segments[1]
            apply_url = raw_url if raw_url.endswith("/application") else f"{parsed.scheme}://{parsed.netloc}/{slug}/{jid}/application"
            return "ashby", f"{slug}:{jid}", apply_url
        return "ashby", f"ashby:{ext_id}", raw_url

    if host.endswith(".myworkdayjobs.com") or host.endswith(".myworkdaysite.com") or source_kind == "workday":
        tenant = host.split(".")[0] if host else "workday"
        last_seg = segments[-2] if len(segments) >= 2 and segments[-1].lower() == "apply" else (segments[-1] if segments else ext_id)
        jid = last_seg or hashlib.sha256(raw_url.encode()).hexdigest()[:12]
        return "workday", f"{tenant}:{jid}", raw_url

    if "smartrecruiters.com" in host or source_kind == "smartrecruiters":
        slug = segments[0] if len(segments) >= 2 else "smartrecruiters"
        jid = segments[1].split("-", 1)[0] if len(segments) >= 2 else ext_id
        return "smartrecruiters", f"{slug}:{jid}", raw_url

    if host == "apply.workable.com" or host.endswith(".workable.com"):
        if len(segments) >= 3 and segments[1] == "j":
            return "workable", f"{segments[0]}:{segments[2]}", raw_url
        return "workable", f"workable:{ext_id}", raw_url

    if host.endswith(".recruitee.com"):
        slug = host.removesuffix(".recruitee.com")
        jid = segments[-1] if segments else ext_id
        return "recruitee", f"{slug}:{jid}", raw_url

    if host.endswith(".breezy.hr"):
        slug = host.removesuffix(".breezy.hr")
        jid = segments[-1] if segments else ext_id
        return "breezy", f"{slug}:{jid}", raw_url

    if host.endswith(".pinpointhq.com"):
        slug = host.removesuffix(".pinpointhq.com")
        jid = segments[-1] if segments else ext_id
        return "pinpoint", f"{slug}:{jid}", raw_url

    if source_kind in SUPPORTED_PLATFORMS and source_kind != "generic":
        return source_kind, f"{source_kind}:{ext_id}", raw_url

    digest = hashlib.sha256((raw_url or ext_id).encode("utf-8")).hexdigest()[:16]
    return "generic", f"generic:{digest}", raw_url


def normalize_workplace_type(job: dict[str, Any]) -> str | None:
    mode = str(job.get("work_mode") or job.get("source_work_mode") or "").strip().lower()
    if mode in ("remote", "hybrid", "onsite"):
        return mode.capitalize()
    loc = str(job.get("location") or "")
    if re.search(r"\bremote\b", loc, re.I):
        return "Remote"
    if re.search(r"\bhybrid\b", loc, re.I):
        return "Hybrid"
    if re.search(r"\bon[- ]?site\b", loc, re.I):
        return "Onsite"
    return None


def to_external_discovered_job(job: dict[str, Any]) -> dict[str, Any] | None:
    raw_url = str(job.get("apply_url") or "").strip()
    if not raw_url.startswith(("http://", "https://")):
        return None
    title = str(job.get("title") or "").strip()
    company = str(job.get("company") or "").strip()
    if not title or not company:
        return None
    platform, external_id, apply_url = infer_ats_platform_and_external_id(job)
    payload: dict[str, Any] = {
        "externalId": external_id,
        "atsPlatform": platform,
        "jobUrl": raw_url,
        "applyUrl": apply_url,
        "companyName": company,
        "jobTitle": title,
        "location": str(job.get("location") or "India").strip() or "India",
        "rawDescriptionText": str(job.get("description") or title).strip(),
        "sourceRepo": "job-applying-agent",
    }
    workplace = normalize_workplace_type(job)
    if workplace:
        payload["workplaceType"] = workplace
    return payload


def _http_json(url: str, method: str = "GET", body: dict[str, Any] | None = None, timeout: float = 10.0) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8", errors="replace").strip()
        return json.loads(raw) if raw else {}


def pull_resumemaker_status_map(
    store: Any,
    target_url: str = DEFAULT_RESUMEMAKER_URL,
    applications_db_path: str | Path | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    base_url = validate_loopback_target(target_url)
    response = _http_json(f"{base_url}/api/jobs/status-map", method="GET", timeout=timeout)
    status_map = response.get("statusMap", response) if isinstance(response, dict) else {}
    if not isinstance(status_map, dict):
        status_map = {}

    store.meta("resumemaker_status_map", status_map)

    recorded_submitted = 0
    if applications_db_path:
        from core.storage import ApplicationStore
        app_store = ApplicationStore(str(applications_db_path))
        for ext_key, entry in status_map.items():
            if not isinstance(entry, dict) or entry.get("stage") != "submitted":
                continue
            job_url = str(entry.get("jobUrl") or "").strip()
            if job_url and not app_store.has_applied(job_url, job_id=str(ext_key)):
                app_store.log_application(
                    platform=str(entry.get("atsPlatform") or "resumemaker"),
                    job_title=str(entry.get("jobTitle") or "Synced Role"),
                    company_name=str(entry.get("companyName") or "Synced Company"),
                    job_url=job_url,
                    status="SUBMITTED",
                    mode="resumemaker_bridge",
                    job_id=str(ext_key),
                    notes="Synced submitted status from ResumeMaker sidecar",
                )
                recorded_submitted += 1

    return {
        "ok": True,
        "target": base_url,
        "trackedCount": len(status_map),
        "submittedSyncedCount": recorded_submitted,
    }


def push_jobs_to_resumemaker(
    store: Any,
    profile: dict[str, Any] | None = None,
    target_url: str = DEFAULT_RESUMEMAKER_URL,
    include_excluded: bool = False,
    limit: int = 400,
    batch_size: int = 100,
    snapshot: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    base_url = validate_loopback_target(target_url)
    snap = snapshot if snapshot is not None else store.snapshot(profile, include_excluded=include_excluded)
    raw_jobs = snap.get("jobs", [])

    candidates = [
        item for item in raw_jobs
        if item.get("active", True) and (include_excluded or item.get("status") in ("shortlisted", "review"))
    ]
    candidates.sort(key=lambda j: (j.get("status") != "shortlisted", -(j.get("score") or 0)))

    converted: list[dict[str, Any]] = []
    for record in candidates[: max(1, limit)]:
        mapped = to_external_discovered_job(record)
        if mapped is not None:
            converted.append(mapped)

    pushed = 0
    added = 0
    batches = 0
    fallback_urls_used = False

    for offset in range(0, len(converted), max(1, batch_size)):
        chunk = converted[offset : offset + max(1, batch_size)]
        batches += 1
        try:
            res = _http_json(
                f"{base_url}/api/jobs/ingest-batch",
                method="POST",
                body={"jobs": chunk},
                timeout=timeout,
            )
            pushed += len(chunk)
            if isinstance(res, dict):
                added += int(res.get("addedCount") or res.get("importedCount") or 0)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                fallback_urls_used = True
                urls = [item["jobUrl"] for item in chunk if item.get("jobUrl")]
                res = _http_json(
                    f"{base_url}/api/jobs/enqueue-urls",
                    method="POST",
                    body={"urls": urls[:25]},
                    timeout=timeout,
                )
                pushed += min(len(urls), 25)
                if isinstance(res, dict):
                    added += int(res.get("addedCount") or 0)
            else:
                raise

    status_sync: dict[str, Any] = {"ok": False, "trackedCount": 0}
    try:
        status_sync = pull_resumemaker_status_map(
            store,
            target_url=base_url,
            applications_db_path=os.environ.get("ROLEATLAS_APPLICATIONS_DB"),
            timeout=timeout,
        )
    except (urllib.error.URLError, OSError, ValueError):
        pass

    return {
        "ok": True,
        "target": base_url,
        "candidatesPrepared": len(converted),
        "pushedCount": pushed,
        "addedCount": added,
        "batches": batches,
        "fallbackEnqueueUsed": fallback_urls_used,
        "statusSync": status_sync,
    }
