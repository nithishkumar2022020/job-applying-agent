"""Bounded, metadata-only AI mapping endpoint; no execution or submission API."""
import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, ValidationError

from engine.agent_assistant import ALLOWED_KEYS, AgentUnavailable


class FieldMetadata(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: StrictStr = Field(min_length=1, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    label: StrictStr = Field(default='', max_length=500)
    context: StrictStr = Field(default='', max_length=500)
    name: StrictStr = Field(default='', max_length=240)
    autocomplete: StrictStr = Field(default='', max_length=100)
    type: StrictStr = Field(default='', max_length=30)
    placeholder: StrictStr = Field(default='', max_length=500)


class MappingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    approved: StrictBool
    fields: list[FieldMetadata] = Field(min_length=1, max_length=30)
    available_keys: list[StrictStr] = Field(min_length=1, max_length=30)


def agent_router(agent_factory, log_factory):
    router = APIRouter(prefix='/api/agent')

    @router.get('/status')
    async def status():
        return agent_factory().status()

    @router.post('/field-matches')
    async def field_matches(request: Request):
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 24000:
                raise HTTPException(413, 'Field metadata request too large. No profile values or page bodies are accepted.')
        try:
            payload = MappingRequest.model_validate(json.loads(body))
            if len({field.id for field in payload.fields}) != len(payload.fields) or not set(payload.available_keys) <= ALLOWED_KEYS:
                raise ValueError
        except (ValueError, ValidationError, TypeError):
            raise HTTPException(422, 'Invalid field metadata. Use unique field IDs, supported profile key names and no extra data.') from None
        if not payload.approved:
            raise HTTPException(409, 'Explicit approval to share these field labels with the configured AI provider is required.')
        agent = agent_factory()
        try:
            result = await asyncio.to_thread(agent.classify, [field.model_dump() for field in payload.fields], payload.available_keys)
        except AgentUnavailable as error:
            log_factory().write('AI field-matching unavailable: ' + str(error) + ' Field metadata, candidate values and raw provider errors omitted.', 'warning', 'assistant')
            return dict(status='unavailable', suggestions=[], message=str(error))
        log_factory().write('AI field-matching review request: ' + result['status'] + '; no browser actions or submissions',
                            category='assistant', details=dict(count=len(result['suggestions'])))
        return result

    return router
