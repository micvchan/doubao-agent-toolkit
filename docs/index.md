---
layout: default
title: doubao-agent-toolkit
---

**English** | [中文](index-zh.md)

# doubao-agent-toolkit

Let an AI agent use open source from GitHub **without handing your machine to whoever wrote the latest one-line installer**.

> Status: Doubao is the only path tested here (install, scan, MCP, smoke all green). The ten other host adapters are written against vendor docs and were **not run** in this repo — they are marked `docs-only` everywhere.

`github-safe-fetch` lets an agent search, read and download from GitHub into a quarantine directory, with static rules and a real antivirus scan, and with **no code path that can run what it downloaded**.

> Built together with an AI agent, openly: see [Who wrote this](https://github.com/micvchan/doubao-agent-toolkit#who-wrote-this) in the README.

## Start here

- [Install](install.md) — three ways in, including one prompt that has the AI do it.
- [Safety model](safety-model.md) — what the boundary actually is, and what it is not.
- [Verdicts](verdicts.md) — `PASS` / `REVIEW` / `BLOCK`, and what each one does not promise.
- [VirusTotal](virustotal.md) — the optional hash lookup: off by default, your key, hash only, never uploads.
- [Detection rules](detection-rules.md) — all 23 rules, what they catch, where they produce false positives.
- [MCP tools](mcp-tools.md) — 15 tools, all read-only or quarantine-only, with client setup.
- [Hosts](hosts.md) — eleven adapters, one per host, each using that host's own mechanism.
- [How we answer issues](issue-triage.md) — what state every issue ends in, and what a reply must contain.

## The one-paragraph version

An agent asked to "install that tool from GitHub" will happily download an unsigned `.exe` and run it. The usual defence is a prompt that says "be careful", which is not a defence. This repo moves the decision down a layer: the tool can read anything, it can write only into one quarantine directory, it inspects before handing anything over, it never extracts archives in place, and it has no verb for "execute". A verdict is a claim about evidence, not a promise about safety.

## Where the code lives

| Path | What |
| --- | --- |
| `skills/github-safe-fetch/scripts/gh_safe.py` | the CLI; the only place the boundary is implemented |
| `skills/github-safe-fetch/scripts/ghapi.py` | transport: REST first, `gh` fallback, token resolution |
| `skills/github-safe-fetch/scripts/mcp_server.py` | stdio MCP server, forwards to the CLI |
| `skills/github-safe-fetch/scripts/scanner.py` | static rules + Kaspersky / Defender integration |
| `skills/github-safe-fetch/scripts/deps.py` | reads a diff for dependency-manifest changes (added, replaced, loosened, non-official source) |
| `skills/github-safe-fetch/scripts/vt.py` | optional VirusTotal hash lookup; no upload path exists |
| `skills/github-safe-fetch/scripts/motw.py` | Mark-of-the-Web on extract/export; reports unsupported instead of faking it |
| `integrations/` | per-host adapters and the installer |
| `tests/offline.py` | the network-free half of the smoke test; what CI runs |

## Working in this repo

```powershell
python tests\offline.py          # no network
python tests\smoke.py            # needs GitHub reachability
.\sync-issues.ps1                # pull issues, append to the triage ledger
.\publish-wiki.ps1               # sync docs/*.md into the wiki
```

Edit `docs/` and publish to the wiki — do not edit wiki pages directly, they are generated.


