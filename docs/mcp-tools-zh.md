---
layout: default
title: MCP 工具
---

# MCP 工具

[English](mcp-tools.md)

15 个工具，stdio JSON-RPC，只用标准库——不需要 `pip install mcp`。每个工具都以子进程方式转发给 `gh_safe.py`，所以安全边界仍只在一个文件里，第二个入口没法漂移。

返回约定：`content[0].text` 永远是 JSON。`{"ok": false, …}` 会变成 `isError: true`，多数客户端会把它显示成调用失败而不是数据——这是故意的，免得「拒绝」被当成「结果」。

## 只读（不在磁盘上留东西）

| 工具 | 参数 | 返回 |
| --- | --- | --- |
| `github_doctor` | — | 传输方式、令牌来源、剩余配额、杀软引擎 |
| `github_search_repos` | `query`、`limit` | 仓库列表 |
| `github_repo_info` | `repo`、`readme` | 元信息，可选 README；仓库改名/转移时返回 `renamed` 与 `moved_to` |
| `github_list_tree` | `repo`、`path`、`ref` | 目录列表 |
| `github_read_file` | `repo`、`path`、`ref` | 文件文本 |
| `github_read_diff` | `pr` \| `commit` \| `compare`、`require_signature`、`strict_deps` | 改动文件、新增行命中（带行号）、提交验签情况、依赖清单变动、判定 |
| `github_list_releases` | `repo` | release 与附件大小、地址 |

`github_read_diff` 三个参数只能给一个：`pr`、`commit`（SHA 或 `latest`）、`compare`（`A...B`）。PR 正文不扫：判定关心的是会跑的代码，changelog 是散文。加了 `require_signature`，未验签提交会把判定至少提到 `REVIEW`——签名证明是谁签的，不证明代码安全。

它还会返回 `dependencies`：动了哪些清单、新增了哪些包、哪些改了版本、哪些把钉死的版本放宽、哪一行从非官方主机取包，以及新加的包是不是和本次删掉的包只差几个字符。这些默认都不动判定，加 `strict_deps` 才当闸门——把 `requests` 换成 `httpx` 是重构，解析器分不出意图和手滑。

## 只进隔离区（在沙箱里写）

| 工具 | 参数 | 说明 |
| --- | --- | --- |
| `github_download` | `repo`、`asset` \| `path`、`ref`、`sha256`、`ttl_minutes`、`max_bytes`、`vt` | 落到沙箱、打 Mark-of-the-Web、体检；摘要不符则删文件并返回 `BLOCK`；超总量上限则失败并返回错误码 3 |
| `github_inspect_archive` | `item` | 出清单，不解包 |
| `github_extract_lazy` | `item` | 只解惰性文件，拒绝可执行文件，每个产出都补 Mark-of-the-Web |
| `github_export` | `item`、`dest` | 判定后拷出；过期条目不导出；每个副本都补标记 |
| `github_scan_path` | `target`、`vt` | 重扫已下载的东西，或任意本地路径 |
| `github_report` | `item`、`write_to`、`markdown_file`、`vt` | 把一个条目整理成结论：来源、完整性、杀毒、命中、到期，附可粘贴的 Markdown |
| `github_sandbox_list` | — | 隔离区里有什么、占多少空间、哪些已过期 |
| `github_sandbox_purge` | `all` \| `item`、`expired` | 逐文件核对后删除；`expired` 只清过期条目 |

## 隔离区的两道限制

只限一道，都留着一条把磁盘塞满的路：

| 限制 | 默认 | 用什么改 |
| --- | --- | --- |
| 时间——条目什么时候不能再导出 | 24 小时 | `ttl_minutes`、`AGENT_GITHUB_TTL_MIN` |
| 体积——隔离区最多占多少 | 2 GiB | `max_bytes`、`AGENT_GITHUB_MAX_BYTES` |

体积上限的淘汰顺序是固定的：先过期条目，再最旧的未通过条目。**`PASS` 条目永不淘汰，正在写的这一条也不淘汰**——装不下就拒绝这次下载（错误码 3，附 `need_bytes`），而不是删掉 agent 正要交付的东西来腾地方。`github_sandbox_list` 会给出 `total_bytes` 与 `max_bytes` 的对照。

`github_extract_lazy` 与 `github_export` 写的是新文件，而新文件在 Windows 眼里是本地的——Office 会直接打开、不进受保护视图。所以这两个工具会给每个产出补 Mark-of-the-Web（`Zone.Identifier`、`ZoneId=3`、`HostUrl` 指向原始链接），并在返回里报 `motw`。它是提示不是隔离：只在 NTFS 上有效，拷到 U 盘或网络共享就丢，谁都能清。文件系统不支持备用数据流时结果是 `supported: false`，解包照常成功。

## 客户端接线

任何能起 stdio 服务器的 MCP 客户端：

```json
{
  "mcpServers": {
    "github-safe-fetch": {
      "command": "C:/path/to/python/python.exe",
      "args": ["C:/path/to/skills/github-safe-fetch/scripts/mcp_server.py"],
      "env": { "GH_TOKEN": "…" }
    }
  }
}
```

带空格的路径要写成正斜杠（或转义）——JSON 和 TOML 都吃不下裸的 Windows 路径。不给 `GH_TOKEN` 也能跑，只是走匿名配额：每小时 60 次，搜索多的会话很快就用完。

各家宿主的具体写法——Claude Code、Codex、Gemini CLI、Cursor、Windsurf、Cline、Continue、VS Code/Copilot、Claude Desktop、Cherry Studio、豆包——见 [宿主接入](hosts-zh.md) 与仓库里的 `integrations/`。

## `vt`：可选的第三方查询

`github_download`、`github_scan_path`、`github_report` 传 `vt: true`，会把文件的 SHA-256 发给 VirusTotal，把多引擎结论附进 manifest 和报告。

**故意没有 key 参数**：服务端从自己的环境变量读 `VT_API_KEY`（或 `VIRUSTOTAL_API_KEY`），密钥不经过可能被客户端记录的调用参数。没 key 就不发请求，工具如实报「没查成」，判定一个字都不动。

发出去的只有哈希。模块里没有上传通道——把文件提交给 VirusTotal，等于把它公开给社区与其合作方。免费档的额度与条款（500 次/天、4 次/分钟、禁止商业用途）决定了这必须是使用者的选择，而不是默认行为。详见 [VirusTotal](virustotal-zh.md)。
