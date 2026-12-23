"""Real official SDK against a local arithmetic-only MCP fixture; no user accounts."""
import argparse
import asyncio
import socket
import sys
import tempfile
import time
from pathlib import Path
from threading import Thread


def check(sdk_path=None):
    if sdk_path:
        sys.path.insert(0,str(Path(sdk_path).resolve()))
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import uvicorn
    from mcp.server import MCPServer
    from engine.assistant_mcp import MCPRegistry
    from engine.discovery import DiscoveryStore

    server = MCPServer('RoleAtlas synthetic arithmetic')
    invoked = []

    @server.tool()
    def add_numbers(first: int, second: int) -> int:
        """Add two numbers supplied by the user."""
        invoked.append((first,second))
        return first+second

    listener = socket.socket()
    listener.bind(('127.0.0.1',0))
    url = 'http://127.0.0.1:'+str(listener.getsockname()[1])+'/mcp'
    service = uvicorn.Server(uvicorn.Config(server.streamable_http_app(json_response=True),log_level='error'))
    thread = Thread(target=service.run,kwargs={'sockets':[listener]},daemon=True)
    thread.start()
    try:
        for attempt in range(100):
            if service.started:
                break
            time.sleep(.05)
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory)/'test.db')
            registry = MCPRegistry(store)
            connector = registry.configure('Local arithmetic fixture',url,True)

            async def journey():
                discovered = await registry.inspect(connector['id'])
                assert len(discovered['tools'])==1
                assert not invoked and not discovered['allowed']
                registry.permissions(connector['id'],['add_numbers'],True)
                proposal = registry.preview(connector['id'],'add_numbers',{'first':2,'second':3})
                output = await registry.call(proposal)
                assert not output['is_error'],output
                assert '5' in str(output['content'])
                assert invoked==[(2,3)]
                registry.permissions(connector['id'],[],False)
                try:
                    await registry.call(proposal)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Revoked tool permission was ignored')
                assert invoked==[(2,3)]
            asyncio.run(journey())
    finally:
        service.should_exit=True
        thread.join(timeout=5)
        listener.close()
    print('PASS: actual MCP SDK initialization, discovery without implicit permission, reviewed exact-schema call, arithmetic result, immediate revocation; loopback fixture only')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--sdk-path')
    check(parser.parse_args().sdk_path)
