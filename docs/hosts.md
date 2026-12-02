---
layout: default
title: Hosts
---

# Hosts

[中文](hosts-zh.md)

Eleven adapters, one directory each, and each written against that host's **own** extension mechanism. Copying one `mcpServers` block into all eleven would look tidier and would silently fail on half of them.

## Support levels — read this first

| Host | Status | Mechanism used |
| --- | --- | --- |
| **Doubao** | **`verified`** | native skill (`SKILL.md` + `agents/*.yaml`) |
| Claude Code | `docs-only` | `PreToolUse` hook + slash command |
| Codex CLI | `docs-only` | `config.toml`: `mcp_servers`, `env_vars`, `[profiles.gh-read] sandbox_mode` |
| Gemini CLI | `docs-only` | extension package, `${extensionPath}`, `GH_TOKEN` via keychain |
| Cursor | `docs-only` | `.cursor/rules/*.mdc` + `${env:GH_TOKEN}` |
| Windsurf | `docs-only` | `trigger: model_decision` rules |
| Cline | `docs-only` | `autoApprove` for read-only tools + `CLINE_COMMAND_PERMISSIONS` |
| Continue | `docs-only` | list-style `mcpServers` in `config.yaml` |
| VS Code / Copilot | `docs-only` | portable `mcpServers` in the repo-root `.mcp.json` |
| Claude Desktop | `docs-only` | `claude_desktop_config.json` + Projects instructions |
| Cherry Studio | `docs-only` | UI paste-in, JSON provided |

`verified` means: installed on this machine, `doctor` reports the expected transport and token source, a download was scanned by a real engine, the MCP server answered a round trip, and `tests/smoke.py` passed. `docs-only` means: every field was checked against the vendor's documentation and the file parses, but **no client was installed and nothing was run**. Install one and exercise it once before trusting it.

## The installer

```bash
python integrations/install.py --list                 # targets + status column
python integrations/install.py --target claude-code --dry-run
python integrations/install.py --target claude-code
```

It fills `{{MCP}}`-style placeholders, writes only what you name, validates JSON/TOML after writing, and refuses to overwrite without `--force`. Installing a non-Doubao target prints a reminder that the adapter is documentation-only.

## Prompts are not enforcement

`AGENTS.md`, `GEMINI.md`, `.cursor/rules/*.mdc`, `.clinerules`, and the Continue rules file are **prompts**. They raise the chance the model behaves; they do not stop it. Only two things here are enforcement: Claude Code's hook (a `deny` survives `bypassPermissions`) and Cline's command policy. Everything else relies on the floor below them — the sandbox has no "execute" verb to call in the first place.

## Doubao specifics

Doubao runs the skill natively; there is nothing to configure beyond placing the skill directory. Three notes that only apply here:

- **It has no memory of its own.** The tool cannot make the model remember; that is what the skill's `MEMORY.md` is for — ten lines to paste into Doubao's memory panel. See [Install](install.md#make-it-stick).

- Doubao's AppData tree **rejects deletion** — `Remove-Item` reports success and the file stays. So the quarantine lives outside it, and the installer overwrites file-by-file with hash verification instead of copying directories.
- That same tree can leave a nested `github-safe-fetch\github-safe-fetch` copy behind after an upgrade from 0.1.0. It is inert; delete it by hand.
