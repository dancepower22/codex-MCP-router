import asyncio
import os
import sys
import tomllib
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult

names = sys.argv[1:]
if not names:
    raise SystemExit('Usage: python router.py SERVER [SERVER ...]')
Server = Literal[*names]
home = Path(os.getenv('CODEX_HOME') or Path.home() / '.codex')
servers = tomllib.loads((home / 'config.toml').read_text())['mcp_servers']
workers = {}


def reason(error):
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return f'{type(error).__name__}: {error}'


class Worker:
    def __init__(self, name):
        self.config = servers[name]
        self.ready = asyncio.get_running_loop().create_future()
        self.stop = asyncio.Event()
        self.task = asyncio.create_task(self.run())

    async def run(self):
        try:
            config = self.config
            if config.get('enabled') is False or any(key in config for key in ('tools', 'enabled_tools', 'disabled_tools')):
                raise ValueError('Disabled or custom tool policy: use native MCP')
            env = {key: os.environ[key] for key in ('WSL_INTEROP', 'WSL_DISTRO_NAME', 'WSLENV') if key in os.environ}
            env.update(config.get('env', {}))
            params = StdioServerParameters(command=config['command'], args=config.get('args', []),
                                           env=env, cwd=config.get('cwd'))
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                async with asyncio.timeout(config.get('startup_timeout_sec', 60)):
                    await client.initialize()
                    tools = {}
                    cursor = None
                    while True:
                        page = await client.list_tools(cursor=cursor)
                        tools.update((tool.name, tool) for tool in page.tools)
                        cursor = page.nextCursor
                        if not cursor:
                            break
                self.ready.set_result((client, tools))
                await self.stop.wait()
        except Exception as error:
            if not self.ready.done():
                self.ready.set_exception(RuntimeError(reason(error)))


async def connect(server):
    if server not in workers or workers[server].task.done():
        workers[server] = Worker(server)
    return await asyncio.shield(workers[server].ready)


@asynccontextmanager
async def lifespan(app):
    try:
        yield {}
    finally:
        for worker in workers.values():
            worker.stop.set()
            if not worker.ready.done():
                worker.task.cancel()
        await asyncio.gather(*(worker.task for worker in workers.values()), return_exceptions=True)


app = FastMCP('codex-MCP-router', lifespan=lifespan, log_level='WARNING')


@app.tool(structured_output=False)
async def search_tools(server: Server, query: str = '', offset: int = 0):
    """Find tools by English keywords, 12 per page. Connect only to the named server."""
    _, tools = await connect(server)
    words = query.lower().replace('_', ' ').split()
    matches = []
    for tool in tools.values():
        description = ' '.join((tool.description or '').split())
        if all(word in (tool.name + ' ' + description).lower() for word in words):
            matches.append(f'{tool.name}: {description[:95]}')
    return f'{len(matches)} matches\n' + '\n'.join(matches[offset:offset + 12])


@app.tool(structured_output=False)
async def describe_tool(server: Server, name: str):
    """Read one tool's instructions and input schema before calling it."""
    _, tools = await connect(server)
    return tools[name].model_dump_json(exclude_none=True, by_alias=True)


@app.tool(structured_output=False)
async def call_tool(server: Server, name: str, arguments: dict) -> CallToolResult:
    """Invoke one described tool. Follow its approval requirements. Never retry uncertain writes."""
    client, tools = await connect(server)
    if name not in tools:
        raise ValueError('Unknown tool')
    async with asyncio.timeout(servers[server].get('tool_timeout_sec', 3060)):
        return await client.call_tool(name, arguments)


@app.tool(structured_output=False)
async def resource(server: Server, uri: str = '', cursor: str = ''):
    """Read an MCP resource URI; omit uri to list resources."""
    client, _ = await connect(server)
    result = await client.read_resource(uri) if uri else await client.list_resources(cursor=cursor or None)
    return result.model_dump_json(exclude_none=True, by_alias=True)


if __name__ == '__main__':
    app.run()
