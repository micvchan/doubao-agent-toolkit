# integrations — 每个 AI 用它自己的机制接入

同一个 `github-safe-fetch`，十个宿主。mcp_server.py 是公共底座，但**每个宿主只吃它自己那套格式**，而且各有一项别人没有的能力可以用上：

| 宿主 | 它独有的那件东西 | 用什么文件 | 落点 |
| --- | --- | --- | --- |
| 豆包 | 可切换执行环境（`manage_environment` 到一次性云主机） | 原生技能 `skills/github-safe-fetch/` | `.user_skills/github-safe-fetch/` |
| Claude Code | **PreToolUse 钩子**——模型拦不住的强制拦截 | `mcp.json` + `settings.fragment.json` + `hooks/guard_sandbox.py` + `commands/gh-audit.md` | 项目根 `.mcp.json`、`.claude/` |
| Claude Desktop | Projects 的常驻自定义指令 | `claude_desktop_config.json` + `project-instructions.md` | `%APPDATA%\Claude\` |
| Codex CLI | 审批策略与沙箱档位（`approval_policy` / `sandbox_mode`） | `config.toml` + `AGENTS.md` | `~/.codex/` |
| Gemini CLI | **扩展包**（`${extensionPath}` 可移植、自带斜杠命令） | `gemini-extension.json` + `GEMINI.md` + `commands/` | `~/.gemini/extensions/` |
| Cursor | 项目级规则 `.mdc`（按 glob 或由 Agent 自选） | `mcp.json` + `rules/*.mdc` | `.cursor/` |
| Windsurf | 规则的四种触发方式（`always_on` / `model_decision` / `glob` / `manual`） | `mcp_config.json` + `rules/*.md` | `~/.codeium/windsurf/`、`.windsurf/` |
| Cline | `autoApprove` 工具白名单 + `CLINE_COMMAND_PERMISSIONS` 命令策略 | `cline_mcp_settings.json` + `.clinerules/` | `~/.cline/data/settings/`、项目 `.clinerules/` |
| Continue | `config.yaml` 声明式装配（rules + mcpServers 一份文件） | `config.yaml` + `rules/*.md` | `~/.continue/`、`.continue/` |
| VS Code Copilot | 便携 `mcpServers` 契约 + 仓库级指令 | `mcp.json` + `copilot-instructions.md` | 项目根 `.mcp.json`、`.github/` |
| Cherry Studio | UI 里粘贴 JSON | 见 `cherry-studio/README.md` | 设置 → MCP 服务器 |

## 一条命令装进某个宿主

```bash
python integrations/install.py --list                     # 看全部目标和落点
python integrations/install.py --target claude-code       # 装到当前项目
python integrations/install.py --target cursor --dry-run  # 先看会写哪些文件
python integrations/install.py --target codex --home ~    # 全局配置类目标
```

安装器只做三件事：把 `{{MCP}}` 之类的占位符换成你机器上的真实绝对路径、写到对应位置、写完做一次 JSON/TOML 语法校验。**它不会改你的模型设置，也不会覆盖已有文件**（除非 `--force`）。

## 统一的安全契约

不管接入哪个宿主，工具行为都一样，因为 MCP 层没有任何自己的安全逻辑，全部转发给 `gh_safe.py`。宿主侧能额外做的，只有两种：

1. **确定性拦截**（Claude Code 钩子、Cline 命令策略、Codex 沙箱档位）——不依赖模型自觉
2. **上下文约束**（规则文件、AGENTS.md、GEMINI.md）——依赖模型自觉，写清楚但别当成防线

两类都做，但不谎报：规则文件只是提醒，真正的边界在 CLI 和沙箱里。

## 关于占位符

配置里的 `{{MCP}}`、`{{PYTHON}}`、`{{HOOK}}`、`{{TOOLKIT}}` 由 `install.py` 替换。手工复制的话必须自己改，否则宿主会启动失败——`install.py` 存在的意义就是别手改。
