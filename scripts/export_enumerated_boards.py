#!/usr/bin/env python3
"""Extract verified enumerated ATS boards into web/data/enumerated_ats_boards.json."""
from __future__ import annotations

import json
import re
import tarfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

SUPPORTED_PLATFORMS = (
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "workable",
    "recruitee",
    "workday",
)

WORKDAY_URL_RE = re.compile(
    r"^(?:workday:)?(?:https?://)?(?P<tenant>[a-z0-9][a-z0-9-]*)\.(?P<dc>wd\d{1,3})(?:\.myworkdayjobs\.com)?/(?:[a-z]{2}-[A-Za-z]{2}/)?(?P<site>[A-Za-z0-9][A-Za-z0-9_-]*)",
    re.I,
)
SLUG_CLEAN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


def extract_board_slug(platform: str, raw: dict) -> tuple[str | None, str | None]:
    slug_field = str(raw.get("slug") or "").strip()
    target_field = str(raw.get("target") or "").strip()
    candidates = [
        str(raw.get(k) or "").strip()
        for k in ("api", "api_url", "careers_url", "url", "target", "homepage")
        if raw.get(k)
    ]

    if platform == "workday":
        for text in ([target_field] if target_field else []) + candidates:
            m = WORKDAY_URL_RE.search(text)
            if m and m.group("site").lower() not in ("wday", "en-us"):
                tenant = m.group("tenant").lower()
                dc = m.group("dc").lower()
                site = m.group("site")
                return f"{tenant}.{dc}/{site}", f"https://{tenant}.{dc}.myworkdayjobs.com/{site}"
        return None, None

    if slug_field and SLUG_CLEAN_RE.fullmatch(slug_field):
        canonical_url = {
            "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{slug_field}/jobs",
            "lever": f"https://api.lever.co/v0/postings/{slug_field}",
            "ashby": f"https://jobs.ashbyhq.com/{slug_field}",
            "smartrecruiters": f"https://careers.smartrecruiters.com/{slug_field}",
            "workable": f"https://apply.workable.com/{slug_field}/",
            "recruitee": f"https://{slug_field}.recruitee.com",
        }.get(platform)
        return slug_field, canonical_url

    for raw_url in candidates:
        if raw_url.startswith(f"{platform}:"):
            token = raw_url.split(":", 1)[1].strip().strip("/")
            if platform == "recruitee" and token.startswith("https://"):
                raw_url = token
            elif SLUG_CLEAN_RE.fullmatch(token):
                return token, None
        try:
            parsed = urlsplit(raw_url)
        except ValueError:
            continue
        host = (parsed.hostname or "").lower()
        segs = [s for s in parsed.path.split("/") if s]

        if platform == "greenhouse":
            if host == "boards-api.greenhouse.io" and len(segs) >= 3 and segs[1] == "boards":
                s = segs[2]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs"
            if host in ("boards.greenhouse.io", "job-boards.greenhouse.io") and segs:
                s = segs[0]
                if s.lower() != "embed" and SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://job-boards.greenhouse.io/{s}"

        elif platform == "lever":
            if host == "api.lever.co" and len(segs) >= 3 and segs[1] == "postings":
                s = segs[2]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://jobs.lever.co/{s}"
            if host == "jobs.lever.co" and segs:
                s = segs[0]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://jobs.lever.co/{s}"

        elif platform == "ashby":
            if host == "jobs.ashbyhq.com" and segs:
                s = segs[0]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://jobs.ashbyhq.com/{s}"
            if host == "api.ashbyhq.com" and len(segs) >= 3 and segs[1] == "job-board":
                s = segs[2]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://jobs.ashbyhq.com/{s}"

        elif platform == "smartrecruiters":
            if host in ("careers.smartrecruiters.com", "jobs.smartrecruiters.com", "join.smartrecruiters.com") and segs:
                s = segs[0]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://careers.smartrecruiters.com/{s}"
            if host == "api.smartrecruiters.com" and len(segs) >= 3 and segs[1] == "companies":
                s = segs[2]
                if SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://careers.smartrecruiters.com/{s}"

        elif platform == "workable":
            if host == "apply.workable.com" and segs:
                s = segs[0]
                if s not in ("api", "j") and SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://apply.workable.com/{s}/"

        elif platform == "recruitee":
            if host.endswith(".recruitee.com"):
                s = host.removesuffix(".recruitee.com")
                if s and s != "www" and SLUG_CLEAN_RE.fullmatch(s):
                    return s, f"https://{s}.recruitee.com"

    return None, None


def build_enumerated_boards(base_dir: Path) -> dict:
    seen: dict[tuple[str, str], dict] = {}

    def register(
        company_name: str,
        platform: str,
        board_slug: str,
        country: str,
        tier: str,
        board_url: str | None = None,
        jobs_found: int | None = None,
        category: str | None = None,
    ) -> None:
        key = (platform, board_slug.lower())
        clean_company = (company_name or board_slug).strip()
        existing = seen.get(key)
        if existing:
            if existing["country"] == "Global" and country == "India":
                existing["country"] = "India"
            if jobs_found and (existing.get("jobsFound") or 0) < jobs_found:
                existing["jobsFound"] = jobs_found
            return
        entry: dict = {
            "id": f"{platform}:{board_slug}",
            "companyName": clean_company,
            "platform": platform,
            "boardSlug": board_slug,
            "country": country,
            "tier": tier,
        }
        if board_url:
            entry["boardUrl"] = board_url
        if jobs_found is not None:
            entry["jobsFound"] = int(jobs_found)
        if category:
            entry["category"] = category
        seen[key] = entry

    # 0. Curated Global & India AI / Developer Engineering Boards
    curated_ai_boards = [
        ("Anthropic", "greenhouse", "anthropic", "Global", "https://boards-api.greenhouse.io/v1/boards/anthropic/jobs"),
        ("OpenAI", "ashby", "openai", "Global", "https://jobs.ashbyhq.com/openai"),
        ("Cohere", "ashby", "cohere", "Global", "https://jobs.ashbyhq.com/cohere"),
        ("Perplexity", "ashby", "perplexity", "Global", "https://jobs.ashbyhq.com/perplexity"),
        ("Linear", "ashby", "linear", "Global", "https://jobs.ashbyhq.com/linear"),
        ("Mistral AI", "lever", "mistral", "Global", "https://jobs.lever.co/mistral"),
        ("Vercel", "greenhouse", "vercel", "Global", "https://boards-api.greenhouse.io/v1/boards/vercel/jobs"),
        ("Supabase", "ashby", "supabase", "Global", "https://jobs.ashbyhq.com/supabase"),
        ("Scale AI", "greenhouse", "scaleai", "Global", "https://boards-api.greenhouse.io/v1/boards/scaleai/jobs"),
        ("Together AI", "greenhouse", "togetherai", "Global", "https://boards-api.greenhouse.io/v1/boards/togetherai/jobs"),
        ("Fireworks AI", "greenhouse", "fireworksai", "Global", "https://boards-api.greenhouse.io/v1/boards/fireworksai/jobs"),
        ("Groq", "greenhouse", "groq", "Global", "https://boards-api.greenhouse.io/v1/boards/groq/jobs"),
        ("ElevenLabs", "ashby", "elevenlabs", "Global", "https://jobs.ashbyhq.com/elevenlabs"),
        ("LangChain", "ashby", "langchain", "Global", "https://jobs.ashbyhq.com/langchain"),
        ("Baseten", "ashby", "baseten", "Global", "https://jobs.ashbyhq.com/baseten"),
        ("Modal", "ashby", "modal", "Global", "https://jobs.ashbyhq.com/modal"),
        ("Deepgram", "ashby", "deepgram", "Global", "https://jobs.ashbyhq.com/deepgram"),
        ("Hugging Face", "workable", "huggingface", "Global", "https://apply.workable.com/huggingface/"),
        ("Cloudflare", "greenhouse", "cloudflare", "India", "https://boards-api.greenhouse.io/v1/boards/cloudflare/jobs"),
        ("Razorpay", "greenhouse", "razorpaysoftwareprivatelimited", "India", "https://boards-api.greenhouse.io/v1/boards/razorpaysoftwareprivatelimited/jobs"),
        ("Sarvam AI", "ashby", "sarvam", "India", "https://jobs.ashbyhq.com/sarvam"),
        ("Bolna AI", "ashby", "bolna", "India", "https://jobs.ashbyhq.com/bolna"),
    ]
    for cname, cplat, cslug, ccountry, curl in curated_ai_boards:
        register(
            company_name=cname,
            platform=cplat,
            board_slug=cslug,
            country=ccountry,
            tier="roleatlas_verified",
            board_url=curl,
            category="ai_developer",
        )

    # 1. Verified RoleAtlas discovery_sources.json (highest priority, India-verified)
    ds_path = base_dir / "config/discovery_sources.json"
    if ds_path.is_file():
        sources = json.loads(ds_path.read_text(encoding="utf-8")).get("sources", [])
        for src in sources:
            kind = str(src.get("kind") or "").lower()
            platform = kind
            if kind == "openroles":
                target = str(src.get("target") or "")
                prefix = target.split(":", 1)[0].lower()
                if prefix in SUPPORTED_PLATFORMS:
                    platform = prefix
                elif "myworkdayjobs.com" in target.lower():
                    platform = "workday"
            if platform not in SUPPORTED_PLATFORMS:
                continue
            slug, board_url = extract_board_slug(platform, src)
            if not slug:
                continue
            register(
                company_name=str(src.get("company") or src.get("name") or slug),
                platform=platform,
                board_slug=slug,
                country="India",
                tier="roleatlas_verified",
                board_url=board_url or src.get("homepage"),
                category=src.get("category"),
            )

    # 2. CareerAgent upstream tarball (providers.json = India curated; providers-enumerated.json = global verified)
    tar_path = base_dir / "third_party/career_agent/upstream-source.tar.gz"
    if tar_path.is_file():
        with tarfile.open(tar_path, "r:gz") as tf:
            names = tf.getnames()
            for filename, default_country, tier in (
                ("seeder/providers.json", "India", "curated_india"),
                ("seeder/providers-enumerated.json", "Global", "enumerated_verified"),
            ):
                matches = [n for n in names if n.endswith(filename)]
                if not matches:
                    continue
                entries = json.loads(tf.extractfile(matches[0]).read().decode("utf-8"))
                for item in entries:
                    platform = str(item.get("provider") or "").strip().lower()
                    if platform not in SUPPORTED_PLATFORMS:
                        continue
                    slug, board_url = extract_board_slug(platform, item)
                    if not slug:
                        continue
                    register(
                        company_name=str(item.get("company") or item.get("name") or slug),
                        platform=platform,
                        board_slug=slug,
                        country=str(item.get("country") or default_country),
                        tier=tier,
                        board_url=board_url,
                        jobs_found=item.get("jobs_found"),
                        category=item.get("domain"),
                    )

    tier_rank = {"roleatlas_verified": 0, "curated_india": 1, "enumerated_verified": 2}
    boards = sorted(
        seen.values(),
        key=lambda b: (
            tier_rank.get(b.get("tier", ""), 9),
            0 if b["country"] == "India" else 1,
            -(b.get("jobsFound") or 0),
            b["companyName"].lower(),
        ),
    )
    by_platform = dict(Counter(b["platform"] for b in boards))
    by_country = dict(Counter(b["country"] for b in boards))

    return {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "totalBoards": len(boards),
        "byPlatform": by_platform,
        "byCountry": by_country,
        "boards": boards,
    }


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    payload = build_enumerated_boards(base_dir)
    out_path = base_dir / "web/data/enumerated_ats_boards.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(out_path)
    print(f"Wrote {payload['totalBoards']} verified ATS boards to {out_path}")
    print("By platform:", payload["byPlatform"])
    print("By country:", payload["byCountry"])


if __name__ == "__main__":
    main()
