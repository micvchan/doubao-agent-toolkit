---
title: VirusTotal lookup (optional)
layout: default
---

# VirusTotal lookup (optional)

A second opinion on a file that already has a SHA-256. Off by default, and it only
ever sends the hash — the file never leaves the machine.

## Why it is off by default

Two reasons, neither of them technical.

**The key is yours.** There is no shared key in this repo and there never will be.
A free VirusTotal key allows 500 requests per day and 4 per minute, and the terms
forbid commercial use, forbid "business workflows that do not contribute new
files", forbid running several accounts to get around the quota, and state that a
violation means a permanent ban. A public tool cannot decide that on your behalf;
you decide it by turning the feature on.

**The terms are about what you send.** This is why the module has no upload path
at all — not "disabled by default", absent. Submitting a file to VirusTotal puts it
in front of the community and VirusTotal's partners. Many files an agent is asked
about are private builds, internal tools, or unreleased code. Uploading one is a
disclosure, not a scan.

## Turning it on

```powershell
$env:VT_API_KEY = "…"          # or VIRUSTOTAL_API_KEY
gh_safe.py scan <item> --vt    # one-off key: --vt-key "…"
```

In MCP there is no key parameter on purpose — the key stays in the environment,
never in a tool call that might be logged. Pass `vt: true` to `github_download`,
`github_scan_path` or `github_report` and the server reads `VT_API_KEY` itself.

## Reading the answer

| What you see | What it means |
| --- | --- |
| `found: false` | VirusTotal has never seen this hash. Nobody reported it — that is **not** the same as clean. New builds, private builds and large files are usually missing. |
| `detected: 0` | Every engine that has the file says nothing. Still only "no known problem", never "safe". |
| `detected: 3` | Recorded verdicts, summed up. The label is a cluster name, not a diagnosis. |
| error `429` | Quota. `retry_after_s` carries what the API said; the tool returns instead of blocking. |
| error `401` / `403` | The key is wrong, or not entitled to this endpoint. |

`detected` counts engines whose category is `malicious`. `suspicious` is shown in
`stats` but not counted — an engine flagging "might be packed" is not a detection,
and pretending otherwise makes the number meaningless.

## What it does not change

Nothing about the verdict. A `PASS` with a clean VirusTotal result is still a
`PASS` that only means "no known problem, do not run it". A `BLOCK` stays a
`BLOCK` even if every engine shrugs. The lookup is a third-party opinion attached
to the report, not a gate.

That is on purpose: if a networked third party could raise or lower the local
verdict, then whoever controls that third party controls the verdict.

## What is not attempted

- **No uploads**, ever, for any file size or reason.
- **No sample download.** Premium only; also a fine way to acquire malware.
- **No VT-only metadata** (first submission time, ITW downloads, whitelisting).
  Premium fields are not requested, so the output is the same for everyone.

## Rule of thumb

Use it when someone hands you a binary and a hash, and asks "is this the thing
everyone is talking about?" — a hit is informative, a miss is not reassuring, and
either way the file still does not run.
