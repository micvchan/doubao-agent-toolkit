# Codex CLI

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Codex 的配置是 TOML，字段比别家细，所以这里能做的事也多一点：**审批策略**和**沙箱档位**是两把真锁，不是提示词。

## 装

```bash
python integrations/install.py --target codex          # 合并进 ~/.codex/config.toml
```

安装器只**追加** `[mcp_servers.github_safe_fetch]` 这一节，不碰你已有的 `model`、`approval_policy`。如果你想让它自己管，CLI 也认：

```bash
codex mcp add github_safe_fetch -- python "<TOOLKIT>/scripts/mcp_server.py"
```

`AGENTS.md` 放 `~/.codex/AGENTS.md` 是全局生效，放仓库根目录是只对该仓库生效。二选一，别两处写不一样的内容。

## 三个关键字段

| 字段 | 为什么值得设 |
| --- | --- |
| `env_vars` | Codex 只把这里列出的环境变量传给 MCP 子进程。漏了 `GH_TOKEN` 就一路匿名，60 次/小时，查两个仓库就见底 |
| `tool_timeout_sec = 300` | 默认超时不够 `scan` 跑完杀软，会把好好的检查掐成"失败" |
| `[profiles.gh-read] sandbox_mode = "read-only"` | 读代码时用它：连写文件都写不出去，下载自然也就落不了地 |

用 `codex --profile gh-read` 起一次就知道差别。

## 一个真实的坑

`fetch` 要把文件写进隔离区，而 Codex 的沙箱会限制可写范围。如果你在 `read-only` 档位下调 `fetch`，报写入失败是预期的，不是工具坏了。三种解法，按推荐顺序：

1. 只在需要下载时用默认档位（`workspace-write`），平时用 `gh-read`
2. 把 `AGENT_GITHUB_SANDBOX` 指到工作区内的子目录（隔离区就不再在 AppData 下）
3. 别用 `danger-full-access`，为了下个文件把整机放开不划算

## 验

```bash
codex mcp list
```

能看到 `github_safe_fetch` 且状态正常即可。再让它读一个仓库的 README，确认它走的是工具而不是自己拼 URL。
