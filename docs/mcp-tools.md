---
layout: default
title: MCP tools
---

# MCP tools

[中文](mcp-tools-zh.md)

15 tools, stdio JSON-RPC, standard library only — no `pip install mcp`. Every tool forwards to `gh_safe.py` as a subprocess, so the safety boundary stays in one file and a second entry point cannot drift.

Returns: `content[0].text` is always JSON. `{"ok": false, …}` becomes `isError: true`, which most clients show as a failed call rather than as data — deliberate, so a refusal is not mistaken for a result.

## Read-only (touches nothing on disk)

| Tool | Arguments | Returns |
| --- | --- | --- |
| `github_doctor` | — | transport, token source, remaining quota, AV engine |
| `github_search_repos` | `query`, `limit` | repositories |
| `github_repo_info` | `repo`, `readme` | metadata, optional README; `renamed` + `moved_to` when the name redirects |
| `github_list_tree` | `repo`, `path`, `ref` | directory listing |
| `github_read_file` | `repo`, `path`, `ref` | file text |
| `github_read_diff` | `pr` \| `commit` \| `compare`, `require_signature`, `strict_deps` | changed files, added-line findings with line numbers, commit signature status, dependency-manifest changes, verdict |
| `github_list_releases` | `repo` | releases with asset sizes and URLs |

`github_read_diff` takes exactly one of `pr`, `commit` (SHA or `latest`), `compare` (`A...B`). Body text is not scanned: the finding is about code that would run, and a changelog is prose. Adding `require_signature` turns an unverified commit into at least `REVIEW` — a signature proves who signed, not that the code is safe.

It also returns `dependencies`: which manifests changed, which packages appeared, which changed version, which loosened a pinned version, which line resolves from a non-official host, and whether a newly added name is one edit away from a name removed in the same change. None of that moves the verdict unless `strict_deps` is set — a deliberate default, because swapping `requests` for `httpx` is a refactor, and a parser cannot tell intent from a typo.

## Quarantine only (writes inside the sandbox)

| Tool | Arguments | Notes |
| --- | --- | --- |
| `github_download` | `repo`, `asset` \| `path`, `ref`, `sha256`, `ttl_minutes`, `max_bytes`, `vt` | lands in the sandbox, Mark-of-the-Web set, scanned; a digest mismatch deletes the file and returns `BLOCK`; over the size cap the call fails with code 3 |
| `github_inspect_archive` | `item` | manifest listing; no extraction |
| `github_extract_lazy` | `item` | extracts only inert files, refuses executables, marks each output with Mark-of-the-Web |
| `github_export` | `item`, `dest` | copy out, after a verdict; expired items are refused; each copy gets the marker |
| `github_scan_path` | `target`, `vt` | rescan an already-downloaded item, or any local path |
| `github_report` | `item`, `write_to`, `markdown_file`, `vt` | one item as a conclusion: source, integrity, AV, findings, expiry, plus pasteable Markdown |
| `github_sandbox_list` | — | what is in quarantine, how much space, which items expired |
| `github_sandbox_purge` | `all` \| `item`, `expired` | verified removal, per file; `expired` clears only expired items |

## Bounds on the quarantine

Two limits, because either one alone leaves a way to fill the disk:

| Limit | Default | Set by |
| --- | --- | --- |
| Time — when an item stops being exportable | 24 h | `ttl_minutes`, `AGENT_GITHUB_TTL_MIN` |
| Size — how much the sandbox may hold | 2 GiB | `max_bytes`, `AGENT_GITHUB_MAX_BYTES` |

The size cap evicts in a fixed order: expired items first, then the oldest items that did not pass. A `PASS` item is never evicted and neither is the item currently being written — so a download that cannot fit is refused (error code 3, with `need_bytes`) instead of making room by deleting something the agent was about to hand over. `github_sandbox_list` reports `total_bytes` against `max_bytes`.

`github_extract_lazy` and `github_export` write new files, and new files look local to Windows — Office opens them without Protected View. Both therefore apply the Mark-of-the-Web (`Zone.Identifier`, `ZoneId=3`, `HostUrl` pointing at the original raw URL) and report it as `motw`. It is a hint, not a boundary: NTFS only, lost on a USB stick or network share, and trivially cleared. On a filesystem without alternate data streams the result says `supported: false` and the extraction still succeeds.

## Client wiring

Any MCP client that can spawn a stdio server:

```json
{
  "mcpServers": {
    "github-safe-fetch": {
      "command": "C:/path/to/python/python.exe",
      "args": ["C:/path/to/skills/github-safe-fetch/scripts/mcp_server.py"],
      "env": { "GH_TOKEN": "…" }
    }
  }
}
```

Paths with spaces must be written with forward slashes (or escaped) — JSON and TOML both choke on a bare Windows path. Without `GH_TOKEN` the server still works on anonymous quota: 60 requests an hour, which search-heavy sessions exhaust quickly.

Per-host specifics — Claude Code, Codex, Gemini CLI, Cursor, Windsurf, Cline, Continue, VS Code/Copilot, Claude Desktop, Cherry Studio, Doubao — are in the [Hosts](hosts.md) page and in `integrations/`.

## `vt` — optional third-party lookup

`vt: true` on `github_download`, `github_scan_path` or `github_report` sends the file's SHA-256 to VirusTotal and attaches the multi-engine result to the manifest and the report.

There is **no key parameter**, on purpose: the server reads `VT_API_KEY` (or `VIRUSTOTAL_API_KEY`) from its own environment, so a key never travels through tool arguments that a client may log. No key means no request — the tool reports that it could not look, and the verdict is untouched.

Only the hash is sent. The module has no upload path: submitting a file to VirusTotal publishes it to the community and its partners. Free-tier limits and terms (500/day, 4/min, no commercial use) make this the user's decision, not a default. Details: [VirusTotal](virustotal.md).
