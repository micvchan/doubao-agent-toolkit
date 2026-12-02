# Cursor

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Cursor 认两样东西：`.cursor/mcp.json` 和 `.cursor/rules/*.mdc`。规则文件必须是 `.mdc`（带 frontmatter），纯 `.md` 放同一个目录里会被**静默忽略**——这是最常见的"我明明写了规则它不听"。

## 装

```bash
python integrations/install.py --target cursor          # 装到当前项目
python integrations/install.py --target cursor --scope user   # 装到 ~/.cursor
```

| 文件 | 落点 |
| --- | --- |
| `mcp.json` | `.cursor/mcp.json`（或 `~/.cursor/mcp.json`） |
| `rules/github-safe-fetch.mdc` | `.cursor/rules/` |

## 两个 Cursor 专属点

**`${env:GH_TOKEN}`**：配置里不写明文 token，Cursor 自己会去环境变量取。没设就是空字符串，工具退回匿名额度——不会报错，只是慢。

**`alwaysApply: true`**：这条规则每次对话都进上下文。写长了费 token，所以这份规则刻意压到 200 字以内，只留下"该用什么、不要做什么、结论要带什么"。想省 token 就改成 `alwaysApply: false` 并在 frontmatter 里写 `description` + `globs: "**/*.md"` 之类，让它按需挂载。

## 说明一句

Cursor 的规则是**提示词**，不是沙箱。它拦不住一个决心要跑的模型——Cursor 里真正兜底的是它自己的命令确认弹窗。所以别把这份规则当防线，防线在 `gh_safe.py` 和隔离区：那里没有"运行"这个动作可调。

## 验

在 Cursor 设置 → MCP 里应能看到 `github-safe-fetch` 绿灯、14 个工具。让它"列一下某仓库的 release 文件"，看它调的是 `list_releases` 而不是自己拼 URL。
