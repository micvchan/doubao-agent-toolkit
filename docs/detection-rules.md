---
layout: default
title: Detection rules
---

# Detection rules

[中文](detection-rules-zh.md)

23 rules, all in `scanner.py`'s `RULES`. Two entry points share them: `text_findings()` scans a whole text blob, `scan_added_lines()` scans only `+` lines and keeps the line numbers. Adding a rule covers both — there is no second copy to forget.

The full per-rule notes, including the false-positive boundaries, live in [`references/rules.md`](https://github.com/micvchan/doubao-agent-toolkit/blob/main/skills/github-safe-fetch/references/rules.md). This page is the index.

## Critical

| Rule | Catches |
| --- | --- |
| `av-tamper` | `AmsiUtils`, `amsiInitFailed`, `Set-MpPreference … Disable`, `Add-MpPreference … ExclusionPath`, `DisableRealtimeMonitoring`, `WinDefend` |
| `ransom` | `vssadmin delete shadows`, `wbadmin delete catalog/backup`, `bcdedit … recoveryenabled no`, `cipher /w` |
| `cred-theft` | browser `Login Data` / `cookies.sqlite` / `wallet.dat` / `Local State`, `NTDS.dit`, `SAM`, `lsass`, `mimikatz`, `DPAPI` |
| `destructive` | `rm -rf /`, `format X:`, `del /f/s/q`, `Remove-Item -Recurse -Force C:\` |

## High

`ps-iex` (dynamic string execution), `ps-encoded` (base64 `-enc` commands), `ps-download` (`DownloadString` / `WebClient` / `Invoke-RestMethod -OutFile`), `ps-bypass` (`-ExecutionPolicy Bypass`), `lolbin` (`certutil -decode`, `bitsadmin /transfer`, `mshta http`, `regsvr32 scrobj`, `rundll32 javascript:`, `wmic … call create`), `download-exec` (`curl … | sh`), `sched-persist`, `reg-run`, `wmi-persist`, `svc-install`, `keylog`, `uac-bypass`.

## Medium

`ps-hidden` (hidden window / `RunAs`), `dyn-eval` (`eval(`, `exec(`, `os.system`, `subprocess … shell=True`, `child_process`), `b64-blob` (a single 220+ char base64 run).

## Low

`net-raw` (hard-coded `ip:port`, `.onion`, `pastebin.com`, `transfer.sh`, `tmpfiles.org`), `hidden-attr` (`attrib +h +s`), `enc-archive` (password-protected 7z / `ZipFile` password), `sh-redirect` (`> /etc/cron`, `authorized_keys`).

## Capability is not the same as intent

The same 23 rules read as two kinds:

- **Capability** — what the code *can* do: `ps-iex`, `ps-download`, `dyn-eval`, `sched-persist`, `svc-install`, `enc-archive` and friends. Ordinary tools use these every day.
- **Indicator** — *why* it would: `av-tamper`, `cred-theft`, `ransom`, `b64-blob`, `keylog`, `uac-bypass` and friends.

Both kinds in one file: the capability hits step up a level, because that is what assembling a chain looks like. Capability without any indicator: step down one level, and say so in `notes`. Indicator alone: unchanged. A step down never makes anything safe — `script` / `binary` / `archive` still land on `REVIEW` at minimum, and an antivirus verdict still vetoes with `BLOCK`.

## What the rules cannot see

- **Compiled logic.** A rule matches text. A packed binary, or a script whose payload is decoded at runtime past the first stage, gives you nothing but a `b64-blob` hint.
- **Intent.** `Set-MpPreference -ExclusionPath` in a corporate deployment script is legitimate; the rule still fires, because the cost of a false positive is one conversation and the cost of a false negative is the machine.
- **Anything after the first stage.** `download-exec` catches the pipe; it cannot see what the script at the other end does. That is what the quarantine and `REVIEW` are for.
