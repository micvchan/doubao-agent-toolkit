---
title: Install
layout: default
---

# Install

Three ways in, from laziest to most explicit. Nothing here requires you to read
the source first — but the whole point is that you *could*.

## The lazy way: let the AI install it

Copy this, paste it into Doubao (or any agent that can run commands), and send it.
It is written to be followed literally, including the "do not run anything else"
line.

```text
请帮我安装 github-safe-fetch 这个技能：
仓库 https://github.com/micvchan/doubao-agent-toolkit

1. 先确认本机有 Python 3.10 以上（python --version）。
2. 把仓库克隆到一个你自己选的工作目录（不要放进系统目录）。
3. 在这个仓库根目录运行安装脚本：
   - Windows: .\scripts\install.ps1
   - macOS/Linux: ./scripts/install.sh
4. 运行自检并贴上完整输出：
   python skills/github-safe-fetch/scripts/gh_safe.py doctor
5. 如果报错，把报错原文贴给我，不要自己改代码绕过。

只运行上面列出的命令。仓库里其他脚本、示例、测试都不要执行。
安装完成后，把 skills/github-safe-fetch/MEMORY.md 里的中文那段写进我的记忆/自定义指令。
```

Why the last line matters: without it the agent installs the tool and forgets the
rules, and next week downloads an `.exe` straight into your Downloads folder with
the tool sitting right there unused.

## Manual, three commands

Requirements: Python 3.10+. Nothing else — no `pip install`, no service, no port.

```powershell
git clone https://github.com/micvchan/doubao-agent-toolkit
cd doubao-agent-toolkit
.\scripts\install.ps1                      # Windows
./scripts/install.sh                       # macOS / Linux
```

The script copies the skill into the host's skill directory
(`.user_skills\github-safe-fetch` for Doubao), overwrites file by file, and
verifies every hash afterwards. Re-running it is the upgrade path; `-Force` is not
needed for the default target.

## Check that it worked

```powershell
python skills/github-safe-fetch/scripts/gh_safe.py doctor
```

Read four fields:

| Field | What good looks like | If it is not |
| --- | --- | --- |
| `backend` | `rest` (no `gh` needed) or `gh` | both failing means no network to GitHub |
| `token_source` | `gh auth token`, `GH_TOKEN`, or `anonymous` | anonymous is fine, just 60 requests/hour |
| `limit` | `5000` with a token, `60` without | `0` means you are out until the hour rolls over |
| `av` → `engine` | `kaspersky` or `defender` | `none` = static rules only; say so, do not imply a virus scan happened |

## First use

Say what you want, not which command to run:

- "帮我看看 xxx 这个仓库最近一次提交改了什么" → `diff`
- "把这个 release 的安装包下下来，看看能不能用" → `fetch` + `scan` + `report`
- "这个项目怎么装" → 读 README，然后告诉你需要什么；真要装，去一次性机器上装

A `PASS` is permission to read the file, not permission to run it. If you want to
run it, say so explicitly and expect to be moved to a disposable machine.

## Make it stick

The tool cannot make the model remember anything. That is what a memory entry is
for. Copy the Chinese section of
[`MEMORY.md`](https://github.com/micvchan/doubao-agent-toolkit/blob/main/skills/github-safe-fetch/MEMORY.md)
into:

| Host | Where |
| --- | --- |
| Doubao | 设置 → 记忆（或「我的偏好」），把整段贴进去 |
| Claude | Settings → Profile → personal preferences |
| Cursor | Rules for AI (project or global) |
| Codex / Gemini CLI | the repository's `AGENTS.md` / `GEMINI.md` |
| Anything else | whatever file that agent reads at session start |

Keep it to ten lines. A memory stuffed with every flag gets truncated, and the
rules that get cut are the ones that mattered.

## Common problems

**`403` or rate-limited.** Anonymous quota is 60/hour. Install the `gh` CLI and
`gh auth login`, or set `GH_TOKEN`. Do not retry in a loop.

**`av.engine = none`.** No antivirus binary was found. The static rules still run,
but nothing was scanned by an engine — say that plainly instead of reporting
"clean".

**Install "succeeded" but the files did not change.** The Doubao AppData tree
reports success on deletion while keeping the file. The installer already works
around it by overwriting file by file; if you wrote your own script, do not
delete-then-copy.

**The wiki and this page disagree.** `docs/` is the source; the wiki is generated
from it.

## Uninstall

Delete the skill directory (`.user_skills\github-safe-fetch`), delete the sandbox
(`%LOCALAPPDATA%\doubao-github-sandbox`), and remove the memory block. Nothing is
installed as a service, nothing is registered, no scheduled task exists.
