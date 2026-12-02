# Windsurf

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Windsurf 的规则有四种触发方式，这个工具套用得上其中两种，这是它比别家细的地方：

| `trigger` | 什么时候进上下文 | 这里怎么用 |
| --- | --- | --- |
| `always_on` | 每次对话 | 不建议——只为一件事写常驻规则，白烧 token |
| `model_decision` | 模型判断相关时自己取 | **本目录用的这个**，`description` 就是它的触发词 |
| `glob` | 碰到匹配的文件 | 适合"这个仓库的 `.github/` 别乱改"这类 |
| `manual` | 你 `@` 它才进 | 想留个手册而不打扰时 |

## 装

```bash
python integrations/install.py --target windsurf              # 全局 ~/.codeium/windsurf
python integrations/install.py --target windsurf --scope project   # 项目 .windsurf/
```

| 文件 | 落点 |
| --- | --- |
| `mcp_config.json` | `~/.codeium/windsurf/mcp_config.json` |
| `rules/github-safe-fetch.md` | `.windsurf/rules/`（项目）或 `~/.codeium/windsurf/memories/` 下的全局规则 |

## 三条硬限制

- 单个规则文件 **≤ 12000 字符**，全局 `global_rules.md` **≤ 6000**。超了会被截断，你以为写了其实没生效
- 根目录 `AGENTS.md` 会被当成 `always_on` 规则。这个工具套的 `integrations/codex/AGENTS.md` 可以复用，但别同时放两份内容不同的说明
- Cascade 同时启用的 MCP 工具有 **100 个上限**。这个服务器占 13 个，装着玩的开多了就得数一数

## `${env:...}`

配置里用 `${env:GH_TOKEN}` 和 `${env:AGENT_GITHUB_SANDBOX}`，Windsurf 启动 MCP 时自己替换。不写明文 token，换了机器只要环境变量在就不用改配置。
