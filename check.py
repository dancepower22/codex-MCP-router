import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP


def serve():
    Path('started').touch()
    mock = FastMCP('demo', log_level='WARNING')

    @mock.tool()
    def echo(message: str) -> str:
        return message

    @mock.resource('demo://status')
    def status() -> str:
        return 'ready'

    mock.run()


async def check(directory):
    root = Path(directory)
    script = Path(__file__).resolve()
    config = ('[mcp_servers.demo]\n'
              f'command = {json.dumps(sys.executable)}\n'
              f'args = [{json.dumps(str(script))}, "--mock"]\n')
    (root / 'config.toml').write_text(config, encoding='utf-8')
    params = StdioServerParameters(command=sys.executable, cwd=root, env={'CODEX_HOME': directory},
                                   args=[str(script.with_name('router.py')), 'demo'])
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        assert len((await client.list_tools()).tools) == 4
        assert not (root / 'started').exists()

        async def run(method, **args):
            result = await client.call_tool(method, {'server': 'demo', **args})
            assert not result.isError, result.content
            return result.content[0].text

        assert 'echo' in await run('search_tools', query='echo')
        assert (root / 'started').exists()
        assert json.loads(await run('describe_tool', name='echo'))['name'] == 'echo'
        assert await run('call_tool', name='echo', arguments={'message': 'hello'}) == 'hello'
        assert 'ready' in await run('resource', uri='demo://status')
        print('Lazy startup and all four tools passed.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--mock']:
        serve()
    else:
        with TemporaryDirectory() as directory:
            asyncio.run(check(directory))
