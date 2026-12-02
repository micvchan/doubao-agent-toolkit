---
layout: default
title: 宿主接入
---

# 宿主接入

[English](hosts.md)

十一家，一家一个目录，每家都用它**自己**的扩展机制。把同一段 `mcpServers` 抄进十一家看起来整齐，实际会有一半静默不生效。

## 先看支持级别

| 宿主 | 状态 | 用的机制 |
| --- | --- | --- |
| **豆包** | **`verified`** | 原生技能（`SKILL.md` + `agents/*.yaml`） |
| Claude Code | `docs-only` | `PreToolUse` 钩子 + 斜杠命令 |
| Codex CLI | `docs-only` | `config.toml`：`mcp_servers`、`env_vars`、`[profiles.gh-read] sandbox_mode` |
| Gemini CLI | `docs-only` | 扩展包、`${extensionPath}`、`GH_TOKEN` 走 keychain |
| Cursor | `docs-only` | `.cursor/rules/*.mdc` + `${env:GH_TOKEN}` |
| Windsurf | `docs-only` | `trigger: model_decision` 规则 |
| Cline | `docs-only` | 只读工具进 `autoApprove` + `CLINE_COMMAND_PERMISSIONS` |
| Continue | `docs-only` | `config.yaml` 里列表式 `mcpServers` |
| VS Code / Copilot | `docs-only` | 仓库根 `.mcp.json` 的便携 `mcpServers` |
| Claude Desktop | `docs-only` | `claude_desktop_config.json` + Projects 常驻指令 |
| Cherry Studio | `docs-only` | UI 里粘 JSON |

`verified` 的含义是：本机装过、`doctor` 报出的传输方式与令牌来源符合预期、真下过一个东西并用真引擎扫过、MCP 服务器跑过往返、`tests/smoke.py` 通过。`docs-only` 的含义是：每个字段都对着厂商文档核过、文件能解析，但**没装客户端、没跑过**。要用哪一种，先装起来亲手跑一遍再信它。

## 安装器

```bash
python integrations/install.py --list                 # 目标 + 状态列
python integrations/install.py --target claude-code --dry-run
python integrations/install.py --target claude-code
```

它替换 `{{MCP}}` 这类占位符、只写你点名的目标、写完做 JSON/TOML 校验、没有 `--force` 不覆盖。装非豆包目标时会额外提示「这份只有文档依据」。

## 提示词不是防线

`AGENTS.md`、`GEMINI.md`、`.cursor/rules/*.mdc`、`.clinerules`、Continue 的规则文件，都是**提示词**。它们提高模型守规矩的概率，但不阻止它。这里真正算防线的只有两处：Claude Code 的钩子（`deny` 在 `bypassPermissions` 下依然生效）和 Cline 的命令策略。其余都靠它们下面那层——隔离区里根本没有「执行」这个动作可调。

## 豆包特有的两点

豆包是原生跑这个技能，除了放好技能目录没有别的要配。三条只在这里成立：

- **它自己不会记住。** 工具没法让模型记事，靠的是技能里的 `MEMORY.md`——十行，贴进豆包的记忆面板。见 [安装](install-zh.md) 的「让它记住」一节。

- 豆包的 AppData 树**拦截删除**——`Remove-Item` 报成功、文件还在。所以隔离区放在它外面，安装器也是逐文件覆盖 + 核对哈希，而不是整目录复制。
- 同一棵树会让从 0.1.0 升级的场景留下一个嵌套的 `github-safe-fetch\github-safe-fetch`。它是惰性的，手动删掉即可。
