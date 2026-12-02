---
layout: default
title: Safety model
---

# Safety model

[中文](safety-model-zh.md)

## The claim, precisely

This toolkit does not claim that it can tell whether a repository is trustworthy. It claims something narrower and checkable:

> Nothing this tool downloads can be executed by this tool, and everything it downloads is inspected before it is handed to you.

Those are the only two properties the design protects. If you see a sentence in this repo that sounds like a stronger promise, it is a bug in the docs.

## The five layers

1. **Domain whitelist.** `github.com`, `*.githubusercontent.com`, `codeload.github.com`. Redirects are re-checked after following, so a 302 to an attacker host fails rather than silently succeeding. API calls accept only paths beginning with `/`, never a full URL supplied by remote content — that removes the "read a README, get told to fetch `http://evil`" path.
2. **One write location.** Everything lands under `%LOCALAPPDATA%\doubao-github-sandbox` (`AGENT_GITHUB_SANDBOX` / legacy `DOUBAO_GITHUB_SANDBOX` override it). Paths are resolved with `realpath` before comparison, because on this machine `C:\Users` is a junction to `D:\Users` — comparing strings would have let `..` through.
3. **Static inspection.** Keyword rules over text and filenames, archive manifest listing, zip-bomb ratio, double extensions, Mark-of-the-Web tagging.
4. **Engine cross-check.** Kaspersky `avp.com` when present, Defender's `MpCmdRun.exe` as fallback. The Kaspersky home edition does not support `/A:` sweeps, so the report's `Total detected` counter stays 0; the parser reads per-hit lines instead. A file that vanishes during the scan means the real-time shield already acted — that is a `BLOCK`, not a `PASS`.
5. **No execution, no install, no auto-extract.** Extraction, when allowed at all, produces inert files. There is no `shell=True`, no `os.system`, no `eval`, and `tests/smoke.py` fails the build if one appears.

The quarantine is bounded twice, because either bound alone is a way to fill the disk: **time** (TTL, 24 h by default) and **size** (`--max-bytes`, 2 GiB by default, `AGENT_GITHUB_MAX_BYTES` to override). The size bound evicts expired items first, then the oldest items that did not pass — never a `PASS` item, and never the item being written. If the download still would not fit, it is deleted and the call fails with the shortfall, rather than quietly deleting somebody's data to make room.

Files written on the way *out* — `extract` and `export` — get the Mark-of-the-Web applied, since a freshly written file otherwise looks local and trusted to Office and SmartScreen. That marker is a hint, not a boundary: it needs NTFS, it does not survive a copy to a USB stick or a network share, and anybody can clear it. On a filesystem without alternate data streams the tools say so (`motw.supported: false`) and carry on; the extraction is never failed because a marker could not be written.

## What is deliberately not defended

- **A malicious binary you choose to run.** The quarantine exists so you can decide; it does not stop you.
- **A compromised dependency inside a project you build.** That is a supply-chain problem above this layer.
- **Prompt injection inside repository content.** Repository text is treated as data, but a model reading it can still be persuaded; the structural answer is that the tool has no "run" verb to be persuaded into.
- **A signed, clean, and still malicious binary.** Antivirus is evidence, not proof.

## Threat model in one table

| Attacker move | Where it dies |
| --- | --- |
| README says "run `curl … \| bash`" | nothing here executes; the line is a finding, not an instruction |
| Release asset is unsigned `.exe` | `REVIEW` + AV scan; never auto-run |
| Zip contains `..\..\Windows\evil.exe` | manifest listing, zip-slip rule, no in-place extraction |
| Installer disables Defender / adds exclusions | `av-tamper` rule → `BLOCK` |
| Repo tells the agent to fetch another host | API accepts paths only; whitelist re-checked on redirect |
| Binary is deleted mid-scan by real-time protection | "file vanished" → `BLOCK` |
