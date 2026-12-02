# -*- coding: utf-8 -*-
"""GitHub API 传输层：标准库 REST 优先，gh CLI 兜底。

为什么不只依赖 gh CLI：
  · 它是额外依赖，没装或没登录就什么都读不了
  · 实测过有些机器上 `gh api` 的 TLS 握手会超时，而标准库直连 0.5 秒就通
  · 公开数据本来不需要凭证，匿名也能读（60 次/小时）

令牌按序取：GH_TOKEN → GITHUB_TOKEN → `gh auth token`；都没有就走匿名。
所有请求只发往 api.github.com，且只接受以 / 开头的路径——传完整 URL 一律拒绝，
避免被远端内容（README、脚本注释）诱导去请求别的地址。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request

API_ROOT = "https://api.github.com"
UA = "github-safe-fetch/0.2"
MODES = ("auto", "rest", "gh")
ANON_HOURLY = 60


class ApiError(RuntimeError):
    """transient=True 表示换一种传输方式还有机会（网络/TLS/超时），4xx 则不是。"""

    def __init__(self, msg: str, transient: bool = False):
        super().__init__(msg)
        self.transient = transient


_state = {
    "mode": None,
    "backend": None,
    "token": None,
    "token_source": None,
    "limit": None,
    "remaining": None,
    "reset": None,
}


def configure(mode: str | None = None) -> str:
    """mode: auto / rest / gh。也可用 GF_API 环境变量指定；非法值退回 auto。"""
    if mode is None:
        mode = (os.environ.get("GF_API") or os.environ.get("DOUBAO_GF_API") or "auto")
    mode = str(mode).strip().lower()
    if mode not in MODES:
        mode = "auto"
    _state["mode"] = mode
    _state["backend"] = None
    return mode


def token() -> str | None:
    if _state["token"] is not None or _state["token_source"] == "none":
        return _state["token"]
    for key in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = (os.environ.get(key) or "").strip()
        if val:
            _state["token"], _state["token_source"] = val, f"env:{key}"
            return val
    exe = shutil.which("gh")
    if exe:
        try:
            proc = subprocess.run([exe, "auth", "token"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=15)
            val = (proc.stdout or "").strip()
            if proc.returncode == 0 and val and "\n" not in val:
                _state["token"], _state["token_source"] = val, "gh auth token"
                return val
        except Exception:
            pass
    _state["token"], _state["token_source"] = None, "none"
    return None


def _headers(accept: str) -> dict:
    h = {"Accept": accept, "User-Agent": UA, "X-GitHub-Api-Version": "2022-11-28"}
    tok = token()
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _read_rate(headers) -> None:
    try:
        if headers.get("X-RateLimit-Limit"):
            _state["limit"] = int(headers["X-RateLimit-Limit"])
        if headers.get("X-RateLimit-Remaining") is not None:
            _state["remaining"] = int(headers["X-RateLimit-Remaining"])
        _state["reset"] = headers.get("X-RateLimit-Reset")
    except Exception:
        pass


def _reset_hint() -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(_state["reset"])))
    except Exception:
        return "未知"


def _api_message(body: bytes) -> str:
    try:
        return str(json.loads(body.decode("utf-8", "replace")).get("message") or "")
    except Exception:
        return body.decode("utf-8", "replace")[:200]


def _rest(path: str, accept: str, timeout: int) -> bytes:
    req = urllib.request.Request(API_ROOT + path, headers=_headers(accept))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            _read_rate(resp.headers)
            return resp.read()
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()[:1500]
        except Exception:
            body = b""
        msg = _api_message(body) or str(exc.reason)
        hint = ""
        if exc.code in (403, 429):
            if _state["remaining"] == 0 or "rate limit" in msg.lower():
                hint = (f"；GitHub 限流：匿名只有 {ANON_HOURLY} 次/小时，"
                        f"设一个只读 GH_TOKEN 就是 5000 次/小时（重置于 {_reset_hint()}）")
        raise ApiError(f"GitHub API {exc.code}: {msg}{hint}")
    except urllib.error.URLError as exc:
        raise ApiError(f"连不上 api.github.com: {exc.reason}", transient=True)
    except (TimeoutError, OSError) as exc:
        raise ApiError(f"连不上 api.github.com: {exc}", transient=True)


def _gh(path: str, accept: str, timeout: int) -> bytes:
    exe = shutil.which("gh")
    if not exe:
        raise ApiError("gh CLI 没装", transient=True)
    try:
        proc = subprocess.run([exe, "api", "-H", f"Accept: {accept}", path],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ApiError("gh api 超时", transient=True)
    if proc.returncode != 0:
        msg = ((proc.stderr or "") + (proc.stdout or "")).strip()[:400]
        low = msg.lower()
        transient = any(k in low for k in ("timeout", "tls", "handshake", "dial tcp",
                                          "connection", "proxy", "auth login", "no such host"))
        raise ApiError(f"gh api 失败: {msg}", transient=transient)
    return (proc.stdout or "").encode("utf-8")


def get(path: str, accept: str = "application/vnd.github+json", timeout: int = 60) -> bytes:
    """读一个 API 路径。auto 模式下先 REST，网络层失败才换 gh。"""
    if not _state["mode"]:
        configure()
    if not path.startswith("/") or "://" in path or path.startswith("//"):
        raise ApiError(f"只接受以 / 开头的 API 路径，拒绝: {str(path)[:120]}")
    order = {"rest": ["rest"], "gh": ["gh"]}.get(_state["mode"], ["rest", "gh"])
    errs = []
    for name in order:
        fn = _rest if name == "rest" else _gh
        try:
            data = fn(path, accept, timeout)
            _state["backend"] = name
            return data
        except ApiError as exc:
            errs.append(f"{name}: {exc}")
            if not exc.transient:
                raise
    raise ApiError("传输层全部不可用 → " + " ｜ ".join(errs), transient=True)


def get_json(path: str, **kw):
    raw = get(path, **kw)
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception as exc:
        raise ApiError(f"返回的不是 JSON: {exc}")


def probe(timeout: int = 25) -> dict:
    """给 doctor 用的体检：当前用哪条传输、有没有凭证、还剩多少配额。/rate_limit 不计配额。"""
    configure(_state["mode"])
    info = {"mode": _state["mode"], "backend": None, "token_source": None,
            "authenticated": False, "limit": None, "remaining": None, "error": None}
    try:
        data = get_json("/rate_limit", timeout=timeout)
        core = ((data.get("resources") or {}).get("core") or {})
        info["limit"] = core.get("limit")
        info["remaining"] = core.get("remaining")
    except ApiError as exc:
        info["error"] = str(exc)[:300]
    info["backend"] = _state["backend"]
    token()
    src = _state["token_source"]
    info["token_source"] = src
    info["authenticated"] = bool(src and src != "none")
    if not info["error"] and not info["authenticated"]:
        info["note"] = f"匿名访问，{ANON_HOURLY} 次/小时；要更快就设 GH_TOKEN"
    return info
