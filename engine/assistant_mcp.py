"""Opt-in local MCP bridges. Remote accounts and credentials are not inherited."""
import asyncio
import hashlib
import importlib.util
import importlib.metadata
import json
import re
import uuid
from urllib.parse import urlsplit

import httpx


def endpoint(value):
    if not isinstance(value, str) or len(value) > 500:
        raise ValueError('Invalid MCP endpoint')
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', '::1') and parsed.port
                 and parsed.port != 8011 and re.fullmatch(r'/(?:[A-Za-z0-9_-]+/)*mcp/?',parsed.path) and not parsed.username
                 and not parsed.password and not parsed.query and not parsed.fragment)
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('This adapter currently requires an explicitly opted-in numeric loopback HTTP endpoint with a port. Remote/OAuth and stdio connections are not enabled.')
    return value


def digest(tool):
    return hashlib.sha256(json.dumps(tool, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_schema(schema):
    if not isinstance(schema, dict) or len(json.dumps(schema,allow_nan=False)) > 16000:
        raise ValueError('MCP tool schema is missing or exceeds 16 KB')
    def visit(value, depth=0):
        if depth > 30:
            raise ValueError('MCP schema nesting exceeds the supported limit')
        if isinstance(value, dict):
            if '$ref' in value and (not isinstance(value['$ref'], str) or not value['$ref'].startswith('#')):
                raise ValueError('External JSON schema references are not fetched')
            for child in value.values():
                visit(child, depth+1)
        elif isinstance(value, list):
            for child in value:
                visit(child, depth+1)
    visit(schema)
    if importlib.util.find_spec('jsonschema'):
        from jsonschema import Draft202012Validator
        from jsonschema.exceptions import SchemaError
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError:
            raise ValueError('MCP tool input schema is invalid') from None


def local_transport(url, http=httpx):
    target = http.URL(endpoint(url))
    class BoundedStream(http.AsyncByteStream):
        def __init__(self, stream):
            self.stream = stream

        async def __aiter__(self):
            received = 0
            async for chunk in self.stream:
                received += len(chunk)
                if received > 262144:
                    raise ValueError('MCP transport response exceeded 256 KB')
                yield chunk

        async def aclose(self):
            await self.stream.aclose()

    class LocalTransport(http.AsyncBaseTransport):
        def __init__(self):
            self.transport = http.AsyncHTTPTransport(retries=0)

        async def handle_async_request(self, request):
            if (request.url.scheme, request.url.host, request.url.port, request.url.path) != (target.scheme, target.host, target.port, target.path):
                raise ValueError('MCP transport attempted an unapproved destination')
            response = await self.transport.handle_async_request(request)
            if response.headers.get('content-encoding','identity').lower() not in ('identity',''):
                await response.aclose()
                raise ValueError('Compressed MCP responses are not accepted by this bounded transport')
            response.stream = BoundedStream(response.stream)
            return response

        async def aclose(self):
            await self.transport.aclose()
    return LocalTransport()


class SDKAdapter:
    @staticmethod
    def available():
        try:
            return importlib.util.find_spec('mcp') is not None and importlib.metadata.version('mcp').split('.')[0]=='2'
        except importlib.metadata.PackageNotFoundError:
            return False

    async def request(self, url, tool=None, arguments=None, expected=None, authorised=None):
        if not self.available():
            raise ValueError('Optional MCP client is not installed. Install requirements-mcp.txt locally; no connection was made.')
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
        import httpx2
        async with asyncio.timeout(12):
            async with httpx2.AsyncClient(transport=local_transport(url,httpx2), trust_env=False, follow_redirects=False,
                                         timeout=httpx2.Timeout(8, connect=3),headers={'Accept-Encoding':'identity'}) as client:
                async with streamable_http_client(url, http_client=client) as streams:
                    if len(streams) != 2:
                        raise ValueError('Unsupported MCP SDK version; this adapter requires the v2 client')
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        listed = await session.list_tools()
                        data = listed.model_dump(mode='json', by_alias=True)
                        tools = data.get('tools', [])
                        if tool is None:
                            return dict(tools=tools[:50], complete=not data.get('nextCursor') and len(tools)<=50)
                        actual = next((item for item in tools if item.get('name') == tool), None)
                        if actual is None or digest(actual) != expected:
                            raise ValueError('MCP tool definition changed; inspect and approve it again before calling')
                        if authorised is not None:
                            authorised()
                        result = await session.call_tool(tool, arguments or {})
                        raw = result.model_dump(mode='json', by_alias=True)
                        content = [dict(type='text', text=item['text'][:16000]) for item in raw.get('content', []) if item.get('type')=='text' and isinstance(item.get('text'),str)]
                        return dict(is_error=bool(raw.get('isError')), content=content[:10],
                                    omitted_nontext=any(item.get('type')!='text' for item in raw.get('content', [])),
                                    untrusted_tool_output=True)


class MCPRegistry:
    def __init__(self, store, adapter=None):
        self.store, self.adapter = store, adapter or SDKAdapter()
        with store.connect() as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS assistant_mcp_connectors (id TEXT PRIMARY KEY, data TEXT NOT NULL)')

    def listing(self):
        with self.store.connect() as connection:
            rows = connection.execute('SELECT data FROM assistant_mcp_connectors').fetchall()
        return dict(connectors=[json.loads(row[0]) for row in rows], sdk_available=self.adapter.available(),
                    supported_transport='opt_in_loopback_streamable_http', remote_accounts_inherited=False)

    def get(self, identifier):
        with self.store.connect() as connection:
            row = connection.execute('SELECT data FROM assistant_mcp_connectors WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise ValueError('Unknown MCP connection')
        return json.loads(row[0])

    def save(self, value):
        with self.store.connect() as connection:
            connection.execute('INSERT OR REPLACE INTO assistant_mcp_connectors VALUES (?,?)',(value['id'],json.dumps(value)))
        return value

    def configure(self, name, url, opt_in):
        if opt_in is not True or not isinstance(name, str) or not 1<=len(name.strip())<=80:
            raise ValueError('An explicit connection opt-in and a short name are required')
        value = dict(id=uuid.uuid4().hex, name=name.strip(), url=endpoint(url), enabled=True,
                     tools=[], allowed={}, revision=1, discovery_complete=False)
        return self.save(value)

    async def inspect(self, identifier):
        value = self.get(identifier)
        if not value['enabled']:
            raise ValueError('This MCP connection is disabled')
        discovered = await self.adapter.request(value['url'])
        tools = discovered['tools']
        if len(tools)>50 or len({item.get('name') for item in tools})!=len(tools):
            raise ValueError('MCP server returned an unsupported or ambiguous tool catalogue')
        for item in tools:
            if not isinstance(item.get('name'), str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',item['name']):
                raise ValueError('Invalid MCP tool name')
            validate_schema(item.get('inputSchema'))
            if len(json.dumps(item))>20000:
                raise ValueError('MCP tool definition is too large')
        current = self.get(identifier)
        if current['revision'] != value['revision'] or not current['enabled']:
            raise ValueError('Connection changed during discovery; no tool permissions were expanded')
        value.update(tools=tools, discovery_complete=discovered['complete'], revision=value['revision']+1)
        return self.save(value)

    def permissions(self, identifier, names, enabled):
        value = self.get(identifier)
        if type(enabled) is not bool or not isinstance(names,list) or any(not isinstance(name,str) for name in names) or len(names)>50:
            raise ValueError('Explicit connection and tool permissions are required')
        tools = {item['name']:item for item in value['tools']}
        if not set(names)<=set(tools):
            raise ValueError('Only discovered tools can be authorised')
        value.update(enabled=enabled, allowed={name:digest(tools[name]) for name in names},revision=value['revision']+1)
        return self.save(value)

    def preview(self, identifier, name, arguments):
        value = self.get(identifier)
        tool = next((item for item in value['tools'] if item['name']==name),None)
        if not value['enabled'] or tool is None or value['allowed'].get(name)!=digest(tool):
            raise ValueError('MCP tool is not currently approved; inspect the connection and allow this exact tool definition first')
        if not isinstance(arguments,dict) or len(json.dumps(arguments,allow_nan=False))>8000:
            raise ValueError('MCP arguments must be a JSON object of at most 8 KB')
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            raise ValueError('Optional JSON-schema validation dependency is missing; no tool was called') from None
        if not Draft202012Validator(tool['inputSchema']).is_valid(arguments):
            raise ValueError('MCP arguments do not match the approved input schema')
        return dict(action='mcp_call', connector_id=identifier, connector_name=value['name'], tool=name,
                    arguments=arguments, connector_revision=value['revision'], definition_hash=digest(tool))

    async def call(self, action):
        def authorised():
            current = self.preview(action['connector_id'],action['tool'],action['arguments'])
            if current['connector_revision']!=action['connector_revision'] or current['definition_hash']!=action['definition_hash']:
                raise ValueError('MCP permissions or tool definition changed after preview; no call made')
        authorised()
        value = self.get(action['connector_id'])
        return await self.adapter.request(value['url'],action['tool'],action['arguments'],action['definition_hash'],authorised)
