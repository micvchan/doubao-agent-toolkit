# doubao-agent-toolkit — wiki

[简体中文](Home.zh-CN)

> Status: Doubao is the only path tested here (install, scan, MCP, smoke all green). The ten other host adapters are written against vendor docs and were **not run** in this repo — they are marked `docs-only` everywhere.

`github-safe-fetch` lets an agent read from GitHub and pull a release into a quarantine directory, with static rules and a real antivirus scan, and with **no code path that can run what it downloaded**.

## Start here

- [Safety model](Safety-model) — what the boundary actually is, and what it is not.
- [Verdicts](Verdicts) — `PASS` / `REVIEW` / `BLOCK`, and what each one does not promise.
- [Detection rules](Detection-rules) — every rule, what it catches, and where it produces false positives.
- [MCP tools](MCP-tools) — 14 tools, all read-only or quarantine-only, with client setup.
- [Hosts](Hosts) — eleven adapters, one per host, each using that host's own mechanism.

## The one-paragraph version

An agent asked to "install that tool from GitHub" will happily download an unsigned `.exe` and run it. The usual defence is a prompt that says "be careful", which is not a defence. This repo moves the decision down a layer: the tool can read anything, it can write only into one quarantine directory, it inspects before it hands anything over, it never extracts archives in place, and it has no verb for "execute". A verdict is a claim about evidence, not a promise about safety.

## Where the code lives

| Path | What |
| --- | --- |
| `skills/github-safe-fetch/scripts/gh_safe.py` | the CLI; the only place the boundary is implemented |
| `skills/github-safe-fetch/scripts/ghapi.py` | transport: REST first, `gh` fallback, token resolution |
| `skills/github-safe-fetch/scripts/mcp_server.py` | stdio MCP server, forwards to the CLI |
| `skills/github-safe-fetch/scripts/scanner.py` | static rules + Kaspersky / Defender integration |
| `integrations/` | per-host adapters and the installer |

## Contributing

`CONTRIBUTING.md` in the repo. Short form: the safety boundary keeps one implementation, no execution path is ever added, docs are bilingual, and "I did not test it" is a required sentence when true.
