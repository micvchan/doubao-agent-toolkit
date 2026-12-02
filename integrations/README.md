# integrations — 一个宿主，一套它自己的机制

**先说清楚支持级别，这决定你该看哪一节：**

| 状态 | 谁 | 含义 |
| --- | --- | --- |
| `verified` | 豆包 | 本机实测跑过：安装、`doctor`、`search`、`fetch` + 卡巴斯基体检、MCP 13 工具、冒烟测试 |
| `docs-only` | 其余十家 | 按各家官方文档写的配置与代码，**本机没有这些客户端，没实测过** |

这不是免责声明式的谦辞，是事实：Claude Code、Codex、Gemini CLI、Cursor、Windsurf、Cline、Continue、VS Code、Claude Desktop、Cherry Studio 一个都没装在这台机器上。那十份是按"能读、字段对、思路对"的标准交付的——文档里查到什么就写什么，查不到的地方明确标注"以你版本为准"。

`install.py --list` 的 status 列就是这个状态，装非豆包目标时它还会再提醒一次。

## 豆包：主路径

不需要适配文件——`skills/github-safe-fetch/` 本身就是它的原生技能形态。

```powershell
.\scripts\install.ps1          # 装到 .user_skills\github-safe-fetch\
python tests\smoke.py          # 验一遍
```

豆包还多一条别家没有的路：**换执行环境**。只想看代码就本机只读；要下载、看内容就本机隔离区 + 体检；要编译、装依赖、真跑起来就 `manage_environment` 切到一次性云主机，跑完丢弃。其他宿主最多能做到"不执行"，做不到"换一台没价值的机器去执行"。

## 其余十家：适配件

| 宿主 | 它独有的那件东西 | 用什么文件 | 落点 |
| --- | --- | --- | --- |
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
python integrations/install.py --list                     # 看全部目标和 status
python integrations/install.py --target claude-code       # 装到当前项目
python integrations/install.py --target cursor --dry-run  # 先看会写哪些文件
python integrations/install.py --target codex --home ~    # 全局配置类目标
```

安装器只做三件事：把 `{{MCP}}` 之类的占位符换成你机器上的真实绝对路径、写到对应位置、写完做一次 JSON/TOML 语法校验。**它不会改你的模型设置，也不会覆盖已有文件**（除非 `--force`）。校验只保证"语法没错"，不保证"这个客户端认"——后者得装完自己跑一次。

## 统一的安全契约

不管接入哪个宿主，工具行为都一样，因为 MCP 层没有任何自己的安全逻辑，全部转发给 `gh_safe.py`。宿主侧能额外做的只有两种：

1. **确定性拦截**（Claude Code 钩子、Cline 命令策略、Codex 沙箱档位）——不依赖模型自觉
2. **上下文约束**（规则文件、AGENTS.md、GEMINI.md）——依赖模型自觉

两类都写了，但不谎报：规则文件只是提醒，真正的边界在 CLI 和沙箱里。

## 关于占位符

配置里的 `{{MCP}}`、`{{PYTHON}}`、`{{HOOK}}`、`{{TOOLKIT}}` 由 `install.py` 替换。手工复制的话必须自己改，否则宿主会启动失败——`install.py` 存在的意义就是别手改。

`{{PYTHON}}` 用的是你执行安装时那个解释器。嫌它不合适（比如指向了别的软件的私有运行时），装完直接改配置里的 `command`。
