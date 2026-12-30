"""Replaceable, grounded public search. No resumes or profile values are sent."""
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from engine.job_identity import canonical_url
from engine.research_workspace import _url

PRICING_URL = 'https://ai.google.dev/gemini-api/docs/pricing'
FREE_SEARCH_MODELS = {
    'gemini-2.5-flash-lite': '2029-12-31T00:00:00+00:00',
    'gemini-2.5-flash': '2029-12-31T00:00:00+00:00',
}
DEFAULTS = dict(enabled=False, provider='gemini', model='', billing_disabled_confirmed=False)


class SearchUnavailable(ValueError):
    pass


class SearchQuotaExceeded(SearchUnavailable):
    pass


@dataclass
class SearchResponse:
    items: list
    citations: list
    queries: list
    suggestions: str = ''
    rejected: int = 0


class SearchProvider(Protocol):
    def search(self, query: str) -> SearchResponse: ...


def settings(store):
    stored = store.meta('research_settings') or {}
    return {key: stored.get(key, value) for key, value in DEFAULTS.items()}


def credential():
    inherited = os.environ.get('ROLEATLAS_AGENT_API_KEY', '') if os.environ.get('ROLEATLAS_AGENT_PROVIDER') == 'gemini' else ''
    return os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY') or inherited


def gate(config, clock=None):
    clock = clock or datetime.now(timezone.utc)
    reasons = []
    if config.get('enabled') is not True:
        reasons.append('Automated research is off; manual research and scheduled feeds remain available')
    if config.get('provider') != 'gemini':
        reasons.append('Only the Gemini search adapter is implemented')
    model = config.get('model', '')
    approved_until = FREE_SEARCH_MODELS.get(model)
    if not approved_until or clock >= datetime.fromisoformat(approved_until):
        reasons.append('Configured model has no current reviewed free-search eligibility; no model upgrade or paid fallback is allowed')
    if config.get('billing_disabled_confirmed') is not True:
        reasons.append('Project owner must confirm billing is disabled. This app cannot independently verify Google billing status')
    if not credential():
        reasons.append('Server-side Gemini credential is missing; existing field-matching credentials are not changed')
    return dict(ready=not reasons, reasons=reasons, pricing_url=PRICING_URL, reviewed_at='2026-11-30',
                eligibility_expires_at=approved_until, budget_inr=0, billing_verification='owner_attestation_not_provider_verified')


class CitationDestination(Exception):
    pass


class CitationRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        destination = _url(new_url)
        if urlsplit(destination).scheme != 'https':
            raise ValueError('Non-HTTPS citation destination')
        raise CitationDestination(destination)


def resolve_citation(url):
    url = _url(url)
    parsed = urlsplit(url)
    if parsed.hostname != 'vertexaisearch.cloud.google.com':
        return url
    if parsed.scheme != 'https' or parsed.port not in (None, 443) or not parsed.path.startswith('/grounding-api-redirect/'):
        raise ValueError('Unsupported citation redirect')
    try:
        opener = urllib.request.build_opener(CitationRedirect())
        with opener.open(urllib.request.Request(url, headers={'User-Agent': 'RoleAtlas/1.0'}), timeout=8):
            raise ValueError('Citation redirect has no verified destination')
    except CitationDestination as destination:
        return str(destination)


def grounded_response(data, resolver=resolve_citation):
    if not isinstance(data, dict):
        raise SearchUnavailable('Invalid provider response structure')
    candidates = data.get('candidates') or []
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise SearchUnavailable('Provider returned no usable search response')
    candidate = candidates[0]
    if candidate.get('finishReason') not in (None, 'STOP'):
        raise SearchUnavailable('Provider response was incomplete; no candidates imported')
    metadata = candidate.get('groundingMetadata') or {}
    if not isinstance(metadata, dict):
        raise SearchUnavailable('Invalid search metadata')
    queries = metadata.get('webSearchQueries') or []
    if not isinstance(queries, list) or not queries or not all(isinstance(query, str) and len(query) <= 2000 for query in queries):
        raise SearchUnavailable('No executed-search metadata; generated answers are not search results')
    citations = []
    chunks = metadata.get('groundingChunks') or []
    if not isinstance(chunks, list):
        raise SearchUnavailable('Invalid search citations')
    for chunk in chunks[:12]:
        web = chunk.get('web') if isinstance(chunk, dict) else None
        if not isinstance(web, dict):
            continue
        try:
            url = resolver(web.get('uri', ''))
            citations.append(dict(url=_url(url), title=str(web.get('title') or '')[:500]))
        except (ValueError, OSError, urllib.error.URLError):
            continue
    content = candidate.get('content')
    if not isinstance(content, dict) or not isinstance(content.get('parts'), list):
        raise SearchUnavailable('Invalid search candidate content')
    text = ''.join(part['text'] for part in content['parts'] if isinstance(part, dict) and isinstance(part.get('text'), str))
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
    try:
        result = json.loads(text)
        items = result['items']
        if not isinstance(items, list) or len(items) > 30:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise SearchUnavailable('Search response was not a bounded candidate list; no generated prose imported') from None
    supported = {item['url'] for item in citations}
    accepted, rejected = [], 0
    for item in items:
        try:
            if not isinstance(item, dict) or set(item) != {'title', 'company', 'url'}:
                raise ValueError
            if not all(isinstance(item[field], str) and 0 < len(item[field]) <= 500 for field in ('title', 'company')):
                raise ValueError
            url = _url(item['url'])
            if url not in supported:
                raise ValueError
            accepted.append(dict(title=item['title'], company=item['company'], url=url))
        except (ValueError, TypeError):
            rejected += 1
    entry = metadata.get('searchEntryPoint') or {}
    suggestions = str(entry.get('renderedContent') or '')[:30000] if isinstance(entry, dict) else ''
    return SearchResponse(accepted, citations, queries, suggestions, rejected)


class GeminiSearchProvider:
    def __init__(self, config, transport=None, resolver=resolve_citation):
        self.config, self.transport, self.resolver = config, transport, resolver

    def search(self, query):
        readiness = gate(self.config)
        if not readiness['ready']:
            raise SearchUnavailable('; '.join(readiness['reasons']))
        prompt = ('Search for actual India job requisitions, not general career pages. Prefer official company sites, then employer ATS boards; job platforms are secondary hints. '
                  'Return ONLY JSON {"items":[{"title":"exact listing title","company":"employer name","url":"exact cited listing URL"}]}, at most 10 items. '
                  'Every URL must be a search citation. Do not invent links, qualifications or descriptions. Empty items is valid. Search query: ' + query)
        try:
            with httpx.Client(timeout=45, transport=self.transport, follow_redirects=False) as client:
                response = client.post('https://generativelanguage.googleapis.com/v1beta/models/' + self.config['model'] + ':generateContent',
                                       headers={'x-goog-api-key': credential()},
                                       json=dict(contents=[dict(role='user', parts=[dict(text=prompt)])],
                                                 tools=[{'google_search': {}}], generationConfig=dict(temperature=0, maxOutputTokens=4096)))
            if response.status_code == 429:
                raise SearchQuotaExceeded('Provider quota exhausted; API research is stopped for today')
            if response.status_code != 200:
                raise SearchUnavailable('Provider HTTP ' + str(response.status_code) + '; no retry, model switch or paid fallback')
            if len(response.content) > 1000000:
                raise SearchUnavailable('Provider response exceeded the size limit')
            data = response.json()
            if not isinstance(data, dict):
                raise SearchUnavailable('Invalid provider response structure')
            if data.get('modelVersion') and not data['modelVersion'].startswith(self.config['model']):
                raise SearchUnavailable('Provider changed the configured model; results quarantined')
            return grounded_response(data, self.resolver)
        except (httpx.HTTPError, json.JSONDecodeError):
            raise SearchUnavailable('Provider network/response error; request counted and private error details omitted') from None
