# VS Code / Copilot

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

VS Code 的 MCP 配置**格式换过一次**，网上大半教程还是旧的。认这里：

| 格式 | 文件 | 状态 |
| --- | --- | --- |
| 便携 `mcpServers`（本目录用的） | 仓库根 `.mcp.json`，或 `~/.copilot/mcp-config.json` | 当前推荐 |
| 旧 `servers` + `type: "stdio"` | `.vscode/mcp.json` | 已废弃，编辑器托管仍会读，2027-02 起不保证 |

所以：**`.mcp.json` 放仓库根，会被 Copilot Agent 直接当项目级配置认**；`.vscode/mcp.json` 只在"VS Code 自己托管启动服务器"时才用得上。

## 装

```bash
python integrations/install.py --target copilot-vscode
# 写 .mcp.json + .github/copilot-instructions.md
```

## 一点提醒

- `type` 字段在便携格式里是 `"stdio"`，写了更保险，有些版本没有它就不认
- 别把两套格式同时放（`.mcp.json` 里用 `mcpServers`、`.vscode/mcp.json` 里用 `servers`），两处的服务器同名会互相抢，表现为"有时能连有时不能"
- 仓库里已有 `.mcp.json` 的话，安装器会拒绝覆盖，得自己把 `mcpServers` 那一项并进去
- 这份 `copilot-instructions.md` 会进每一次 Copilot Chat 的上下文，所以写得短——长指令反而会被稀释

## 验

Copilot Chat 的 Agent 模式里，工具列表应能看到 `github-safe-fetch` 下面的 `read` / `tree` / `scan` 等。让它"读一下某仓库的 package.json"，看它走的是工具还是网页搜索。
