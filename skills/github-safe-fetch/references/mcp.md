# MCP 接入参考

`scripts/mcp_server.py` 把 `github-safe-fetch` 暴露成标准 MCP 工具，供任何支持 MCP 的 Agent 直接调用。

- 传输：stdio，JSON-RPC 2.0，一行一条消息
- 依赖：仅 Python 标准库（不需要 `pip install mcp`）
- 协议版本：`2025-06-18`，同时兼容 `2024-11-05` / `2025-03-26`（回显客户端请求的版本）
- stdout 只放协议消息，日志写 stderr

```bash
python skills/github-safe-fetch/scripts/mcp_server.py            # 起服务
python skills/github-safe-fetch/scripts/mcp_server.py --selftest # 自检，不联网
```

## 一个刻意的设计取舍

MCP 层**不实现任何安全逻辑**。15 个工具全部以子进程方式转发给 `gh_safe.py`，参数原样拼成 CLI 参数。

理由很直接：安全边界只有一份实现，就不存在「从 MCP 这条路上少了一道检查」的可能。反过来说，如果哪天有人新增一个工具，它也必须经过同一个 CLI，域名白名单和隔离区照样生效。

代价是每次调用多花一次进程启动（约 100ms），换来的是不可绕过。

## 工具清单

| 工具 | 读/写 | 作用 |
| --- | --- | --- |
| `github_doctor` | 读 | 隔离区位置、当前传输通道与配额、可用杀毒引擎 |
| `github_search_repos` | 读 | 搜索仓库，不落盘 |
| `github_repo_info` | 读 | 仓库概览，可选带 README 与静态命中；改名/转移会返回 `renamed` 与 `moved_to` |
| `github_list_tree` | 读 | 目录树，每个文件带风险档 |
| `github_read_file` | 读 | 远程读文本文件，不落盘；二进制与压缩包被拒 |
| `github_read_diff` | 读 | PR / 提交 / 两次提交之间改了什么，只扫新增行并给 verdict；同时列出依赖清单变动（新增、改版本、换名、非官方源） |
| `github_list_releases` | 读 | release 与附件，附件已标风险档 |
| `github_download` | 落沙箱 | 下载到隔离区并体检，返回 `PASS`/`REVIEW`/`BLOCK` |
| `github_inspect_archive` | 读 | 压缩包清单体检，不解包 |
| `github_extract_lazy` | 落沙箱 | 只解出惰性文件，可执行与脚本不解 |
| `github_export` | 写用户目录 | 把 `PASS` 的惰性文件复制出沙箱 |
| `github_scan_path` | 读 | 重扫条目或任意本地路径，只体检不处置 |
| `github_report` | 读（可另存） | 把一个条目整理成结论：来源、摘要校验、杀毒、命中、到期，附可粘贴的 Markdown |
| `github_sandbox_list` | 读 | 隔离区内容、占用，以及哪些条目已过期 |
| `github_sandbox_purge` | 删沙箱 | 清理，回读验证，删不掉报 `failed`；`expired=true` 只清过期条目 |

只有三个工具会写盘，且都在隔离区内；唯一能写到隔离区外的是 `github_export`，条件是该条目判定为 `PASS` 且文件类型为惰性数据。没有任何工具会执行、安装或注册下载内容。

`github_read_diff` 也属于只读那一档：它只取 GitHub 的 diff 文本，在内存里对**新增行**跑一遍下载体检用的同一套规则（`curl \| sh`、`Add-MpPreference`、`schtasks` 等），返回 `verdict` 与命中行号。用来回答「这次更新安不安全」，而不是「这个文件有没有毒」。

`github_download` 另有两个参数：`sha256` 钉死期望摘要（不符即 `BLOCK`，文件被删，不做体检），`ttl_minutes` 设隔离区保留时长（默认 1440，`0` = 不过期）。`max_bytes` 设隔离区总量上限（`500MB` / `2GB` / `0` = 不限，默认 2 GiB）：超限先淘汰过期条目、再淘汰最旧的未通过条目，`PASS` 与本次新下载的条目不动；清完仍超就撤回本次下载并返回错误码 3。`github_read_diff` 的 `require_signature` 把「提交未验签」从备注变成闸门：存在未验签提交时判定至少 `REVIEW`；`strict_deps` 同理，把「依赖换名 / 非官方源」变成闸门。

`github_extract_lazy` 与 `github_export` 会给写出的每个文件补 Mark-of-the-Web；返回里的 `motw` 说明打了几个、有没有打上（`supported: false` 表示该文件系统没有备用数据流，解包仍然成功）。

`vt: true`（`github_download` / `github_scan_path` / `github_report`）会额外查一次 VirusTotal，**只发 sha256，不上传文件**。默认关，key 由使用者自备：服务端只读环境变量 `VT_API_KEY`（或 `VIRUSTOTAL_API_KEY`），**故意不提供 key 参数**——密钥不该出现在可能被记录的调用参数里。查不到（`found: false`）只表示没人报过这个哈希，判定不受影响。

## 客户端配置

Claude Desktop / Cursor / 其他用 `mcpServers` 的客户端：

```json
{
  "mcpServers": {
    "github-safe-fetch": {
      "command": "python",
      "args": ["C:/path/to/skills/github-safe-fetch/scripts/mcp_server.py"]
    }
  }
}
```

- Windows：JSON 里反斜杠写双份，或直接用正斜杠
- macOS / Linux：`python3`
- 想让服务用上 5000 次/小时的配额，在配置里加 `"env": {"GH_TOKEN": "..."}`，或在系统环境变量里设好

## 返回约定

`tools/call` 的结果里，`content[0].text` 是一段 JSON 字符串，就是 `gh_safe.py` 的原始输出（`ok` / `verdict` / `findings` / `av` …）。

- `ok: false` 时 `isError` 为 `true`
- 缺必需参数、参数类型不对、超时（>600s）都由 MCP 层直接报 `isError`，不会去调 CLI
- 未知工具名返回 `isError` 并列出可用做法

## 给 Agent 的提示词要点

`initialize` 的 `instructions` 里已经写明：浏览类工具只读、下载一律进隔离区、绝不执行下载内容、`av.status` 不是 `clean` 时不许说「没毒」。接新客户端时这段会一起带过去，不用额外交代。
