"""Loopback-only standalone API and static UI; no mail provider integration."""

import json
import os
from pathlib import Path

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from api.outreach import create_outreach_router


PRODUCT_DIR = Path(__file__).resolve().parent


def create_app(base_dir=None, profile_loader=None, db_path=None, refinement_provider=None):
    base = Path(base_dir or os.environ.get("COLD_MAILER_BASE_DIR") or PRODUCT_DIR)

    def load_profile():
        if profile_loader is not None:
            return profile_loader()
        configured = os.environ.get("COLD_MAILER_PROFILE")
        local = Path(configured) if configured else base / "config/profile.yaml"
        path = local if local.exists() else PRODUCT_DIR / "config/profile.example.yaml"
        if configured and not local.exists():
            raise ValueError("Configured profile does not exist")
        return yaml.safe_load(path.read_text()) or {}

    app = FastAPI(title="Correspond · private outreach studio", version="1.0.0", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def private_workspace(request: Request, call_next):
        origin = request.headers.get("origin")
        same_origin = str(request.base_url).rstrip("/")
        if request.method not in ("GET", "HEAD", "OPTIONS") and (origin and origin != same_origin or request.headers.get("sec-fetch-site") == "cross-site"):
            return JSONResponse({"detail": {"code": "origin_not_allowed", "message": "Use this local workspace to make changes."}},
                                status_code=403, headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    app.include_router(create_outreach_router(base_dir=base, profile_loader=load_profile,
                                              refinement_provider=refinement_provider,
                                              db_path=db_path or os.environ.get("OUTREACH_DB_PATH") or base / "data/outreach.db"))

    @app.get("/api/health")
    async def health():
        return {"product": "Correspond", "status": "ok", "sending_enabled": False, "provider_status": "not_connected"}

    @app.get("/api/recruiting-sources")
    async def recruiting_sources():
        return json.loads((PRODUCT_DIR / "config/recruiting_sources.json").read_text())

    @app.get("/api/profile")
    async def profile():
        try:
            source = load_profile()
            if not isinstance(source, dict):
                raise ValueError("Profile must be an object")
            personal = source.get("personal") or {}
            experience = source.get("skills_and_experience") or {}
            education = source.get("education") or {}
            career = source.get("career_details") or {}
            if not all(isinstance(section, dict) for section in (personal, experience, education, career)):
                raise ValueError("Profile sections must be objects")
            return {"personal": {key: personal.get(key) for key in ("full_name", "email")},
                    "education": {key: education.get(key) for key in ("degree", "field_of_study", "graduation_year")},
                    "skills_and_experience": {key: experience.get(key) for key in ("full_time_months", "internship_months_minimum", "skills")},
                    "career_details": {key: career.get(key) for key in ("target_roles", "current_notice_period_days")}}
        except (OSError, ValueError, TypeError, yaml.YAMLError):
            return JSONResponse({"detail": {"code": "profile_unavailable", "message": "Check your local profile configuration."}}, status_code=503)

    app.mount("/", StaticFiles(directory=PRODUCT_DIR / "web", html=True), name="correspond")
    return app
