"""Local draft API used by the standalone Correspond product."""

import json
import os
from pathlib import Path
from typing import Literal

import yaml
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from engine.outreach import OutreachError, OutreachStore
from engine.refinement import RefinementService


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ContactCreate(Payload):
    email: str
    company: str
    address_type: Literal["corporate_recruiting", "consented_personal"] = "corporate_recruiting"
    contact_kind: Literal["recruiting", "team"] = "recruiting"
    source_type: Literal["published", "supplied"]
    source_url: str
    source_note: str = ""
    consent_note: str = ""
    permission_url: str = ""


class DraftCreate(Payload):
    contact_id: str
    role: str
    role_url: str = ""
    company: str | None = None


class DraftEdit(Payload):
    revision: int = Field(ge=1)
    subject: str | None = None
    body: str | None = None
    sender_email: str | None = None
    sender_name: str | None = None


class DraftDecision(Payload):
    revision: int = Field(ge=1)


class SuppressionCreate(Payload):
    email: str
    reason: str = "Unsubscribe / do not contact"


class RefinementRequest(DraftDecision):
    mode: Literal["local", "cloud"] = "local"
    facts_confirmed: bool
    share_facts: bool = False


class ReviewDecision(DraftDecision):
    action: Literal["apply", "discard"]


def api_error(error):
    return HTTPException(status_code=error.status_code, detail={"code": error.code, "message": error.message},
                         headers={"Cache-Control": "no-store"})


async def payload(request, model):
    try:
        if int(request.headers.get("content-length", "0")) > 100000:
            raise HTTPException(413, detail={"code": "request_too_large", "message": "Keep draft requests under 100 KB."})
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 100000:
                raise HTTPException(413, detail={"code": "request_too_large", "message": "Keep draft requests under 100 KB."})
        return model.model_validate(json.loads(data))
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
        if isinstance(error, ValidationError):
            fields = [{"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]} for item in error.errors()]
            raise HTTPException(422, detail={"code": "invalid_request", "message": "Check the request fields.", "fields": fields}) from None
        raise HTTPException(422, detail={"code": "invalid_json", "message": "Supply a valid JSON object."}) from None


def create_outreach_router(base_dir=None, profile_loader=None, db_path=None,
                           default_sender_email="", refinement_provider=None):
    base = Path(base_dir or os.environ.get("OUTREACH_BASE_DIR") or Path(__file__).resolve().parent.parent)
    store = OutreachStore(db_path or os.environ.get("OUTREACH_DB_PATH") or base / "data/outreach.db")
    refinement = RefinementService(store, refinement_provider)
    router = APIRouter(prefix="/api/outreach", tags=["Local outreach drafts"])

    def load_profile():
        try:
            if profile_loader is not None:
                profile = profile_loader()
            else:
                path = base / "config/profile.yaml"
                profile = yaml.safe_load(path.read_text()) if path.exists() else {}
            if not isinstance(profile, dict):
                raise ValueError("Profile must be an object")
            personal = profile.get("personal") or {}
            if not isinstance(personal, dict):
                raise ValueError("Personal profile must be an object")
            profile = {**profile, "personal": {**personal, "email": personal.get("email") or default_sender_email}}
            return profile
        except (OSError, ValueError, TypeError, yaml.YAMLError):
            raise OutreachError("profile_unavailable", "The local profile could not be loaded. Check its configuration before drafting.", 503) from None

    async def call(function, *args, **kwargs):
        try:
            result = await run_in_threadpool(function, *args, **kwargs)
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except OutreachError as error:
            raise api_error(error) from None

    @router.get("/stats")
    async def stats():
        return await call(lambda: store.stats(load_profile()["personal"]["email"]))

    @router.get("/contacts")
    async def contacts():
        return await call(lambda: {"contacts": store.list_contacts()})

    @router.get("/refinement")
    async def refinement_status():
        return await call(refinement.provider.status)

    @router.get("/reviews")
    async def reviews():
        return await call(lambda: {"reviews": store.list_reviews()})

    @router.post("/reviews/{review_id}/decide")
    async def decide_review(review_id: str, request: Request):
        data = await payload(request, ReviewDecision)
        return await call(store.decide_review, review_id, **data.model_dump())

    @router.post("/drafts/{draft_id}/refine")
    async def refine_draft(draft_id: str, request: Request):
        data = await payload(request, RefinementRequest)
        return await call(refinement.request, draft_id, **data.model_dump())

    @router.post("/contacts", status_code=201)
    async def create_contact(request: Request):
        data = await payload(request, ContactCreate)
        response = await call(store.create_contact, **data.model_dump())
        response.status_code = 201
        return response

    @router.get("/drafts")
    async def drafts(status: str | None = None):
        return await call(lambda: {"drafts": store.list_drafts(status)})

    @router.post("/drafts", status_code=201)
    async def create_draft(request: Request):
        data = await payload(request, DraftCreate)
        def create():
            return store.create_draft(profile=load_profile(), **data.model_dump())
        response = await call(create)
        response.status_code = 201
        return response

    @router.get("/drafts/{draft_id}")
    async def preview_draft(draft_id: str):
        return await call(store.get_draft, draft_id)

    @router.post("/drafts/{draft_id}/update")
    @router.patch("/drafts/{draft_id}")
    async def update_draft(draft_id: str, request: Request):
        data = await payload(request, DraftEdit)
        changes = data.model_dump(exclude_unset=True)
        return await call(store.update_draft, draft_id, **changes)

    @router.post("/drafts/{draft_id}/approve")
    async def approve_draft(draft_id: str, request: Request):
        data = await payload(request, DraftDecision)
        return await call(store.approve_draft, draft_id, data.revision)

    @router.post("/drafts/{draft_id}/reject")
    async def reject_draft(draft_id: str, request: Request):
        data = await payload(request, DraftDecision)
        return await call(store.reject_draft, draft_id, data.revision)

    @router.get("/suppressions")
    async def suppressions():
        return await call(lambda: {"suppressions": store.list_suppressions()})

    @router.post("/suppress")
    async def suppress(request: Request):
        data = await payload(request, SuppressionCreate)
        return await call(store.suppress, **data.model_dump())

    @router.get("/drafts/{draft_id}/eml")
    async def download_eml(draft_id: str):
        try:
            content = await run_in_threadpool(store.export_eml, draft_id)
        except OutreachError as error:
            raise api_error(error) from None
        return Response(content, media_type="message/rfc822", headers={
            "Content-Disposition": f'attachment; filename="outreach-{draft_id}.eml"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        })

    return router
