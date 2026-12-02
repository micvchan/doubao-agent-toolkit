# -*- coding: utf-8 -*-
"""MCP（Model Context Protocol）stdio 服务器：把 github-safe-fetch 挂到任何支持 MCP 的 Agent 上。

设计上的一个硬选择：**所有动作都转发给 gh_safe.py 子进程**，这里不复制任何一条安全逻辑。
域名白名单、落点校验、大小上限、体检、导出放行规则只在 gh_safe.py 里存在一份，
因此不存在「MCP 这条路上少了某道检查」的可能。

传输：JSON-RPC 2.0，一行一条消息（MCP stdio 规范）。stdout 只放协议消息，日志一律写 stderr。
依赖：仅 Python 标准库，不需要 `pip install mcp`。

自测：python mcp_server.py --selftest
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

VERSION = "0.7.0"
PROTOCOL = "2025-06-18"
CORPUS_PROTOCOL = ("2024-11-05", "2025-03-26", "2025-06-18")
SCRIPT = Path(__file__).resolve().parent / "gh_safe.py"


def log(msg: str) -> None:
    print(f"[github-safe-fetch-mcp] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- 工具定义

def _tool(name, description, props, required, build):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": required,
            "additionalProperties": False,
        },
        "_build": build,
    }


def _build_download(a):
    argv = ["fetch"]
    if a.get("repo"):
        argv.append(str(a["repo"]))
    if a.get("path"):
        argv += ["--path", str(a["path"])]
    if a.get("asset"):
        argv += ["--asset", str(a["asset"])]
    if a.get("zip"):
        argv.append("--zip")
    if a.get("url"):
        argv += ["--url", str(a["url"])]
    if a.get("ref"):
        argv += ["--ref", str(a["ref"])]
    if a.get("name"):
        argv += ["--name", str(a["name"])]
    if a.get("max_mb"):
        argv += ["--max-mb", str(int(a["max_mb"]))]
    if a.get("sha256"):
        argv += ["--sha256", str(a["sha256"])]
    if a.get("ttl_minutes") is not None:
        argv += ["--ttl", str(int(a["ttl_minutes"]))]
    if a.get("max_bytes") is not None:
        argv += ["--max-bytes", str(a["max_bytes"])]
    if a.get("scan") is False:
        argv.append("--no-av")
    if a.get("vt"):
        argv.append("--vt")
    return argv


def _build_diff(a):
    argv = ["diff", str(a["repo"])]
    if a.get("pr"):
        argv += ["--pr", str(int(a["pr"]))]
    elif a.get("commit"):
        argv += ["--commit", str(a["commit"])]
    elif a.get("compare"):
        argv += ["--compare", str(a["compare"])]
    else:
        raise ValueError("pr / commit / compare 必须给一个")
    argv += ["--max-files", str(int(a.get("max_files", 20)))]
    if a.get("patch") is False:
        argv.append("--no-patch")
    if a.get("require_signature"):
        argv.append("--require-signature")
    if a.get("strict_deps"):
        argv.append("--strict-deps")
    return argv


TOOLS = [
    _tool(
        "github_doctor",
        "Self-check for a new machine: where downloads will land, which GitHub channel is in use "
        "(REST or gh CLI), remaining rate-limit budget, which antivirus engine can actually scan. "
        "Run this before the first download. 自检：隔离区位置、API 通道与配额、本机杀毒引擎。",
        {}, [], lambda a: ["doctor"],
    ),
    _tool(
        "github_search_repos",
        "Search GitHub repositories. Read-only, nothing is written to disk. 搜索仓库，不落盘。",
        {
            "query": {"type": "string", "description": "search keywords"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 8},
            "sort": {"type": "string", "enum": ["stars", "best"], "default": "stars"},
        },
        ["query"],
        lambda a: ["search", str(a["query"]), "--limit", str(int(a.get("limit", 8))),
                   "--sort", str(a.get("sort", "stars"))],
    ),
    _tool(
        "github_repo_info",
        "Repository overview: stars, license, default branch, last push, archived flag; optionally the README "
        "with static findings. 仓库概览（可带 README）。",
        {
            "repo": {"type": "string", "description": "owner/repo"},
            "readme": {"type": "boolean", "default": False},
        },
        ["repo"],
        lambda a: ["repo", str(a["repo"])] + (["--readme"] if a.get("readme") else []),
    ),
    _tool(
        "github_list_tree",
        "List the file tree of a repo with a risk class per file (data / script / binary / archive). "
        "目录树，每个文件带风险档。",
        {
            "repo": {"type": "string", "description": "owner/repo"},
            "ref": {"type": "string", "description": "branch or tag; default branch if omitted"},
            "path": {"type": "string", "description": "only list under this directory"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 2000, "default": 300},
        },
        ["repo"],
        lambda a: ["tree", str(a["repo"])] + (["--ref", str(a["ref"])] if a.get("ref") else [])
                  + (["--path", str(a["path"])] if a.get("path") else [])
                  + ["--limit", str(int(a.get("limit", 300)))],
    ),
    _tool(
        "github_read_file",
        "Read one text file over the API without touching disk, and return static findings for it. "
        "Binaries and archives are refused on purpose — download those into the sandbox instead. "
        "远程读文本文件，不落盘；二进制与压缩包会被拒绝。",
        {
            "repo": {"type": "string", "description": "owner/repo"},
            "path": {"type": "string", "description": "path inside the repo"},
            "ref": {"type": "string", "description": "branch or tag"},
            "max_bytes": {"type": "integer", "minimum": 1000, "maximum": 2000000, "default": 200000},
        },
        ["repo", "path"],
        lambda a: ["read", str(a["repo"]), str(a["path"])]
                  + (["--ref", str(a["ref"])] if a.get("ref") else [])
                  + ["--max-bytes", str(int(a.get("max_bytes", 200000)))],
    ),
    _tool(
        "github_read_diff",
        "See what a pull request, one commit, or a range of commits actually changed, and run the same "
        "malware rules on the ADDED lines only — so an update that sneaks in a download-and-run line, "
        "a disabled antivirus, or a new scheduled task is visible before you touch the release. "
        "Read-only, nothing is written to disk. Give exactly one of pr / commit / compare. "
        "看 PR / 提交改了什么，只扫新增行并给出 verdict。",
        {
            "repo": {"type": "string", "description": "owner/repo"},
            "pr": {"type": "integer", "description": "pull request number"},
            "commit": {"type": "string", "description": "commit SHA, or 'latest' for the newest commit"},
            "compare": {"type": "string", "description": "BASE...HEAD — tags, branches or SHAs"},
            "max_files": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            "patch": {"type": "boolean", "default": True,
                      "description": "false = findings and stats only, no patch text"},
            "require_signature": {"type": "boolean", "default": False,
                                  "description": "every commit must be signature-verified, else verdict is at least REVIEW"},
            "strict_deps": {"type": "boolean", "default": False,
                            "description": "treat a look-alike dependency swap or a non-official registry as a gate: verdict at least REVIEW"},
        },
        ["repo"],
        _build_diff,
    ),
    _tool(
        "github_list_releases",
        "List releases and their assets, tagging each asset with a risk class so an installer is obvious before "
        "any download. 列 release 与附件（附件已标风险档）。",
        {
            "repo": {"type": "string", "description": "owner/repo"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
        },
        ["repo"],
        lambda a: ["releases", str(a["repo"]), "--limit", str(int(a.get("limit", 5)))],
    ),
    _tool(
        "github_download",
        "Download a repo file, a release asset, a source zip, or an allow-listed URL into the isolated sandbox, "
        "then scan it. Returns verdict PASS / REVIEW / BLOCK. Nothing is ever executed, unpacked or installed. "
        "Give exactly one of path / asset / zip / url. Pass sha256 to pin the expected digest: a mismatch is "
        "BLOCK and the file is deleted, not scanned. ttl_minutes sets how long the item lives in the sandbox. "
        "下载到隔离区并体检，绝不执行；可用 sha256 钉死摘要、ttl_minutes 设定保留时长。",
        {
            "repo": {"type": "string", "description": "owner/repo (needed unless url is given)"},
            "path": {"type": "string", "description": "single file path inside the repo"},
            "asset": {"type": "string", "description": "release asset name (substring match allowed)"},
            "zip": {"type": "boolean", "description": "download the source archive"},
            "url": {"type": "string", "description": "direct link, must be a GitHub host"},
            "ref": {"type": "string", "description": "branch / tag; 'latest' for assets"},
            "name": {"type": "string", "description": "override the saved file name"},
            "max_mb": {"type": "integer", "minimum": 1, "maximum": 200, "default": 200},
            "sha256": {"type": "string", "description": "expected digest (64 hex, sha256: prefix ok)"},
            "ttl_minutes": {"type": "integer", "minimum": 0, "default": 1440,
                            "description": "sandbox lifetime in minutes; 0 = never expires"},
            "max_bytes": {"type": "string",
                          "description": "sandbox total cap, e.g. 500MB / 2GB / 0 = no cap; evicts expired then failed items"},
            "scan": {"type": "boolean", "default": True,
                     "description": "false = static rules only, skip the antivirus engine"},
            "vt": {"type": "boolean", "default": False,
                   "description": "also query VirusTotal by SHA-256 (needs VT_API_KEY; hash only, never uploads)"},
        },
        [],
        _build_download,
    ),
    _tool(
        "github_inspect_archive",
        "List what is inside a downloaded archive without extracting it: entries, executables, path traversal, "
        "compression bombs. 压缩包清单体检，不解包。",
        {"item": {"type": "string", "description": "sandbox item id or absolute path"}},
        ["item"],
        lambda a: ["inspect", str(a["item"])],
    ),
    _tool(
        "github_extract_lazy",
        "Extract only inert files (text, images, audio, video, documents) from a downloaded zip. "
        "Executables and scripts are never extracted — that is the design, not a bug. "
        "只解出惰性文件，可执行与脚本一律不解。",
        {"item": {"type": "string", "description": "sandbox item id or absolute path"}},
        ["item"],
        lambda a: ["extract", str(a["item"])],
    ),
    _tool(
        "github_export",
        "Copy files that passed as inert data (verdict PASS) out of the sandbox to a normal folder. "
        "Anything executable, or any item that did not pass, stays behind. "
        "把 PASS 的惰性文件复制出沙箱。",
        {
            "item": {"type": "string", "description": "sandbox item id or absolute path"},
            "dest": {"type": "string", "description": "destination directory"},
        },
        ["item", "dest"],
        lambda a: ["export", str(a["item"]), str(a["dest"])],
    ),
    _tool(
        "github_scan_path",
        "Re-scan a sandbox item or any local file/folder with the static rules and the antivirus engine. "
        "Read-only: it inspects, it does not clean or delete. 重扫条目或本地路径。",
        {
            "target": {"type": "string", "description": "sandbox item id or local path"},
            "scan": {"type": "boolean", "default": True,
                     "description": "false = static rules only"},
            "vt": {"type": "boolean", "default": False,
                   "description": "also query VirusTotal by SHA-256 (needs VT_API_KEY)"},
        },
        ["target"],
        lambda a: ["scan", str(a["target"])] + ([] if a.get("scan", True) else ["--no-av"])
                  + (["--vt"] if a.get("vt") else []),
    ),
    _tool(
        "github_report",
        "Turn one sandbox item into a self-contained conclusion: where it came from, its SHA-256 and whether it "
        "matched a declared digest, the antivirus result, every rule hit with a sample, the expiry time, and what "
        "the verdict allows. Returns JSON plus a Markdown block you can paste into an issue or hand to a human. "
        "把一个条目整理成可交付的结论（JSON + 可粘贴的 Markdown）。",
        {
            "item": {"type": "string", "description": "sandbox item id or absolute path"},
            "write_to": {"type": "string", "description": "optional file path to write the report to"},
            "markdown_file": {"type": "boolean", "default": False,
                              "description": "when write_to is set, write Markdown instead of JSON"},
            "vt": {"type": "boolean", "default": False,
                   "description": "refresh the VirusTotal lookup now (needs VT_API_KEY)"},
        },
        ["item"],
        lambda a: ["report", str(a["item"])]
                  + (["--out", str(a["write_to"])] if a.get("write_to") else [])
                  + (["--markdown"] if a.get("markdown_file") else [])
                  + (["--vt"] if a.get("vt") else []),
    ),
    _tool(
        "github_sandbox_list",
        "List what is currently in the sandbox, how much space it takes, and which items are past their TTL. "
        "看隔离区内容、占用与哪些条目已过期。",
        {}, [], lambda a: ["list"],
    ),
    _tool(
        "github_sandbox_purge",
        "Delete sandbox items. Verifies each deletion by reading the directory back and reports anything that "
        "could not be removed instead of claiming success. expired=true deletes only items past their TTL. "
        "清理隔离区，删不掉会如实报 failed；expired=true 只清过期条目。",
        {
            "all": {"type": "boolean", "default": False},
            "expired": {"type": "boolean", "default": False},
            "days": {"type": "integer", "minimum": 0, "default": 7},
        },
        [],
        lambda a: (["purge", "--all"] if a.get("all")
                   else (["purge", "--expired"] if a.get("expired")
                         else ["purge", "--days", str(int(a.get("days", 7)))])),
    ),
]

BY_NAME = {t["name"]: t for t in TOOLS}


# ---------------------------------------------------------------- 调 CLI

def run_cli(argv, timeout=600):
    env = dict(os.environ)
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT)] + argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env)
    raw = (proc.stdout or "").strip()
    try:
        return json.loads(raw), proc.returncode
    except Exception:
        return {"ok": False,
                "error": "gh_safe.py 的输出不是 JSON（可能崩了）",
                "stdout": raw[:1500],
                "stderr": (proc.stderr or "")[:1500],
                "exit": proc.returncode}, proc.returncode


def call_tool(name, args):
    spec = BY_NAME.get(name)
    if not spec:
        return {"content": [{"type": "text", "text": f"未知工具: {name}"}], "isError": True}
    args = args or {}
    missing = [k for k in spec["inputSchema"]["required"] if not args.get(k)]
    if missing:
        return {"content": [{"type": "text",
                             "text": f"缺少必需参数: {', '.join(missing)}"}], "isError": True}
    try:
        argv = spec["_build"](args)
    except Exception as exc:
        return {"content": [{"type": "text", "text": f"参数有误: {exc}"}], "isError": True}
    try:
        data, _rc = run_cli(argv)
    except subprocess.TimeoutExpired:
        return {"content": [{"type": "text",
                             "text": f"超时：{name} 超过 600 秒，可能卡在杀毒扫描或网络上"}],
                "isError": True}
    return {
        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
        "isError": bool(isinstance(data, dict) and data.get("ok") is False),
    }


# ---------------------------------------------------------------- 协议

def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def handle(msg):
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        want = params.get("protocolVersion")
        return _ok(mid, {
            "protocolVersion": want if want in CORPUS_PROTOCOL else PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "github-safe-fetch", "version": VERSION},
            "instructions": (
                "GitHub access that cannot hurt the local machine. Browsing tools are read-only and never "
                "touch disk; github_download puts everything into an isolated sandbox and scans it. "
                "Nothing downloaded is ever executed, installed or auto-unpacked by this server. "
                "Respect the verdict: PASS = inert data, REVIEW = executable/script/archive, explain the risk "
                "and let the user decide, BLOCK = stop. Do not claim 'clean' when av.status is not 'clean'."
            ),
        })
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        tools = [{k: v for k, v in t.items() if not k.startswith("_")} for t in TOOLS]
        return _ok(mid, {"tools": tools})
    if method == "tools/call":
        return _ok(mid, call_tool(params.get("name"), params.get("arguments")))
    if method == "resources/list":
        return _ok(mid, {"resources": []})
    if method == "prompts/list":
        return _ok(mid, {"prompts": []})
    if method == "logging/setLevel":
        return _ok(mid, {})
    if mid is None:
        return None
    return _err(mid, -32601, f"未实现的方法: {method}")


def serve():
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    log(f"ready · {len(TOOLS)} tools · sandbox 由 gh_safe.py 决定")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            print(json.dumps(_err(None, -32700, f"JSON 解析失败: {exc}")), flush=True)
            continue
        batch = msg if isinstance(msg, list) else [msg]
        for one in batch:
            try:
                resp = handle(one)
            except Exception as exc:  # 单个请求炸了不能拖垮整条会话
                resp = _err(one.get("id") if isinstance(one, dict) else None, -32603, f"{type(exc).__name__}: {exc}")
            if resp:
                print(json.dumps(resp, ensure_ascii=False), flush=True)


def selftest():
    for name in ("initialize", "tools/list", "ping"):
        resp = handle({"jsonrpc": "2.0", "id": 1, "method": name, "params": {}})
        assert resp and "result" in resp, name
    tools = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert len(tools) == len(TOOLS)
    for t in tools:
        assert t["inputSchema"]["type"] == "object" and t["description"]
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert handle({"jsonrpc": "2.0", "id": 3, "method": "nope"}).get("error")
    bad = call_tool("github_search_repos", {})
    assert bad["isError"], "缺参数必须报错"
    data, _ = run_cli(["doctor"])
    assert data.get("ok") is True, data
    print(f"selftest ok · {len(TOOLS)} tools · doctor backend={data.get('api', {}).get('backend')}")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        serve()
