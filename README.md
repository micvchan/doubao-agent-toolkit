# doubao-agent-toolkit

Helpers that let an AI agent work with the open-source world **without handing your machine to whoever wrote the latest one-line installer**.

Currently ships one skill: [`github-safe-fetch`](skills/github-safe-fetch) — search, read and download from GitHub through a quarantine sandbox, with static malware checks and a real antivirus scan, and **never execute what it downloads**.

## The problem

Agents are very good at "just download that release and run it". That is also exactly how a workstation gets owned: a release asset is an unsigned `.exe`, a repo ships an `install.ps1` that disables Defender, a zip carries `..\..\Windows\evil.exe`. The user asked for a tool, not a compromise.

This repo takes the position that convenience and safety are not a trade-off if you separate **what you can read** from **what can run**.

## What `github-safe-fetch` does

| Capability | How |
| --- | --- |
| Browse GitHub | `search` / `repo` / `tree` / `read` / `releases`, API only, nothing touches disk |
| Download anything | `fetch` → one quarantine directory, size-capped, hash recorded |
| Inspection | 23 static rules + archive listing without extraction |
| Virus scan | Kaspersky `avp.com` first, Windows Defender as fallback |
| Containment | Mark-of-the-Web tagging, path whitelist, no execution path in the code |
| Honest verdict | `PASS` / `REVIEW` / `BLOCK`, with the reason spelled out |

The script contains **no code path that runs downloaded content**. If something genuinely has to be executed, the skill instructs the agent to move to a disposable Linux VM instead.

## Requirements

- Python 3.10+
- [`gh`](https://cli.github.com/) authenticated (`gh auth login`) for read access — the scripts call `gh api` and never store a token themselves
- Windows: Kaspersky (tested on 21.26) and/or Windows Defender — both optional but recommended
- Linux / macOS: static checks only, which is fine because the sandbox there is already disposable

## Install

Doubao (Windows):

```powershell
.\scripts\install.ps1
# custom target: .\scripts\install.ps1 -Dest "D:\my-skills"
```

Doubao (Linux / macOS):

```bash
./scripts/install.sh
# custom target: ./scripts/install.sh ~/.doubao/agent_mode/workspace/.user_skills
```

Any other agent: copy `skills/github-safe-fetch/` into that agent's skill directory. The scripts are plain CLI tools, so nothing depends on a specific framework.

## Quick start

```bash
S=skills/github-safe-fetch/scripts/gh_safe.py

python "$S" doctor                       # which AV engine is actually usable?
python "$S" search "json formatter" --limit 5
python "$S" repo cli/cli --readme
python "$S" fetch jqlang/jq --asset jq-windows-amd64.exe
python "$S" inspect <item>               # archive listing, still no extraction
python "$S" list                         # what is in quarantine, how much space
python "$S" purge --all                  # verified cleanup
```

Every command prints JSON, so an agent can chain it without scraping prose.

## Reading a verdict

| Verdict | Meaning | What to do |
| --- | --- | --- |
| `PASS` | inert data (text / image / media / document), nothing suspicious | read it, `export` it |
| `REVIEW` | executable, script, archive or unknown binary; or medium-severity finding | explain the risk, let the user decide, run only in a disposable VM |
| `BLOCK` | download-and-execute, AV tampering, persistence, credential theft, ransomware markers, zip-slip, or antivirus detection | stop; report why |

## Safety model

1. **Domain whitelist** — `github.com`, `*.githubusercontent.com`, `codeload`; redirects are re-checked.
2. **One write location** — every byte lands under `%LOCALAPPDATA%\doubao-github-sandbox` (override with `DOUBAO_GITHUB_SANDBOX`); anything else is refused.
3. **Static inspection before use** — keyword rules, archive manifest checks, zip-bomb ratio, double extensions.
4. **Engine cross-check** — Kaspersky report parsing (per-hit lines, not the unreliable counters), Defender fallback, and a "file vanished during scan" signal that means the real-time shield already ate it.
5. **No execution, no install, no auto-extract** — extracting an archive yields inert files only.

## Known limitations

- Home-edition Kaspersky does not accept `/A:` on `avp.com`; the scan uses "ask after scan", so the report's `Total detected` stays 0 and the parser reads per-hit lines instead.
- Kaspersky self-defence or password protection makes `avp.com` refuse to run; the skill then reports `av.status = unavailable` rather than pretending the file is clean.
- Doubao's own AppData tree rejects file deletion, so the quarantine lives outside it and `purge` verifies every removal instead of claiming success.
- GitHub's unauthenticated API is rate-limited; the scripts rely on `gh` being logged in.

## Layout

```
skills/github-safe-fetch/
├── SKILL.md              # trigger description + workflow for the agent
├── agents/               # UI metadata for Doubao / OpenAI-style skill panels
├── references/rules.md   # what each detection rule means, and known false positives
└── scripts/
    ├── gh_safe.py        # CLI: browse, fetch, quarantine, export, purge
    └── scanner.py        # static engine + Kaspersky/Defender integration
scripts/                  # installers for Doubao skill directories
```

## Porting to another agent

`SKILL.md` frontmatter is the trigger contract; `agents/*.yaml` is panel metadata. For agents without a skill system, point the tool description at `SKILL.md` and let the model call `gh_safe.py` directly — it is a normal CLI with JSON output.

## License

MIT
