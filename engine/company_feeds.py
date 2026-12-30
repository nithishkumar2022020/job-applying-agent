from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request
import urllib.robotparser
import os
import time
from threading import Lock
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict, field
from html.parser import HTMLParser
from typing import Any
from engine.role_relevance import COMMERCIAL, SUPPORT, UNRELATED, SOFTWARE, screening_title

USER_AGENT = "WranglerDiscovery/1.0 (+https://github.com/nithishkumar2022020/job-applying-agent)"
WORKDAY_BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
REQUEST_TIMES = {}
REQUEST_LOCK = Lock()
WORKDAY_SHARD_RE = re.compile(r'(?:^|\.)(wd\d{1,3})\.myworkday(?:jobs|site)\.com$', re.I)
WORKDAY_TARGET_RE = re.compile(
    r'^(?:workday:)?(?:https?://)?(?P<tenant>[a-z0-9][a-z0-9-]*)\.(?P<dc>wd\d{1,3})(?:\.myworkdayjobs\.com)?/(?:[a-z]{2}-[A-Za-z]{2}/)?(?P<site>[A-Za-z0-9][A-Za-z0-9_-]*)',
    re.I,
)
GLOBAL_REMOTE_LOCATION_RE = re.compile(r'\b(remote|work from home|wfh|anywhere|worldwide|global|distributed|apac|asia[- ]pacific)\b', re.I)
FOREIGN_ONLY_LOCATION_RE = re.compile(
    r'\b(us|usa|united states|u\.s\.a?\.?|uk|united kingdom|london|england|canada|toronto|vancouver|germany|berlin|munich|france|paris|europe|eu only|emea|latam|brazil|mexico|australia|sydney|melbourne|japan|tokyo|korea|seoul|israel|tel aviv|poland|spain|netherlands|amsterdam|ireland|dublin)\b',
    re.I,
)
WORKDAY_ROBOTS_CACHE: dict[str, tuple[float, int, str]] = {}


def rate_limit_key(url_or_host: str) -> str:
    host = (urlsplit(url_or_host).hostname if '://' in url_or_host else url_or_host).strip().lower()
    shard = WORKDAY_SHARD_RE.search(host)
    if shard:
        return f"{shard.group(1).lower()}.myworkdayjobs.com"
    return host


def pace_request(url_or_host: str, min_interval: float | None = None) -> None:
    key = rate_limit_key(url_or_host)
    if not key:
        return
    is_workday = key.endswith('.myworkdayjobs.com')
    if min_interval is None:
        if is_workday:
            min_interval = float(os.environ.get('ROLEATLAS_WORKDAY_INTERVAL_SEC', '1.25'))
        elif os.environ.get('ROLEATLAS_BACKGROUND') == '1':
            min_interval = 2.0
        else:
            min_interval = float(os.environ.get('ROLEATLAS_FOREGROUND_INTERVAL_SEC', '0.0'))
    if min_interval <= 0:
        return
    with REQUEST_LOCK:
        clock = time.monotonic()
        scheduled = max(clock, REQUEST_TIMES.get(key, 0.0) + min_interval)
        REQUEST_TIMES[key] = scheduled
    wait_sec = scheduled - clock
    if wait_sec > 0:
        time.sleep(wait_sec)

@dataclass(slots=True)
class Job:
    source: str
    source_kind: str
    external_id: str
    title: str
    company: str
    location: str
    description: str
    apply_url: str
    posted_at: str | None = None
    salary_text: str | None = None
    company_type: str = "unknown"
    company_size: str = "unknown"
    work_mode: str = ""
    description_sections: list[dict] = field(default_factory=list)
    compensation: dict = field(default_factory=dict)
    source_updated_at: str | None = None
    valid_through: str | None = None
    details_status: str = 'available'
    employment_type: str = ''


@dataclass
class SourceResult:
    jobs: list[Job]
    listings_complete: bool = True
    details_complete: bool = True
    coverage_scope: str = 'full_board'
    discovered_count: int = 0
    fetched_detail_count: int = 0
    deferred_count: int = 0
    errors: list[str] = field(default_factory=list)
    reused_detail_count: int = 0

    def __iter__(self):
        return iter(self.jobs)

    def __len__(self):
        return len(self.jobs)

    def __getitem__(self, index):
        return self.jobs[index]


def result_for(source, value):
    if isinstance(value, SourceResult):
        result = value
    else:
        jobs = list(value)
        deferred = sum(not job.description for job in jobs)
        result = SourceResult(jobs, details_complete=deferred == 0, deferred_count=deferred)
    result.coverage_scope = source.get('coverage_scope', 'bounded_search' if result.coverage_scope == 'full_board' and source.get('kind') in ('openroles', 'jobspy') else result.coverage_scope)
    if not result.discovered_count:
        result.discovered_count = len(result.jobs)
    if not result.fetched_detail_count:
        result.fetched_detail_count = sum(bool(job.description) for job in result.jobs)
    return result


def role_priority(title):
    lowered = title.lower()
    return (bool(re.search(r'\b(senior|sr|staff|principal|lead|manager|director|architect|iii|iv)\b|\b(?:engineer|developer|scientist|sde)\s*[3-9]\b', lowered)),
            not bool(re.search(r'\bai\b|genai|machine learning|llm|python|agentic|rag|pytorch|langchain', lowered)),
            not bool(re.search(r'graduate|junior|fresher|trainee|associate|entry|new grad', lowered)), lowered)


def detail_candidate(title, location, source, external_id, employment_type=''):
    from engine.geography import locate_cities
    from engine.job_evidence import employment_evidence
    screened = screening_title(title, source.get('company', ''))
    role_title = screened.split(',', 1)[0] if SOFTWARE.search(screened.split(',', 1)[0]) else screened
    if role_priority(screened)[0] or COMMERCIAL.search(role_title) or SUPPORT.search(screened) or UNRELATED.search(screened):
        return False
    employment, _ = employment_evidence(dict(title=screened, employment_type=employment_type), [])
    if employment not in ('full_time', 'unknown'):
        return False
    if not (SOFTWARE.search(screened) or re.search(r'\bengineer\b|\b(?:ai|ml|llm|rag)\b', screened, re.I)):
        return False
    preferred_modes = source.get('_preferred_work_types')
    remote_allowed = True if not preferred_modes else ('remote' in {str(m).lower().replace('-', '').replace(' ', '') for m in preferred_modes})
    is_remote_loc = bool(re.search(r'\bremote\b|work from home', location, re.I))
    if is_remote_loc and not remote_allowed:
        return False
    places = locate_cities(location)
    states = {place['state'] for place in places}
    if states and states.issubset(set(source.get('_excluded_states', []))):
        return False
    has_foreign_lock = bool(FOREIGN_ONLY_LOCATION_RE.search(location) and not re.search(r'\b(india|apac|global|worldwide|anywhere)\b', location, re.I))
    is_eligible_remote = bool(remote_allowed and GLOBAL_REMOTE_LOCATION_RE.search(location) and not has_foreign_lock)
    if not states and not re.search(r'\bindia\b', location, re.I) and not is_eligible_remote:
        return False
    recent = source.get('_recent_detail_titles', {}).get(str(external_id))
    return recent != clean_text(title)


def employment_label(value):
    return clean_text(value.get('label')) if isinstance(value, dict) else clean_text(value) if isinstance(value, str) else ''

def clean_text(value: Any) -> str:
    if not value:
        return ""
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    value = re.sub(r"<[^>]+>", " ", html.unescape(value))
    return re.sub(r"\s+", " ", value).strip()

def request_bytes(url: str) -> bytes:
    pace_request(url)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/rss+xml, application/xml, text/xml"},
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()

def fetch_json(url: str) -> Any:
    return json.loads(request_bytes(url).decode("utf-8"))

def contains_term(text: str, term: str) -> bool:
    normalized_term = term.lower().strip()
    if len(normalized_term) <= 3 and normalized_term.isalnum():
        return re.search(rf"\b{re.escape(normalized_term)}\b", text.lower()) is not None
    return normalized_term in text.lower()

def fetch_greenhouse(source: dict[str, Any]) -> list[Job]:
    from engine.job_evidence import description_sections
    slug = source["slug"]
    data = fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    jobs = []
    for item in data.get("jobs", []):
        jobs.append(
            Job(
                source=source["name"],
                source_kind="greenhouse",
                external_id=str(item.get("id", "")),
                title=clean_text(item.get("title")),
                company=clean_text(source.get("company", source["name"])),
                location=clean_text((item.get("location") or {}).get("name")),
                description=clean_text(item.get("content")),
                apply_url=item.get("absolute_url", ""),
                description_sections=description_sections(item.get('content') or ''),
                source_updated_at=item.get("updated_at"),
                company_type=source.get("company_type", "unknown"),
                company_size=source.get("company_size", "unknown"),
            )
        )
    return jobs

def fetch_lever(source: dict[str, Any]) -> list[Job]:
    from engine.job_evidence import description_sections, section_kind, parse_date
    slug = source["slug"]
    data = fetch_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    jobs = []
    for item in data:
        categories = item.get("categories") or {}
        description = " ".join(
            clean_text(part)
            for part in [item.get("descriptionPlain"), item.get("additionalPlain"), item.get("lists")]
        )
        sections = description_sections(item.get('descriptionPlain') or item.get('description') or '')
        sections += [dict(heading=part.get('text') or 'Requirements', kind=section_kind(part.get('text') or ''), text=clean_text(part.get('content'))) for part in item.get('lists', []) if isinstance(part, dict) and part.get('content')]
        sections += [dict(heading='Additional information', kind='company', text=clean_text(item.get('additionalPlain')))] if item.get('additionalPlain') else []
        jobs.append(
            Job(
                source=source["name"],
                source_kind="lever",
                external_id=str(item.get("id", "")),
                title=clean_text(item.get("text")),
                company=clean_text(source.get("company", source["name"])),
                location=clean_text(categories.get("location")),
                work_mode=clean_text(item.get("workplaceType")),
                employment_type=clean_text(categories.get('commitment')),
                description=description,
                apply_url=item.get("applyUrl") or item.get("hostedUrl") or "",
                posted_at=parse_date(item.get('createdAt')).isoformat() if parse_date(item.get('createdAt')) else None,
                description_sections=sections,
                company_type=source.get("company_type", "unknown"),
                company_size=source.get("company_size", "unknown"),
            )
        )
    return jobs

def fetch_ashby(source: dict[str, Any]) -> list[Job]:
    from engine.job_evidence import description_sections
    slug = source["slug"]
    data = fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    jobs = []
    for item in data.get("jobs", []):
        if item.get('isListed') is False:
            continue
        compensation = item.get("compensation") or {}
        salary_text = clean_text(json.dumps(compensation)) if any(compensation.values()) else None
        location = clean_text(item.get('location'))
        components = [part for part in compensation.get('summaryComponents', []) if part.get('compensationType') == 'Salary']
        tiers = compensation.get('compensationTiers') or []
        normalized = {}
        if len(components) == 1 and len(tiers) <= 1 and not item.get('secondaryLocations') and re.search(r'\bindia\b|bangalore|bengaluru|pune|mumbai|delhi|noida|gurugram|chennai', location, re.I):
            part = components[0]
            normalized = dict(currency=part.get('currencyCode'), minimum=part.get('minValue'), interval=part.get('interval'), scope='listing', location=location)
        jobs.append(
            Job(
                source=source["name"],
                source_kind="ashby",
                external_id=str(item.get("id") or item.get("jobUrl") or ""),
                title=clean_text(item.get("title")),
                company=clean_text(source.get("company", source["name"])),
                location=clean_text(item.get("location")),
                work_mode=clean_text(item.get("workplaceType")) or ("remote" if item.get("isRemote") else ""),
                employment_type=clean_text(item.get('employmentType')),
                description=clean_text(item.get("descriptionPlain") or item.get("descriptionHtml")),
                apply_url=item.get("applyUrl") or item.get("jobUrl") or "",
                posted_at=item.get("publishedAt"),
                salary_text=salary_text,
                description_sections=description_sections(item.get('descriptionHtml') or item.get('descriptionPlain') or ''),
                compensation=normalized,
                company_type=source.get("company_type", "unknown"),
                company_size=source.get("company_size", "unknown"),
            )
        )
    return jobs

def fetch_smartrecruiters(source: dict[str, Any]) -> list[Job]:
    from engine.job_evidence import description_sections
    slug = source["slug"]
    listings = []
    errors = []
    complete = True
    for page in range(max(1, min(20, int(source.get("max_pages", 10))))):
        try:
            data = fetch_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?country=in&limit=100&offset={page * 100}")
        except Exception as error:
            if not listings:
                raise
            complete = False
            errors.append(f'Listing page {page + 1}: {str(error)[:200]}; earlier metadata retained')
            break
        listings.extend(data.get("content", []))
        if (page + 1) * 100 >= data.get("totalFound", 0):
            break
    if len(listings) < data.get('totalFound', 0):
        complete = False
        errors.append('India pagination limit reached; absent cached records were not retired')
    targets = [
        item for item in listings
        if (item.get("location") or {}).get("country", "").lower() == "in"
        and detail_candidate(item.get('name', ''), ('Remote, ' if (item.get('location') or {}).get('remote') else '') + ((item.get('location') or {}).get('fullLocation') or (clean_text((item.get('location') or {}).get('city')) + ', India')), source, item.get('id'), employment_label(item.get('typeOfEmployment')))
    ]
    targets.sort(key=lambda item: (str(item.get('id')) in source.get('_known_detail_ids', []), role_priority(item.get('name', ''))))
    targets = targets[:max(0, min(150, int(source.get('detail_limit', 40))))]

    def detail_job(item: dict[str, Any]) -> Job:
        detail = fetch_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{item['id']}")
        location = detail.get("location") or {}
        sections = (detail.get("jobAd") or {}).get("sections") or {}
        description = " ".join(clean_text(sections.get(key, {}).get("text")) for key in ("jobDescription", "qualifications", "additionalInformation"))
        level = clean_text((detail.get("experienceLevel") or {}).get("label"))
        bare_years = re.search(r"\b(\d{1,2}\s*(?:(?:-|–|to)\s*\d{1,2})?\+?)\s*$", description)
        if bare_years:
            description += " Required experience: " + bare_years.group(1) + " years."
        return Job(
            source=source["name"], source_kind="smartrecruiters", external_id=str(item["id"]),
            title=clean_text(detail.get("name")), company=source.get("company", source["name"]),
            location=clean_text(location.get("fullLocation")) or clean_text(location.get("city")) + ", India",
            work_mode="hybrid" if location.get("hybrid") else "remote" if location.get("remote") else "",
            description=description + " Experience level: " + level,
            apply_url=detail.get("applyUrl") or detail.get("postingUrl") or "",
            posted_at=detail.get("releasedDate"), company_type=source.get("company_type", "unknown"),
            company_size=source.get("company_size", "unknown"),
            description_sections=[part for key in ('jobDescription', 'qualifications') for part in description_sections(sections.get(key, {}).get('text') or '')],
            valid_through=detail.get('validThrough'),
            employment_type=employment_label(detail.get('typeOfEmployment')) or employment_label(item.get('typeOfEmployment')),
        )

    jobs = {}
    def safe_detail(item):
        try:
            return detail_job(item)
        except Exception as error:
            errors.append(f'Detail {item["id"]}: {str(error)[:200]}')
            return None
    with ThreadPoolExecutor(max_workers=2) as executor:
        for job in executor.map(safe_detail, targets):
            if job:
                jobs[job.external_id] = job
    fetched = len(jobs)
    for item in listings:
        if str(item['id']) in jobs or (item.get('location') or {}).get('country', '').lower() != 'in':
            continue
        location = item.get('location') or {}
        jobs[str(item['id'])] = Job(source=source['name'], source_kind='smartrecruiters', external_id=str(item['id']),
            title=clean_text(item.get('name')), company=source.get('company', source['name']),
            location=clean_text(location.get('fullLocation')) or clean_text(location.get('city')) + ', India', description='',
            apply_url=f'https://jobs.smartrecruiters.com/{slug}/{item["id"]}', details_status='deferred',
            posted_at=item.get('releasedDate'), employment_type=employment_label(item.get('typeOfEmployment')),
            work_mode='hybrid' if location.get('hybrid') else 'remote' if location.get('remote') else '')
    deferred = sum(not job.description for job in jobs.values())
    return SourceResult(list(jobs.values()), listings_complete=complete, details_complete=deferred == 0 and not errors,
                        coverage_scope='india_board', discovered_count=len(listings), fetched_detail_count=fetched,
                        deferred_count=deferred, errors=errors)

class CareerDescriptionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if self.depth or "jobdescription" in (attributes.get("class") or "").split():
            if tag not in {"br", "hr", "img", "input", "meta", "link", "wbr"}:
                self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self.depth and tag not in {"br", "hr", "img", "input", "meta", "link", "wbr"}:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)

def fetch_career_pages(source: dict[str, Any]) -> list[Job]:
    jobs = []
    for lead in source.get("listings", []):
        parser = CareerDescriptionParser()
        parser.feed(request_bytes(lead["url"]).decode("utf-8"))
        description = clean_text(" ".join(parser.parts))
        if not description:
            raise ValueError("Job description missing; listing may be closed or page structure changed")
        jobs.append(Job(
            source=source["name"], source_kind="career_pages", external_id=lead["url"],
            title=lead["title"], company=source["company"], location=lead["location"],
            description=description, apply_url=lead["url"], posted_at=lead.get("posted_at"),
            company_type=source.get("company_type", "unknown"), company_size=source.get("company_size", "unknown"),
        ))
    return jobs

def parse_workday_target(target: str) -> tuple[str, str, str] | None:
    m = WORKDAY_TARGET_RE.match((target or "").strip())
    if not m or m.group("site").lower() in ("wday", "en-us"):
        return None
    return m.group("tenant").lower(), m.group("dc").lower(), m.group("site")


def _workday_robots_explicit_disallow(host: str, cxs_path: str) -> str | None:
    cached = WORKDAY_ROBOTS_CACHE.get(host)
    now_mono = time.monotonic()
    if cached and now_mono - cached[0] < 3600:
        status, body = cached[1], cached[2]
    else:
        pace_request(host)
        req = urllib.request.Request(
            f"https://{host}/robots.txt",
            headers={"User-Agent": WORKDAY_BROWSER_UA, "Accept": "text/plain,*/*"},
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                status = resp.status
                body = resp.read(256_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            status, body = err.code, ""
            err.close()
        except Exception:
            status, body = 0, ""
        if status not in (429, 503):
            WORKDAY_ROBOTS_CACHE[host] = (now_mono, status, body)

    if status == 200 and body:
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(body.splitlines())
        if not rp.can_fetch("*", cxs_path):
            return f"robots.txt on {host} explicitly disallows {cxs_path}"
    return None


def fetch_workday_cxs_fallback(source: dict[str, Any], tenant: str, dc: str, site: str) -> SourceResult:
    from engine.geography import locate_cities
    from engine.job_evidence import description_sections

    host = f"{tenant}.{dc}.myworkdayjobs.com"
    cxs_jobs_path = f"/wday/cxs/{tenant}/{site}/jobs"
    disallow = _workday_robots_explicit_disallow(host, cxs_jobs_path)
    if disallow:
        raise ValueError(disallow)

    queries = list(source.get("queries") or ["India", "AI Engineer", "Software Engineer"])
    raw_postings: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    headers = {
        "User-Agent": WORKDAY_BROWSER_UA,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": f"https://{host}",
    }

    search_terms = ["India"] + [q for q in queries[:3] if q.lower() != "india"]
    for term in search_terms:
        pace_request(host)
        payload = json.dumps({"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": term}).encode("utf-8")
        req = urllib.request.Request(f"https://{host}{cxs_jobs_path}", data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read(4_000_000).decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as err:
            code = err.code
            err.close()
            if code in (429, 503):
                errors.append(f"Workday CXS rate-limited (HTTP {code}) on query '{term}'")
                break
            errors.append(f"Workday CXS HTTP {code} on query '{term}'")
            continue
        except Exception as err:
            errors.append(f"Workday CXS error on '{term}': {str(err)[:160]}")
            continue

        for post in data.get("jobPostings") or []:
            ext_path = str(post.get("externalPath") or "").strip()
            if not ext_path.startswith("/job/"):
                continue
            raw_postings.setdefault(ext_path, post)
        if len(raw_postings) >= 60:
            break

    if not raw_postings and errors:
        raise ValueError("; ".join(errors))

    jobs_by_id: dict[str, Job] = {}
    for ext_path, post in raw_postings.items():
        title = clean_text(post.get("title"))
        loc = clean_text(post.get("locationsText") or "India")
        if not title:
            continue
        if not (re.search(r"\bindia\b", loc, re.I) or locate_cities(loc) or GLOBAL_REMOTE_LOCATION_RE.search(loc)):
            continue
        ext_id = ext_path.rsplit("/", 1)[-1] or ext_path
        apply_url = f"https://{host}/{site}{ext_path}"
        jobs_by_id[ext_path] = Job(
            source=source["name"],
            source_kind="openroles",
            external_id=ext_id,
            title=title,
            company=clean_text(source.get("company", source["name"])),
            location=loc,
            description="",
            apply_url=apply_url,
            company_type=source.get("company_type", "unknown"),
            company_size=source.get("company_size", "unknown"),
            details_status="deferred",
        )

    wanted = [
        (ext_path, j) for ext_path, j in jobs_by_id.items()
        if detail_candidate(j.title, j.location, source, j.external_id)
    ]
    wanted.sort(key=lambda pair: (pair[1].external_id in source.get("_known_detail_ids", []), role_priority(pair[1].title)))
    fetched_details = 0
    detail_cap = max(0, min(25, int(source.get("detail_limit", 15))))

    for ext_path, job_obj in wanted[:detail_cap]:
        pace_request(host)
        detail_url = f"https://{host}/wday/cxs/{tenant}/{site}{ext_path}"
        req = urllib.request.Request(
            detail_url,
            headers={"User-Agent": WORKDAY_BROWSER_UA, "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                detail = json.loads(resp.read(4_000_000).decode("utf-8", errors="replace"))
            info = detail.get("jobPostingInfo") or {}
            raw_html = str(info.get("jobDescription") or "")
            if raw_html:
                job_obj.description = clean_text(raw_html)
                job_obj.description_sections = description_sections(raw_html)
                job_obj.details_status = "available"
                job_obj.employment_type = clean_text(info.get("timeType"))
                if info.get("location"):
                    locs = [str(info["location"])] + [str(x) for x in (info.get("additionalLocations") or []) if x]
                    job_obj.location = clean_text("; ".join(locs))
                if info.get("externalUrl"):
                    job_obj.apply_url = str(info["externalUrl"])
                fetched_details += 1
        except Exception as err:
            errors.append(f"Detail {job_obj.external_id}: {str(err)[:140]}")

    result_list = list(jobs_by_id.values())
    deferred = sum(not j.description for j in result_list)
    return SourceResult(
        result_list,
        listings_complete=not errors,
        details_complete=deferred == 0 and not errors,
        coverage_scope="bounded_search",
        discovered_count=len(result_list),
        fetched_detail_count=fetched_details,
        deferred_count=deferred,
        errors=errors,
    )


def fetch_openroles(source: dict[str, Any]) -> list[Job]:
    try:
        import openroles
        from openroles import _http as openroles_http
    except ImportError as error:
        raise ValueError("Install public employer connector: pip install openroles==0.5.1") from error
    cache_dir = os.environ.get("ROLEATLAS_FEED_CACHE")
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        openroles.configure(user_agent=USER_AGENT, cache_dir=cache_dir)
    else:
        openroles.configure(user_agent=USER_AGENT)

    wd_target = parse_workday_target(str(source.get("target") or ""))
    if wd_target:
        tenant, dc, site = wd_target
        wd_host = f"{tenant}.{dc}.myworkdayjobs.com"
        pace_request(wd_host)
        wd_delay = float(os.environ.get("ROLEATLAS_WORKDAY_INTERVAL_SEC", "1.25"))
        if wd_delay > 0:
            openroles_http._DELAYS[wd_host] = max(openroles_http._DELAYS.get(wd_host, 0.0), wd_delay)

    from openroles.discover import parse
    board = parse(source['target'])
    if board and board.ats == 'careersite':
        return fetch_sitemap_window(source, board.token)
    report: dict[str, Any] = {}
    try:
        listings = openroles.fetch(source["target"], country="India", details=False,
                                   workday_queries=source.get("queries"), report=report)
    except openroles.BoardError as error:
        err_text = str(error)
        if wd_target and re.search(r"HTTP\s*(?:429|503)|asked to slow down|robots\.txt.*could not be read", err_text, re.I):
            backoff = float(os.environ.get("ROLEATLAS_WORKDAY_BACKOFF_SEC", "1.5"))
            if backoff > 0:
                time.sleep(backoff)
            return fetch_workday_cxs_fallback(source, *wd_target)
        raise ValueError(err_text) from error
    listing_errors = [str(value) for value in report.values() if value.get('error') or value.get('listing_errors')]
    if wd_target and not listings and any(re.search(r"HTTP\s*(?:429|503)|asked to slow down|robots\.txt.*could not be read", e, re.I) for e in listing_errors):
        backoff = float(os.environ.get("ROLEATLAS_WORKDAY_BACKOFF_SEC", "1.5"))
        if backoff > 0:
            time.sleep(backoff)
        return fetch_workday_cxs_fallback(source, *wd_target)
    wanted = [item for item in listings if not item.description and detail_candidate(item.title, item.location, source, item.id)]
    wanted.sort(key=lambda item: (item.id in source.get('_known_detail_ids', []), role_priority(item.title)))
    selected = {item.id for item in wanted[:max(0, min(150, int(source.get('detail_limit', 40))))]}
    detail_report = {}
    errors = list(listing_errors)
    if selected:
        if wd_target:
            pace_request(f"{wd_target[0]}.{wd_target[1]}.myworkdayjobs.com")
        try:
            detailed = openroles.fetch(source['target'], country='India', details=lambda item: item.id in selected,
                                      workday_queries=source.get('queries'), report=detail_report)
            by_id = {item.id: item for item in detailed if item.description}
            listings = [by_id.get(item.id, item) for item in listings]
        except openroles.BoardError as error:
            errors.append('Detail pass: ' + str(error))
        errors += [str(value) for value in detail_report.values() if value.get('error') or value.get('listing_errors') or value.get('detail_errors')]
    jobs = [openroles_job(source, item) for item in listings]
    deferred = sum(not item.description for item in listings)
    return SourceResult(jobs, listings_complete=not listing_errors, details_complete=deferred == 0 and not errors,
                        coverage_scope='bounded_search', discovered_count=len(listings), fetched_detail_count=len(jobs)-deferred,
                        deferred_count=deferred, errors=errors)

def openroles_job(source, item):
    from engine.job_evidence import parse_date
    compensation = {}
    locations = getattr(item, 'locations', []) or [item.location]
    if locations and all(re.search(r'\bindia\b', location, re.I) for location in locations):
        currency = getattr(item, 'salary_currency', '')
        interval = getattr(item, 'salary_period', '')
        minimum = getattr(item, 'salary_min', None)
        if currency == 'INR' and interval in ('year', 'month') and minimum is not None:
            compensation = dict(currency=currency, interval={'year': 'annual', 'month': 'monthly'}[interval], minimum=minimum, scope='listing', location=item.location)
    return Job(source=source['name'], source_kind='openroles', external_id=item.id, title=clean_text(item.title),
               company=source['company'], location=clean_text(item.location), description=clean_text(item.description),
               apply_url=item.url, work_mode=item.workplace or ('remote' if item.remote is True else ''),
               posted_at=item.posted if parse_date(item.posted) else None, salary_text=item.compensation or None,
               company_type=source.get('company_type', 'unknown'), company_size=source.get('company_size', 'unknown'),
               details_status='available' if item.description else 'deferred',
               employment_type=clean_text(getattr(item, 'employment_type', '')), valid_through=getattr(item, 'deadline', '') if parse_date(getattr(item, 'deadline', '')) else None,
               compensation=compensation)


def fetch_sitemap_window(source, token):
    from openroles.providers import careersite
    from engine.job_identity import canonical_url
    queries = source.get('queries') or None
    listed = careersite.job_pages(token, queries)
    known = set(source.get('_known_detail_urls', []))
    recent = set(source.get('_recent_detail_urls', []))
    unseen = any(canonical_url(url) not in known for url, _ in listed)
    skipped = known if unseen else recent
    report = {}
    items = careersite.fetch(token, queries=queries, limit=max(0, min(150, int(source.get('detail_limit', 40)))),
                            skip=lambda url: canonical_url(url) in skipped, report=report)
    errors = ['Job page unavailable: ' + str(reason)[:180] for reason in (report.get('page_errors') or {}).values()]
    read = report.get('pages_read', 0)
    deferred = max(0, report.get('pages_listed', len(listed))-read)
    errors.append('Bounded sitemap window, not a complete employer scan; unvisited cached records were not retired')
    jobs = [openroles_job(source, item) for item in items]
    return SourceResult(jobs, listings_complete=False, details_complete=deferred == 0 and not report.get('page_errors'),
                        coverage_scope='sitemap_window', discovered_count=report.get('pages_listed', len(listed)),
                        fetched_detail_count=len(jobs), deferred_count=deferred, errors=errors)


def normalize_india_location(location: str) -> str:
    if not contains_term(location, "india"):
        return location
    states = {"DL": "Delhi", "HR": "Haryana", "UP": "Uttar Pradesh", "KA": "Karnataka", "KL": "Kerala",
              "MH": "Maharashtra", "MP": "Madhya Pradesh", "TN": "Tamil Nadu", "GJ": "Gujarat", "RJ": "Rajasthan",
              "WB": "West Bengal", "PB": "Punjab", "CH": "Chandigarh", "UK": "Uttarakhand", "OD": "Odisha",
              "BR": "Bihar", "JH": "Jharkhand", "AS": "Assam", "GA": "Goa", "CG": "Chhattisgarh",
              "AP": "Andhra Pradesh", "TS": "Telangana", "TG": "Telangana"}
    return re.sub(r"\b[A-Z]{2}\b", lambda match: states.get(match.group(), match.group()), location)

def fetch_jobspy(source: dict[str, Any]) -> list[Job]:
    try:
        import pandas as pd
        from jobspy import scrape_jobs
    except ImportError as error:
        raise ValueError("Install optional India portal connector: pip install python-jobspy==1.4.1") from error
    site = source.get("site")
    if site not in {"naukri", "indeed"}:
        raise ValueError("This connector is configured for Naukri and Indeed India discovery only")
    data = scrape_jobs(site_name=[site], search_term=source["query"], location=source.get("location", "India"),
                       country_indeed="India", results_wanted=min(int(source.get("results_wanted", 30)), 100),
                       hours_old=int(source.get("hours_old", 168)), fetch_description=True,
                       is_remote=None, verbose=0)
    if getattr(data, "empty", False):
        raise ValueError("JobSpy returned no results: query may be empty or blocked; coverage is unconfirmed")
    jobs = []
    for row in data.to_dict(orient="records"):
        def value(key: str) -> Any:
            item = row.get(key)
            if item is None or isinstance(item, (list, dict, tuple)):
                return item
            return None if pd.isna(item) else item

        salary = None
        amount = value("min_amount")
        currency = clean_text(value("currency"))
        interval = clean_text(value("interval")).lower()
        if amount is not None and currency.upper() == "INR":
            multiplier = {"yearly": 1, "annual": 1, "monthly": 12}.get(interval)
            if multiplier:
                salary = f"INR {int(float(amount) * multiplier)} per annum"
        description = clean_text(value("description"))
        experience = clean_text(value("experience_range"))
        if experience:
            description += " Required experience: " + experience + ("" if re.search(r"years?|yrs?", experience, re.I) else " years") + "."
        skills = clean_text(value("skills"))
        if skills:
            description += " Reported skills: " + skills
        mode_text = clean_text(value("work_from_home_type")).lower()
        mode = "hybrid" if "hybrid" in mode_text else "remote" if value("is_remote") == True else "onsite" if "office" in mode_text else ""
        company = clean_text(value("company"))
        mncs = {"tcs", "tata consultancy services", "wipro", "infosys", "cognizant", "hcltech", "tech mahindra", "accenture", "ibm", "capgemini", "ltimindtree"}
        jobs.append(Job(
            source=source["name"], source_kind="jobspy", external_id=str(value("id") or value("job_url") or ""),
            title=clean_text(value("title")), company=company,
            location=normalize_india_location(clean_text(value("location"))), description=description,
            apply_url=clean_text(value("job_url_direct") or value("job_url")), work_mode=mode,
            posted_at=str(value("date_posted") or "") or None, salary_text=salary,
            company_type="mnc" if company.lower() in mncs else "unknown", company_size="unknown",
        ))
    return jobs

CONNECTORS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby, "smartrecruiters": fetch_smartrecruiters, "career_pages": fetch_career_pages, "openroles": fetch_openroles, "jobspy": fetch_jobspy}


def fetch_official(source):
    from engine.official_pages import fetch_accenture_pages, fetch_qualcomm_positions, fetch_structured_watchlist
    return {'accenture_pages': fetch_accenture_pages, 'qualcomm_positions': fetch_qualcomm_positions, 'official_jsonld': fetch_structured_watchlist, 'official_role_pages': fetch_structured_watchlist}[source['kind']](source)


CONNECTORS.update(accenture_pages=fetch_official, qualcomm_positions=fetch_official, official_jsonld=fetch_official, official_role_pages=fetch_official)


def fetch_embedded_official(source):
    from engine.embedded_jobs import fetch_embedded_jobs
    return fetch_embedded_jobs(source)


CONNECTORS['official_embedded_jobs'] = fetch_embedded_official


def fetch_native_catalogue(source):
    from engine.employer_catalogue import fetch_employer_catalogue
    return fetch_employer_catalogue(source)


CONNECTORS['employer_catalogue'] = fetch_native_catalogue


def fetch_career_agent(source):
    from engine.upstream_catalogue import fetch_upstream_provider
    return fetch_upstream_provider(source)


CONNECTORS['career_agent_provider'] = fetch_career_agent
