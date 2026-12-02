# doubao-agent-toolkit

**English** · [简体中文](README.zh-CN.md)

Docs (rendered): **https://micvchan.github.io/doubao-agent-toolkit/** — source lives in [`docs/`](docs/index.md), the [wiki](https://github.com/micvchan/doubao-agent-toolkit/wiki) is generated from it by `publish-wiki.ps1`.

Helpers that let an AI agent work with the open-source world **without handing your machine to whoever wrote the latest one-line installer**.

> Status: Doubao is the only tested path (install / scan / MCP / smoke all green). The other ten hosts in `integrations/` are written against their official docs but **were not exercised here** — check the fields against the version you run.

Currently ships one skill: [`github-safe-fetch`](skills/github-safe-fetch) — search, read and download from GitHub through a quarantine sandbox, with static malware checks and a real antivirus scan, and **never execute what it downloads**.

It runs on Doubao, but nothing in it is Doubao-specific: the core is a plain CLI with JSON output, plus an MCP server so any agent that speaks MCP can use it as-is.

## Who wrote this

This repository is made by a person and an AI agent working together in a chat, not by a person who then asked an AI to tidy the prose.

- Most of the code, the docs, the tests, the CI config and the release notes were written by the AI agent (Doubao) in that conversation. The maintainer sets the direction, reads the diff, runs the tests, and decides what ships.
- Every "tested" in these docs corresponds to something that was actually run here. Everything else is labelled `docs-only`. The agent is not allowed to turn "should work" into "works".
- The agent is not an author, a maintainer, or a release approver — the person is. Commits carry an `Assisted-by: Doubao (AI agent)` trailer, so the provenance is on the record instead of being guessed at.
- Responsibility stays human. If a line breaks something, the maintainer owns that line, whoever typed it.

## The problem

Agents are very good at "just download that release and run it". That is also exactly how a workstation gets owned: a release asset is an unsigned `.exe`, a repo ships an `install.ps1` that disables Defender, a zip carries `..\..\Windows\evil.exe`. The user asked for a tool, not a compromise.

This repo takes the position that convenience and safety are not a trade-off if you separate **what you can read** from **what can run**.

## Related work

This space is not empty. Quite a few "look before you install" tools appeared in the last year, and they are worth reading side by side with this one:

| Tool | What it covers | Where it overlaps |
| --- | --- | --- |
| [Snyk `agent-scan`](https://github.com/snyk/agent-scan) | Security scanning for AI agents, MCP servers and agent skills | Broader detection than ours, and a mature product |
| [Tencent `AI-Infra-Guard`](https://github.com/Tencent/AI-Infra-Guard) | Agent / Skills / MCP scanning plus prompt-injection red teaming | Covers skills, MCP and prompt injection |
| [Cisco `mcp-scanner`](https://github.com/cisco-ai-defense/mcp-scanner) | Threat and risk scanning for MCP servers | Overlaps with our static pass |
| [DataDog `guarddog`](https://github.com/DataDog/guarddog) | YARA + Semgrep scanning of malicious PyPI / npm / Go / Rust / GitHub Actions packages | **Far deeper rules than ours**; our capability-plus-indicator correlation was learned from it |
| [AgentRisk](https://github.com/Renga154/agentrisk) | Zero-execution preflight for GitHub URLs, npm packages and tarballs | Almost the same pitch, but a very new and very small project |
| [`sigil`](https://www.npmjs.com/package/@reece_nomark/sigil) | Quarantine-first, six phases, scored verdict | Same quarantine-first stance, same graded verdicts |
| [`agent-preflight`](https://www.npmjs.com/package/@sinouw/agent-preflight) | Pre-install checks for MCP, plugins, skills and hooks; definition locking against rug pulls; SARIF output | The rug-pull detection it has, we do not |

Most of them are a **scanner**: decide whether this thing may be installed, then stop.

We do two things on top, and those are the reason this repo exists separately:

1. **A coat check.** What you fetched stays in the quarantine: a manifest, a TTL, a size cap with eviction rules, digests pinned by sha256. Only `PASS` and unexpired items may be `export`ed, and they leave with Mark-of-the-Web attached. An agent's fetch is not a one-off action; something has to own when it expires, how much room it takes, and who may still touch it.
2. **Provably no execution.** `tests/smoke.py` scans our own source and forbids strings like `eval(`, `exec(` and `os.system(`. Others write "we never execute" in a README; we turned that sentence into a test that goes red.

So the positioning is plain: **on scanner depth we are not the best. What we build is scanner + coat check + exit log.**

## What `github-safe-fetch` does

| Capability | How |
| --- | --- |
| Browse GitHub | `search` / `repo` / `tree` / `read` / `releases`, API only, nothing touches disk |
| Download anything | `fetch` → one quarantine directory, size-capped, hash recorded |
| Inspection | 23 static rules + archive listing without extraction; a capability/indicator pass promotes a file only when both kinds of hit appear together, and steps a capability-only hit down one level |
| Report | `scan --sarif out.sarif` writes SARIF 2.1.0, ready to upload to GitHub code scanning |
| Virus scan | Kaspersky `avp.com` first, Windows Defender as fallback |
| Containment | Mark-of-the-Web tagging, domain whitelist, no execution path in the code |
| Honest verdict | `PASS` / `REVIEW` / `BLOCK`, with the reason spelled out |

The script contains **no code path that runs downloaded content**. If something genuinely has to be executed, the skill instructs the agent to move to a disposable Linux VM instead.

## Requirements

- Python 3.10+ — that is the only hard requirement
- GitHub access: plain HTTPS REST, nothing to install. A token is optional and only raises the rate limit:
  - `GH_TOKEN` or `GITHUB_TOKEN` if set, otherwise
  - whatever `gh auth token` returns if the `gh` CLI happens to be installed and logged in, otherwise
  - anonymous (60 requests/hour)
- Windows: Kaspersky (tested on 21.26) and/or Windows Defender — optional but recommended
- Linux / macOS: static checks only, which is fine because the sandbox there is already disposable

Two interchangeable transports, chosen automatically: `urllib` first (standard library), and `gh api` as fallback if the network path breaks. Force one with `--api rest` / `--api gh`, or the `GF_API` env var. Worth knowing: on some machines `gh api` fails TLS handshakes while plain `urllib` connects in half a second — that is precisely why the fallback order is what it is.

## Install

**The fastest way: let the AI do it.** Paste this into Doubao (or any agent that can
run commands) and send it. Full walkthrough with screenshots-in-words:
[docs/install.md](docs/install.md).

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

That last line is the part people skip. The tool does nothing if the model does not
remember the rules — `MEMORY.md` is a ten-line block for exactly that.

Manual, Doubao (Windows):

```powershell
.\scripts\install.ps1
# custom target: .\scripts\install.ps1 -Dest "D:\my-skills"
```

Doubao (Linux / macOS):

```bash
./scripts/install.sh
# custom target: ./scripts/install.sh ~/.doubao/agent_mode/workspace/.user_skills
```

Any other agent: copy `skills/github-safe-fetch/` into that agent's skill directory, or skip packaging entirely and register the MCP server below.

Re-running the PowerShell installer with `-Force` overwrites files one by one and verifies every hash afterwards. It never deletes: the Doubao AppData tree reports success on deletion while keeping the file, so a delete-then-copy upgrade would silently do nothing.

## Use it from any MCP client

`skills/github-safe-fetch/scripts/mcp_server.py` is a stdio MCP server, standard library only — no `pip install mcp`, no separate service, no listening port. It exposes 15 tools (search, repo info, tree, read, **diff**, releases, download, inspect, extract, export, rescan, **report**, list, purge, doctor).

Claude Desktop / Cursor / any client with an `mcpServers` block:

```json
{
  "mcpServers": {
    "github-safe-fetch": {
      "command": "python",
      "args": ["C:/path/to/skills/github-safe-fetch/scripts/mcp_server.py"]
    }
  }
}
```

Windows JSON needs doubled backslashes (`"C:\\path\\to\\mcp_server.py"`). On macOS / Linux use `python3`.

Claude Code users can instead keep it as a skill: put the folder under `.claude/skills/github-safe-fetch/` — `SKILL.md` already carries `name` and `description` frontmatter, so the trigger contract works unchanged.

The MCP layer deliberately contains **no security logic of its own**: every call is forwarded to `gh_safe.py` as a subprocess, so the domain whitelist, the sandbox boundary and the scan rules exist in exactly one place and cannot be bypassed by picking a different entry point.

## Doubao is the main path; the rest are adapters

Support level first: **Doubao is the only path exercised here** — install, `doctor`, `search`, `fetch` plus a real Kaspersky scan, the 15 MCP tools and the smoke test all pass. The other ten are written against each vendor's official docs, and **no client was installed on this machine, so they are untested**. `python integrations/install.py --list` shows exactly that in its status column: one `verified`, the rest `docs-only`.

The `mcpServers` block above gets you connected, which is the easy half. Each host has its own extension mechanism, and `integrations/` uses it — one directory per host:

```bash
python integrations/install.py --list                    # fourteen targets, with status
python integrations/install.py --target claude-code      # into the current project
python integrations/install.py --target codex --dry-run  # show what would be written
```

| Host | Status | What it gets that the others cannot do |
| --- | --- | --- |
| Doubao | **verified** | native skill, plus switching to a throwaway cloud host to actually run things |
| Claude Code | docs-only | `PreToolUse` hook — deny survives `bypassPermissions` |
| Codex CLI | docs-only | `env_vars` allowlist + `[profiles.gh-read] sandbox_mode = "read-only"` |
| Gemini CLI | docs-only | extension package, `${extensionPath}` args, `GH_TOKEN` in the keychain |
| Cline | docs-only | `autoApprove` limited to read-only tools + `CLINE_COMMAND_PERMISSIONS` |
| Cursor | docs-only | `.mdc` rules (plain `.md` is ignored) + `${env:GH_TOKEN}` |
| Windsurf | docs-only | `trigger: model_decision` rules + character-limit notes |
| Continue | docs-only | list-style `mcpServers` (a dict fails schema validation) |
| VS Code / Copilot | docs-only | portable `mcpServers` at the repo root `.mcp.json` |
| Claude Desktop | docs-only | Projects standing instructions |
| Cherry Studio | docs-only | paste-ready JSON, with the three gotchas |

`docs-only` is not filler: every field was checked against the vendor docs, there was simply no client to run it. If you use one of these, install it and run it once before trusting it — the installer's syntax check proves the JSON parses, not that the host accepts it.

To be straight about it: rule files (`AGENTS.md`, `GEMINI.md`, `.mdc`, `.clinerules`) are **prompts**, not enforcement. The only hard gates here are Claude Code's hook and Cline's command policy — and the real floor is lower down, where the sandbox simply has no "run" action to call.

## Quick start

```bash
S=skills/github-safe-fetch/scripts/gh_safe.py

python "$S" doctor                       # which AV engine is actually usable?
python "$S" search "json formatter" --limit 5
python "$S" repo cli/cli --readme
python "$S" diff cli/cli --pr 1           # which dangerous lines did this PR add?
python "$S" diff cli/cli --compare v2.0.0...v2.1.0   # what did the upgrade change?
python "$S" fetch jqlang/jq --asset jq-windows-amd64.exe
python "$S" inspect <item>               # archive listing, still no extraction
python "$S" list                         # what is in quarantine, how much space
python "$S" purge --all                  # verified cleanup
```

Every command prints JSON, so an agent can chain it without scraping prose. `doctor` reports the active transport, token source and remaining quota, so a fresh machine can be diagnosed in one call.

## Reading a verdict

| Verdict | Meaning | What to do |
| --- | --- | --- |
| `PASS` | inert data (text / image / media / document), nothing suspicious | read it, `export` it |
| `REVIEW` | executable, script, archive or unknown binary; or medium-severity finding | explain the risk, let the user decide, run only in a disposable VM |
| `BLOCK` | download-and-execute, AV tampering, persistence, credential theft, ransomware markers, zip-slip, or antivirus detection | stop; report why |

## Safety model

1. **Domain whitelist** — `github.com`, `*.githubusercontent.com`, `codeload`; redirects are re-checked. API calls may only target paths under `api.github.com`, never a URL supplied by remote content.
2. **One write location** — every byte lands under `%LOCALAPPDATA%\doubao-github-sandbox` (override with `AGENT_GITHUB_SANDBOX` or the older `DOUBAO_GITHUB_SANDBOX`); anything else is refused.
3. **Static inspection before use** — keyword rules, archive manifest checks, zip-bomb ratio, double extensions.
4. **Engine cross-check** — Kaspersky report parsing (per-hit lines, not the unreliable counters), Defender fallback, and a "file vanished during scan" signal that means the real-time shield already ate it.
5. **No execution, no install, no auto-extract** — extracting an archive yields inert files only.

## Tests

```bash
python tests/smoke.py
```

Checks four things: the source contains no execution channel at all (`shell=True`, `os.system`, `eval`, `startfile`), the CLI works end to end, a real MCP stdio process answers `initialize` / `tools/list` / `tools/call`, and every `integrations/` template exists, parses, and passes the hook's own gate test. It talks to the network, so it needs GitHub reachability.

`python tests/offline.py` runs the network-free half — invariants, integration templates, hook gate, diff line-mapping — which is what CI runs on every push.

## Contributing

This is a bilingual repo: every user-facing doc exists in English and Chinese, and a change to one is expected to update the other. See [CONTRIBUTING.md](CONTRIBUTING.md) for the dev loop, the test commands, and the release policy.

- [SECURITY.md](SECURITY.md) — how to report a vulnerability privately, and what this project treats as in scope.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — Contributor Covenant 2.1.
- [Wiki](https://github.com/micvchan/doubao-agent-toolkit/wiki) — the long form: threat model, rule catalogue, MCP tool notes, per-host setup.
- [CHANGELOG.md](CHANGELOG.md) — what changed and why, version by version ([中文](CHANGELOG.zh-CN.md)).

## Known limitations

- Home-edition Kaspersky does not accept `/A:` on `avp.com`; the scan uses "ask after scan", so the report's `Total detected` stays 0 and the parser reads per-hit lines instead.
- Kaspersky self-defence or password protection makes `avp.com` refuse to run; the skill then reports `av.status = unavailable` rather than pretending the file is clean.
- Doubao's own AppData tree rejects file deletion, so the quarantine lives outside it and `purge` verifies every removal instead of claiming success.
- The same tree makes installers overwrite-only. If you upgraded over 0.1.0, a nested `github-safe-fetch\github-safe-fetch` copy may be left behind; it is inert, and you have to delete it by hand.
- Anonymous GitHub access is limited to 60 requests/hour; search-heavy sessions should set `GH_TOKEN`.
- 23 static rules is shallow next to [GuardDog](https://github.com/DataDog/guarddog)'s YARA + Semgrep library: on real malware samples we lean on the antivirus engine, not on our rules.
- No rug-pull detection ("clean today, malicious tomorrow") and no package-ecosystem layer (lockfile diffing, full typosquat data). [`agent-preflight`](https://www.npmjs.com/package/@sinouw/agent-preflight) and [`pkgbouncer`](https://www.npmjs.com/package/pkgbouncer) do both better than we do.

## Layout

```
skills/github-safe-fetch/
├── SKILL.md              # trigger description + workflow for the agent
├── MEMORY.md             # ten lines to paste into the host's memory panel
├── agents/               # UI metadata for Doubao / OpenAI-style skill panels
├── references/rules.md   # what each detection rule means, and known false positives
├── references/mcp.md     # MCP tool reference + client setup
└── scripts/
    ├── gh_safe.py        # CLI: browse, fetch, quarantine, export, purge
    ├── ghapi.py          # transport: REST first, gh CLI fallback, token resolution
    ├── mcp_server.py     # stdio MCP server, forwards everything to gh_safe.py
    ├── scanner.py        # static engine + Kaspersky/Defender integration
    ├── deps.py           # dependency-manifest changes inside a diff
    ├── vt.py             # optional VirusTotal hash lookup (no upload path)
    └── motw.py           # Mark-of-the-Web on files extract/export write
scripts/                  # installers for Doubao skill directories
integrations/             # per-host adapters, one directory per host
├── install.py            # fills placeholders, writes files, validates syntax
├── claude-code/          # hook + slash command + .mcp.json
├── codex/  gemini-cli/  cursor/  windsurf/  cline/  continue/
├── copilot-vscode/  claude-desktop/  cherry-studio/  doubao/
tests/smoke.py            # invariants + CLI + MCP round trip + integrations
tests/offline.py          # network-free half; this is what CI runs
docs/                     # the only source of prose; x.md + x-zh.md pairs
publish-wiki.ps1          # docs/ -> wiki pages, _Sidebar.md, _Footer.md
sync-issues.ps1           # issues -> %LOCALAPPDATA%\doubao-agent-toolkit\_State, TRIAGE.md
make-release-notes.ps1    # one CHANGELOG section -> release notes text
```

`docs/` is the source, the wiki is a build artifact. Don't edit wiki pages in the browser — the next `publish-wiki.ps1` overwrites them.

## Porting to another agent

Ten hosts are already covered in `integrations/` — install one with `install.py`. For anything else, `SKILL.md` frontmatter is the trigger contract and `agents/*.yaml` is panel metadata; alternatively treat `gh_safe.py` as a plain JSON-emitting CLI and let the model call it directly, no framework required.

## License

MIT

