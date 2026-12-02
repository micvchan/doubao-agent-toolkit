# -*- coding: utf-8 -*-
"""Optional VirusTotal lookup — hash only, never uploads.

Design constraints, in order of importance:

1. **Look up by hash. Never upload.** Submitting a file to VirusTotal makes it
   available to the VirusTotal community and its partners. Many files an agent is
   asked about are private builds or unreleased tools; uploading them is a
   disclosure, not a scan. This module has no upload path — not "disabled by
   default", absent.
2. **Off unless the user turned it on.** No key in the environment means no
   request. `--vt` plus a key, or nothing happens.
3. **The key is the user's.** Free keys are limited to 500 requests/day and 4
   requests/minute, and the terms forbid commercial use and "business workflows
   that do not contribute new files". So this is a personal-judgement aid, not a
   product feature, and the output says so.
4. **"Nobody reported it" is not "clean".** A 404 means VirusTotal has never seen
   this hash. That is the absence of evidence, and the wording carries it.

Free-tier metadata only: `last_analysis_stats`, per-engine verdicts, names, size,
first/last submission dates. Downloading samples and VT-only metadata are premium
and are not attempted.
"""

import json
import os
import time
import urllib.error
import urllib.request

API = "https://www.virustotal.com/api/v3/files/"
KEY_ENV = ("VT_API_KEY", "VIRUSTOTAL_API_KEY")
RATE_PER_MIN = 4
TIMEOUT = 30

_last_call = [0.0]


def api_key(explicit=None):
    if explicit:
        return str(explicit).strip()
    for name in KEY_ENV:
        val = os.environ.get(name, "").strip()
        if val:
            return val
    return ""


def _throttle():
    """进程内守 4 次/分钟的节奏；跨进程不共享，这一层只保证单次扫描不作恶。"""
    gap = 60.0 / RATE_PER_MIN
    waited = time.time() - _last_call[0]
    if waited < gap:
        time.sleep(gap - waited)
    _last_call[0] = time.time()


def lookup(sha256: str, key: str = "", throttle: bool = True) -> dict:
    """按 sha256 查报告。返回的 dict 里不含任何「安全/不安全」的断言。"""
    digest = (sha256 or "").strip().lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        return {"ok": False, "error": "需要 64 位十六进制的 sha256"}

    key = api_key(key)
    if not key:
        return {
            "ok": False,
            "error": "没有 VirusTotal key",
            "hint": "设置 VT_API_KEY（或 VIRUSTOTAL_API_KEY），或用 --vt-key 传一次性的 key",
        }

    if throttle:
        _throttle()

    req = urllib.request.Request(
        API + digest,
        headers={"x-apikey": key, "accept": "application/json", "user-agent": "github-safe-fetch/0.7"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {
                "ok": True, "found": False, "sha256": digest,
                "note": "VirusTotal 没见过这个哈希：这是「没人报过」，不是「干净」。"
                        "新编译、私有构建、或体积大的文件常常查不到",
            }
        if exc.code == 401:
            return {"ok": False, "error": "VirusTotal 拒绝了这把 key（401）"}
        if exc.code == 403:
            return {"ok": False, "error": "这把 key 无权访问该接口（403）"}
        if exc.code == 429:
            retry = (exc.headers or {}).get("Retry-After", "")
            return {"ok": False, "error": "触发 VirusTotal 限额（429）",
                    "retry_after_s": retry,
                    "hint": "免费档 4 次/分钟、500 次/天；等一会儿再查"}
        return {"ok": False, "error": f"VirusTotal 返回 {exc.code}"}
    except Exception as exc:  # 网络层
        return {"ok": False, "error": f"连不上 VirusTotal：{str(exc)[:120]}"}

    data = body.get("data") or {}
    attrs = data.get("attributes") or {}
    stats = attrs.get("last_analysis_stats") or {}
    results = attrs.get("last_analysis_results") or {}

    hits = []
    for engine, item in results.items():
        if (item or {}).get("category") == "malicious":
            hits.append({"engine": engine, "name": (item or {}).get("result")})
    hits.sort(key=lambda h: h["engine"].lower())

    desc = ""
    threat = attrs.get("popular_threat_classification") or {}
    if threat.get("suggested_threat_label"):
        desc = threat["suggested_threat_label"]

    return {
        "ok": True,
        "found": True,
        "sha256": digest,
        "stats": {k: int(stats.get(k) or 0) for k in
                  ("malicious", "suspicious", "undetected", "harmless", "timeout")},
        "detected": len(hits),
        "detections": hits[:15],
        "label": desc,
        "names": (attrs.get("names") or [])[:5],
        "type": attrs.get("type_description"),
        "size": attrs.get("size"),
        "first_submission": attrs.get("first_submission_date"),
        "last_analysis": attrs.get("last_analysis_date"),
        "permalink": "https://www.virustotal.com/gui/file/" + digest,
        "terms": "第三方结论：免费档禁止商业用途，且不得用于不贡献新文件的业务流；"
                 "只作个人判断参考，不替代本机杀毒",
    }


def summarize(vt: dict) -> str:
    """一句话人话。查不到、出错、有命中，三种说法都不一样。"""
    if not vt:
        return ""
    if not vt.get("ok"):
        return f"VirusTotal 没查成：{vt.get('error')}"
    if not vt.get("found"):
        return "VirusTotal 没见过这个哈希（不等于干净）"
    s = vt.get("stats") or {}
    n = vt.get("detected") or 0
    if n:
        top = ", ".join(f"{d['engine']}:{d.get('name') or '?'}" for d in vt["detections"][:3])
        return f"VirusTotal {n}/{sum(s.values()) or n} 报（{top}）" + (f" · 标签 {vt['label']}" if vt.get("label") else "")
    return f"VirusTotal {sum(s.values())} 个引擎全没报"
