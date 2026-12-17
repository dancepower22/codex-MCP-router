# codex-MCP-router

Lazy-load local MCP servers in Codex CLI. Expose four tools instead of sending every backend schema at startup. Independent project, not affiliated with OpenAI.

让 Codex 按需连接本地 MCP 服务。启动时只暴露四个工具，首次访问某个服务时才启动它并缓存工具目录。无需修改原有服务定义。

## Quick start · 快速使用

Python 3.11+ and Bash. Start with a trusted `stdio` server already configured in `~/.codex/config.toml` (or `$CODEX_HOME/config.toml`). Replace `my_server` below with its exact name.

需要 Python 3.11+ 和 Bash。先在 Codex 用户配置中准备好可信的本地 stdio 服务，把下面的 `my_server` 换成 `[mcp_servers.my_server]` 中的实际名称。

```bash
# Run from the cloned repository root / 在克隆后的项目根目录执行
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python check.py
export ROUTER_DIR="$PWD"
```

Run this in the same shell, from your usual working directory. These `-c` overrides apply to one invocation only. Use an absolute path without quotes or backslashes in its name.

在同一个终端切回日常工作目录后运行。以下参数仅影响本次启动；正常运行 `codex` 即可恢复原生连接。

```bash
codex -c 'mcp_servers.my_server.enabled=false' \
  -c "mcp_servers.router={command=\"$ROUTER_DIR/.venv/bin/python\",args=[\"$ROUTER_DIR/router.py\",\"my_server\"],startup_timeout_sec=30,tool_timeout_sec=3200}"
```

Specify at least one server name in `args`. Add one `enabled=false` override per server. Do **not** disable them in the file itself.

在 `args` 里至少指定一个服务名，并为每个服务增加一条临时禁用参数。不要直接在配置文件中禁用它们。

## Workflow · 使用流程

1. `search_tools(server, query, offset)` — search names and descriptions, 12 results per page. 按关键字检索。
2. `describe_tool(server, name)` — read instructions and input schema. 先确认参数、费用和授权要求。
3. `call_tool(server, name, arguments)` — invoke once. 不自动重试写入操作。
4. `resource(server, uri, cursor)` — list or read resources. 省略 URI 可列出资源。

Example prompt: “Use router to list tools on my_server. Describe the status tool without running it.”

示例提示词：“通过 router 查找 my_server 的状态查询工具，只看参数，不执行。”

## Limits · 限制

Only trusted local stdio servers. No HTTP/OAuth proxy, native per-tool approval forwarding, Roots or elicitation relay. The router reads the user TOML directly, not project/profile/CLI policy overrides. It refuses disabled servers and custom tool lists. Do not auto-approve the generic `call_tool`; keep policy-sensitive services native. Restart to refresh the catalog.

只接入可信的本地服务。路由器直接读取用户 TOML，不合并项目、配置档或命令行策略，不代传逐工具审批、Roots 或交互请求。不要给通用调用入口设置免确认。依赖这些机制或 HTTP/OAuth 的服务请保持原生连接。重启可刷新目录。

`check.py` uses an isolated temporary configuration and a mock server. It does not load your MCP configuration or start your services.

测试使用临时配置和模拟服务，不读取用户 MCP 配置，也不启动用户服务。

## License

MIT — see [LICENSE](LICENSE).
