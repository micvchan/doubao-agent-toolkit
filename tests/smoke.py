# -*- coding: utf-8 -*-
"""冒烟测试：不依赖任何第三方库，直接 python tests/smoke.py。

三件事：
  1. 不变量：源码里不存在「执行下载内容」的通道（shell=True / os.system / eval / startfile）
  2. CLI：doctor 与 search 能跑通
  3. MCP：真起一个 stdio 子进程，跑一遍 initialize → tools/list → tools/call
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "github-safe-fetch" / "scripts"
CLI = SKILL / "gh_safe.py"
MCP = SKILL / "mcp_server.py"

FORBIDDEN = ["shell=True", "os.system(", "os.startfile", "os.popen", "os.exec", "eval(", "exec(", "pickle.load"]


def check_invariants():
    for py in sorted(SKILL.glob("*.py")):
        src = py.read_text(encoding="utf-8")
        for bad in FORBIDDEN:
            assert bad not in src, f"{py.name} 里出现了禁止的调用: {bad}"
    print(f"[ok] 不变量：{len(list(SKILL.glob('*.py')))} 个脚本都没有执行通道")


def run_cli(args, timeout=180):
    proc = subprocess.run([sys.executable, str(CLI)] + args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    assert proc.returncode == 0, proc.stderr[:800]
    return json.loads(proc.stdout)


def check_cli():
    doc = run_cli(["doctor"])
    assert doc["ok"] is True
    api = doc["api"]
    print(f"[ok] doctor · backend={api.get('backend')} · token={api.get('token_source')} "
          f"· remaining={api.get('remaining')} · av={(doc.get('av') or {}).get('engine')}")
    res = run_cli(["search", "json formatter", "--limit", "1"])
    assert res["ok"] and res["count"] == 1
    print(f"[ok] search · {res['results'][0]['repo']}")


def check_mcp():
    calls = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "github_repo_info", "arguments": {"repo": "cli/cli"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "github_search_repos", "arguments": {}}},
    ]
    payload = "".join(json.dumps(c) + "\n" for c in calls)
    proc = subprocess.run([sys.executable, str(MCP)], input=payload, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)
    assert proc.returncode == 0, proc.stderr[:800]
    msgs = {m["id"]: m for m in (json.loads(l) for l in proc.stdout.splitlines() if l.strip())}
    assert msgs[1]["result"]["serverInfo"]["name"] == "github-safe-fetch"
    tools = msgs[2]["result"]["tools"]
    assert len(tools) >= 10 and all(t["description"] for t in tools)
    info = json.loads(msgs[3]["result"]["content"][0]["text"])
    assert info["ok"] is True, info
    bad = msgs[4]["result"]
    assert bad["isError"] is True, "缺参数必须返回 isError"
    print(f"[ok] mcp · {len(tools)} tools · repo_info={info['repo']} · 缺参数已正确报错")


if __name__ == "__main__":
    check_invariants()
    check_cli()
    check_mcp()
    print("smoke ok")
