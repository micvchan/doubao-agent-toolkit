---
layout: default
title: How we answer issues
---

**English** | [中文](issue-triage-zh.md)

# How we answer issues

This page is for us, not for you: what state every issue has to end in, and what a reply has to contain.

## Three legitimate endings

1. **Fixed** — with a commit, a version, and a way to verify it.
2. **An actionable workaround** — we are not changing this (yet), but there is a path, and the steps are written out.
3. **Explicitly not fixing** — with the reason (design trade-off, out of scope, upstream problem we cannot route around).

**"Please provide more information" is not allowed as a whole round of reply.** If something is genuinely missing, locate what can be located first, then ask the one specific question.

## The three-part reply

### 1. Attribution

Where the symptom lands on our side — command, argument, module, rule, code path. If it is ambiguous, name the fork:

> A `REVIEW` on a plain `.txt` file is one of two things: something in the text matched a rule, or the antivirus engine reported on it. `scan` prints `findings[].rule` and `av.status` separately; that one call separates them.

Not acceptable: "this may be a false positive" or "check your antivirus". They already know that.

### 2. The answer

Pick one, and make it concrete:

- **Fixed**: `Fixed in 0.4.1 (commit a1b2c3d). To verify: python tests\offline.py && python skills\github-safe-fetch\scripts\gh_safe.py scan <item>`
- **Work around it like this**: an exact command they can paste
- **This is intended / won't fix**: why, and what to do instead

### 3. What we need from them — only if actually needed

Specific, answerable in one go:

- Good: paste the full JSON of `doctor`
- Good: paste `findings` from the `fetch` output, with the file name
- Bad: provide more logs
- Bad: check your environment

## The evidence block

Every reply that discusses a specific download carries exactly one evidence block, and it is **generated, not written by hand**:

```powershell
python skills\github-safe-fetch\scripts\gh_safe.py report <item> --out report.md --markdown
```

`report` fills in source, size, SHA-256, the integrity conclusion (`source: pinned` / `api-digest` / `none`), AV status with its `detail`, expiry, and findings with samples truncated to 120 characters. Paste it as it comes out. A hand-written summary reliably drops the two lines a reporter most needs — `source: none` and the AV `detail` — and those are exactly the lines that decide whether our claim means anything.

Three rules for the block:

- **`source: none` stays visible.** It means nobody declared a digest; the hash is our own arithmetic on bytes we just downloaded, not a verification against anyone's statement.
- **`expired: true` is not a report.** Fetch again first. A report of stale evidence is worse than saying "let me re-pull it".
- **When there is no item** (already purged, or the reporter only has remote data), say so and ask for `doctor` plus the `fetch` JSON. Do not reconstruct a report from memory.

## Their blocker becomes our work item

The important rule on this page.

- If they are blocked by **something we can change** — a rule that fires on legitimate code, a confusing verdict, an error message that hides the cause — **fix our side first, then reply.** Do not make them route around our defects.
- If they are blocked by **their environment** (antivirus policy, a locked-down company machine, permissions) — give the exact check, and say what to send back if it still fails.
- If they report a bug **we cannot reproduce** — state what we tried, what we got, and where it diverged. Show the uncertainty instead of denying it.

## The triage ledger

`%LOCALAPPDATA%\doubao-agent-toolkit\_State\issues\TRIAGE.md` — one row per issue: number, type, what it blocks, our answer, state (`pending` → `located` → `fixed-unverified` → `fixed` / `wontfix`), and whether it has been replied to.

`sync-issues.ps1` creates it once and appends new rows; anything already filled in is never overwritten. Issue bodies are other people's words, not project source, so they live outside the repository and are never committed.

## Never

- "Should work" or "in theory" — if it was not verified, say it was not verified.
- "Out of scope" without an alternative path.
- A time estimate, unless it ships today.
- Quoting the reporter's private paths or usernames back at them.
- Calling a disabled feature a fix.
- Claiming a host adapter was tested. Ten of the eleven are `docs-only`; say so.

## Commands

```powershell
.\sync-issues.ps1
.\sync-issues.ps1 -Reply 12 -BodyFile .\reply.md -AiDrafted
.\sync-issues.ps1 -Close 12 -Body "Fixed in 0.4.1" -AiDrafted
python skills\github-safe-fetch\scripts\gh_safe.py report <item> --out report.md --markdown
```
