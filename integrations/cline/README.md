# Cline

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Cline 有两样别家没有的东西，都在这个目录里用上了。

## 1. `autoApprove`：按工具授权，而不是按"整个服务器"

`autoApprove: []` 是刻意的默认值。别偷懒整条 `"autoApprove": ["github-safe-fetch"]`——那等于把 13 个工具一次性放行，包括会往磁盘写东西的 `fetch`。建议只放行纯读的：

```json
"autoApprove": ["github-safe-fetch_read", "github-safe-fetch_tree", "github-safe-fetch_doctor", "github-safe-fetch_list_releases"]
```

（实际名字以你 Cline 面板里显示为准，有的版本是 `read`、`tree` 这样不带前缀。）`fetch` / `scan` / `export` 保留人工确认——这三个才是真正动磁盘的。

## 2. `CLINE_COMMAND_PERMISSIONS`：唯一能在 CLI 层关门的宿主

Cline 允许用环境变量给终端命令下策略，deny 覆盖 allow。这条比规则文件硬得多，值得设：

```json
{
  "allow": ["git *", "python *", "ls *", "dir *", "type *"],
  "deny": [
    "*doubao-github-sandbox*",
    "*agent-github-sandbox*",
    "*Add-MpPreference*",
    "*DisableRealtimeMonitoring*"
  ]
}
```

设成系统环境变量（或 Cline 启动前 export）。注意 `deny: "*doubao-github-sandbox*"` 会连 `ls` 隔离区一起禁——这是有意的：你要看内容就用 `scan` 的报告，不需要在终端里翻。真要看，把 deny 收窄到 `*.exe*`、`*.ps1*` 之类的执行后缀。

字段名和匹配语义以你 Cline 版本为准（面板里能导出当前策略就别手写），这条通道历史上改过。

## 装

```bash
python integrations/install.py --target cline                       # 全局 ~/.cline/data/settings/
python integrations/install.py --target cline --scope project       # 项目 .cline/mcp.json + .clinerules/
```

`${env:GH_TOKEN}` 由 Cline 启动 MCP 时替换；没设就匿名额度，不报错。
