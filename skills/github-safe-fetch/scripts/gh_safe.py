# -*- coding: utf-8 -*-
"""GitHub 安全取用 CLI。

铁律（代码层面强制，不靠自觉）：
  · 只读 + 只写沙箱：所有落盘都在 sandbox 根目录内，越界直接拒绝
  · 白名单域名：只允许 github.com / *.githubusercontent.com / codeload，重定向也校验
  · 不执行：本脚本没有任何「运行下载内容」的代码路径
  · 不自动解包：压缩包只出清单，解包只放行惰性数据文件
  · 下载即打 Mark-of-the-Web，让系统把它当外网文件看待

用法见 SKILL.md；输出恒为 JSON。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deps  # noqa: E402
import ghapi  # noqa: E402
import motw  # noqa: E402
import scanner  # noqa: E402
import vt  # noqa: E402

MAX_BYTES = 200 * 1024 * 1024
ALLOWED_HOST_SUFFIX = (".github.com", ".githubusercontent.com")
ALLOWED_HOSTS = {"github.com", "githubusercontent.com", "codeload.github.com", "api.github.com", "objects.githubusercontent.com"}

SYSTEM_GUARD = [
    r"c:\windows",
    r"c:\program files",
    r"c:\programdata",
    r"c:\$recycle.bin",
    r"/etc",
    r"/usr",
    r"/bin",
    r"/boot",
]

# 隔离区条目的默认寿命（分钟）。0 表示不过期。
# 理由：隔离区里的东西是「可疑但对本机无害」的文件，留着越久，被别的东西翻出来
# 使用的机会越大。24 小时足够一次排查，也短到不会变成永久垃圾场。
def default_ttl_minutes() -> int:
    raw = os.environ.get("AGENT_GITHUB_TTL_MIN") or os.environ.get("DOUBAO_GITHUB_TTL_MIN") or "1440"
    try:
        return max(0, int(raw))
    except ValueError:
        return 1440



# ---------------------------------------------------------------- 基础设施

def out(obj: dict, code: int = 0):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    raise SystemExit(code)


def sandbox_root() -> Path:
    """沙箱根目录。

    必须放在可删除的位置：Doubao 自己的 AppData 目录会被客户端策略保护，
    里面的文件删不掉，隔离区放那儿等于只进不出。
    """
    custom = os.environ.get("AGENT_GITHUB_SANDBOX") or os.environ.get("DOUBAO_GITHUB_SANDBOX")
    if custom:
        root = Path(custom).expanduser()
    elif os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        root = Path(base) / "doubao-github-sandbox"
    else:
        root = Path.home() / ".cache" / "doubao" / "github-sandbox"
    (root / "items").mkdir(parents=True, exist_ok=True)
    return root


def inside(root: Path, p: Path) -> bool:
    """按真实路径判断（C:\\Users 可能是指向 D:\\Users 的联接，必须归一）。"""
    r = Path(os.path.realpath(root))
    t = Path(os.path.realpath(p))
    try:
        t.relative_to(r)
        return True
    except ValueError:
        return False


def guard_write(root: Path, p: Path):
    if not inside(root, p):
        out({"ok": False, "error": f"拒绝写入沙箱之外的路径: {p}"}, 2)


def guard_system(p: Path):
    low = str(p).lower().replace("/", "\\")
    for g in SYSTEM_GUARD:
        g2 = g.replace("/", "\\")
        if low == g2 or low.startswith(g2 + "\\"):
            out({"ok": False, "error": f"拒绝写入系统目录: {p}"}, 2)


def host_ok(host: str) -> bool:
    h = (host or "").lower()
    if h in ALLOWED_HOSTS:
        return True
    return any(h.endswith(s) for s in ALLOWED_HOST_SUFFIX) and h.count(".") >= 2


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_ok(urllib.parse.urlsplit(newurl).hostname or ""):
            raise RuntimeError(f"重定向到非白名单域名，已中止: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def api_json(path: str, timeout: int = 120):
    """读 API 并解析 JSON。传输层见 ghapi：REST 优先，gh 兜底，gh 不是必需的。"""
    return ghapi.get_json(path, timeout=timeout)


def api_raw(path: str, timeout: int = 120) -> str:
    """原样取文本内容（raw 媒体类型），两条传输都支持。"""
    return ghapi.get(path, accept="application/vnd.github.raw", timeout=timeout).decode("utf-8", "replace")


def put_manifest(item: Path, data: dict):
    (item / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_manifest(item: Path) -> dict:
    """读取清单；缺失或读不动就返回空字典，由调用方决定这算什么。

    这一层不 `out()`、不抛 SystemExit：否则每个遍历沙箱的循环都要用
    `except SystemExit` 把「条目不完整」当成流程控制，看起来像兜底，实际是
    在猜别人怎么退出。
    """
    f = item / "manifest.json"
    if not f.is_file():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get_manifest(item: Path) -> dict:
    """命令入口用：条目必须完好，否则直接报错退出。"""
    data = read_manifest(item)
    if not data:
        out({"ok": False, "error": f"不是有效沙箱条目（缺少或读不动 manifest.json）: {item}"}, 2)
    return data


def expiry_of(man: dict) -> dict:
    """条目的到期状态。manifest 里没有 expires_epoch 的旧条目视为「不过期」。"""
    exp = man.get("expires_epoch")
    if not exp:
        return {"expires_at": None, "expires_in_min": None, "expired": False}
    now = time.time()
    left = int((float(exp) - now) // 60)
    return {
        "expires_at": man.get("expires_at"),
        "expires_in_min": left if left > 0 else 0,
        "expired": now >= float(exp),
    }


def parse_digest(value: str | None) -> str | None:
    """把 API 的 digest（sha256:xxx）或用户给的裸 hex 归一成小写 hex。"""
    if not value:
        return None
    v = str(value).strip().lower()
    if v.startswith("sha256:"):
        v = v.split(":", 1)[1]
    return v if re.fullmatch(r"[0-9a-f]{64}", v) else None


def resolve_item(arg: str) -> Path:
    root = sandbox_root()
    p = Path(arg)
    if p.is_dir() and (p / "manifest.json").is_file():
        return p
    cand = root / "items" / arg
    if cand.is_dir():
        return cand
    out({"ok": False, "error": f"找不到条目: {arg}（用 list 查看）"}, 2)


def slugify(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")
    return s[:60] or "item"


# ---------------------------------------------------------------- 下载

def download(url: str, dest: Path, max_bytes: int = MAX_BYTES) -> dict:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https":
        out({"ok": False, "error": "只允许 https 链接"}, 2)
    if not host_ok(parts.hostname or ""):
        out({"ok": False, "error": f"域名不在白名单内: {parts.hostname}"}, 2)

    opener = urllib.request.build_opener(SafeRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "doubao-github-safe-fetch/1.0"})
    h = hashlib.sha256()
    size = 0
    tmp = dest.with_name(dest.name + ".part")
    try:
        with opener.open(req, timeout=90) as resp:
            final = resp.geturl()
            if not host_ok(urllib.parse.urlsplit(final).hostname or ""):
                raise RuntimeError(f"最终地址不在白名单: {final}")
            declared = int(resp.headers.get("Content-Length") or 0)
            if declared > max_bytes:
                raise RuntimeError(f"文件过大（{declared} bytes > 上限 {max_bytes}）")
            with open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(1 << 16)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise RuntimeError(f"下载超过上限 {max_bytes} bytes，已中止")
                    h.update(chunk)
                    f.write(chunk)
        os.replace(tmp, dest)
    except Exception as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            # A leftover .part is ugly; the failure worth reporting is the one above.
            pass
        out({"ok": False, "error": f"下载失败: {exc}", "url": url}, 3)

    mark_of_the_web(dest, url)
    return {"sha256": h.hexdigest(), "size": size, "final_url": final}


def mark_of_the_web(path: Path, url: str):
    """给文件打上「来自 Internet」标记，让 SmartScreen/Office 走受保护视图。

    只有一份实现，在 motw.py：换行注入压平、非 NTFS 上报 `supported: false`
    而不是假装成功，都在那里。这里不再手写一遍 Zone.Identifier。
    """
    return motw.mark(path, url)


# ---------------------------------------------------------------- 命令

def cmd_doctor(args):
    root = sandbox_root()
    info = {
        "ok": True,
        "sandbox_root": str(root),
        "python": sys.version.split()[0],
        "gh": shutil.which("gh"),
        "api": ghapi.probe(),
        "av_engines": scanner.av_engines(),
        "av": None,
        "av_note": None,
    }
    if info["api"].get("error"):
        info["api_note"] = "读不到 GitHub：检查网络或代理；也可以设 GH_TOKEN 换有配额的通道"
    probe = root / "probe.txt"
    try:
        probe.write_text("doubao github safe fetch probe", encoding="utf-8")
        info["av"] = scanner.av_scan(probe, timeout=180)
    finally:
        probe.unlink(missing_ok=True)
    if info["av"].get("status") != "clean":
        info["av_note"] = "本机杀毒没给出干净结论：判定只能靠静态特征 + 隔离，要运行就去云主机"
    out(info)


def cmd_search(args):
    q = urllib.parse.quote(args.query)
    extra = "&sort=stars&order=desc" if args.sort == "stars" else ""
    data = api_json(f"/search/repositories?q={q}&per_page={max(1, min(args.limit, 30))}{extra}")
    items = [{
        "repo": it.get("full_name"),
        "stars": it.get("stargazers_count"),
        "language": it.get("language"),
        "archived": it.get("archived"),
        "license": (it.get("license") or {}).get("spdx_id"),
        "pushed_at": it.get("pushed_at"),
        "description": (it.get("description") or "")[:200],
        "url": it.get("html_url"),
    } for it in data.get("items", [])]
    out({"ok": True, "count": len(items), "results": items})


def cmd_repo(args):
    repo = args.repo.strip("/")
    info = api_json(f"/repos/{repo}")
    # GitHub 对改过名/被转移的仓库会静默重定向，返回的 full_name 才是现在的归属。
    # 不比对的话，「你收藏的那个链接现在指向别人」这件事在输出里完全看不到。
    actual = (info.get("full_name") or repo)
    renamed = actual.lower() != repo.lower()
    res = {
        "ok": True,
        "repo": actual,
        "requested": repo,
        "renamed": renamed,
        "description": info.get("description"),
        "stars": info.get("stargazers_count"),
        "forks": info.get("forks_count"),
        "open_issues": info.get("open_issues_count"),
        "archived": info.get("archived"),
        "license": (info.get("license") or {}).get("spdx_id"),
        "default_branch": info.get("default_branch"),
        "pushed_at": info.get("pushed_at"),
        "size_kb": info.get("size"),
        "url": info.get("html_url"),
    }
    if renamed:
        res["moved_to"] = actual
        res["notes"] = [f"{repo} 现在叫 {actual}：仓库改过名或被转移过。"
                        "如果你是从别处抄来的旧链接，确认一下对面还是原来那个维护者"]
    if args.readme:
        try:
            text = api_raw(f"/repos/{repo}/readme")
            res["readme"] = text[:8000]
            res["readme_truncated"] = len(text) > 8000
            res["readme_findings"] = scanner.text_findings(text)
        except Exception as exc:
            res["readme_error"] = str(exc)[:200]
    out(res)


def cmd_tree(args):
    repo = args.repo.strip("/")
    ref = args.ref or api_json(f"/repos/{repo}").get("default_branch")
    data = api_json(f"/repos/{repo}/git/trees/{urllib.parse.quote(ref)}?recursive=1")
    entries = []
    for node in data.get("tree", []):
        p = node.get("path", "")
        if args.path and not p.startswith(args.path.strip("/") + "/") and p != args.path.strip("/"):
            continue
        if node.get("type") != "blob":
            continue
        entries.append({"path": p, "size": node.get("size"), "risk": scanner.classify(p)["risk"]})
        if len(entries) >= args.limit:
            break
    out({"ok": True, "repo": repo, "ref": ref, "truncated": data.get("truncated", False),
         "count": len(entries), "entries": entries})


def cmd_read(args):
    repo = args.repo.strip("/")
    p = args.path.lstrip("/")
    cls = scanner.classify(p)
    if cls["risk"] in ("binary", "archive"):
        out({"ok": False, "error": f"{p} 是 {cls['risk']} 类型，不做远程读取；需要就 fetch 进沙箱再体检"}, 2)
    ref = f"?ref={urllib.parse.quote(args.ref)}" if args.ref else ""
    text = api_raw(f"/repos/{repo}/contents/{urllib.parse.quote(p)}{ref}")
    if len(text) > args.max_bytes:
        text = text[:args.max_bytes]
        truncated = True
    else:
        truncated = False
    out({"ok": True, "repo": repo, "path": p, "risk": cls["risk"], "truncated": truncated,
         "findings": scanner.text_findings(text), "content": text})


def cmd_releases(args):
    repo = args.repo.strip("/")
    rels = api_json(f"/repos/{repo}/releases?per_page={max(1, min(args.limit, 20))}")
    res = []
    for r in rels:
        assets = []
        for a in r.get("assets", []):
            assets.append({"name": a.get("name"), "size": a.get("size"),
                           "downloads": a.get("download_count"), "url": a.get("browser_download_url"),
                           "risk": scanner.classify(a.get("name") or "")["risk"]})
        res.append({"tag": r.get("tag_name"), "name": r.get("name"), "draft": r.get("draft"),
                    "prerelease": r.get("prerelease"), "published_at": r.get("published_at"),
                    "body": (r.get("body") or "")[:800], "assets": assets})
    out({"ok": True, "count": len(res), "releases": res})


DIFF_ADDED_LINE_LIMIT = 4000


def _patch_added_lines(patch: str, limit: int = DIFF_ADDED_LINE_LIMIT):
    """从 unified diff 里只取新增行，返回 [(新文件行号, 文本)]。

    只看加法：后门是加进去的，被删掉的代码本来就不会执行。
    解 hunk 头 @@ -a,b +c,d @@ 来给行号对位，这样报出来的行号能直接对到文件里。
    """
    added = []
    new_no = 0
    for line in (patch or "").splitlines():
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            if m:
                new_no = int(m.group(1))
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added.append((new_no, line[1:]))
            new_no += 1
            if len(added) >= limit:
                break
        elif line.startswith(" "):
            new_no += 1
        # "-" 行不推进新文件行号；"\ No newline at end of file" 之类直接忽略
    return added


def _apply_dep_gate(verdict: str, strict_deps: bool, has_suspicious: bool) -> str:
    """--strict-deps 的提档规则单独拿出来，好让它能被离线测试直接调用。

    只在原本是 PASS 时提到 REVIEW：已经是 REVIEW/BLOCK 的没必要再动，
    而且这个解析器分不出「换包」和「看错行」，不能让它在高档位上加码。
    """
    if strict_deps and has_suspicious and verdict == "PASS":
        return "REVIEW"
    return verdict


def cmd_diff(args):
    """看 PR / 单次提交 / 两次提交之间「改了什么」，只对新增行跑规则。"""
    repo = args.repo.strip("/")
    max_files = max(1, min(int(args.max_files), 100))
    meta = {"scope": None}
    files = []
    commit_objs = []
    listed_total = 0

    if args.pr:
        pr = api_json(f"/repos/{repo}/pulls/{int(args.pr)}")
        meta.update({
            "scope": "pull", "number": pr.get("number"), "title": pr.get("title"),
            "state": pr.get("state"), "author": (pr.get("user") or {}).get("login"),
            "base": ((pr.get("base") or {}).get("ref")), "head": ((pr.get("head") or {}).get("ref")),
            "base_sha": ((pr.get("base") or {}).get("sha") or "")[:12],
            "head_sha": ((pr.get("head") or {}).get("sha") or "")[:12],
            "changed_files": pr.get("changed_files"), "merged": pr.get("merged"),
            "url": pr.get("html_url"),
            "body": (pr.get("body") or "")[:600],
        })
        files = api_json(f"/repos/{repo}/pulls/{int(args.pr)}/files?per_page=100") or []
        listed_total = len(files)
        try:
            commit_objs = api_json(f"/repos/{repo}/pulls/{int(args.pr)}/commits?per_page=100") or []
        except ghapi.ApiError:
            # The commit list is enrichment, not the answer: report no commits
            # rather than fail the whole PR view. Was `except SystemExit`, which
            # could never fire because the transport raises ApiError.
            commit_objs = []

    elif args.compare:
        spec = str(args.compare)
        if "..." in spec:
            base, _, head = spec.partition("...")
        else:
            base, _, head = spec.partition("..")
        if not base or not head:
            out({"ok": False, "error": "--compare 要写成 BASE...HEAD（也接受 BASE..HEAD）"}, 2)
        cmp = api_json(f"/repos/{repo}/compare/{urllib.parse.quote(base)}...{urllib.parse.quote(head)}")
        meta.update({
            "scope": "compare", "base": base, "head": head,
            "status": cmp.get("status"), "ahead_by": cmp.get("ahead_by"),
            "behind_by": cmp.get("behind_by"), "total_commits": cmp.get("total_commits"),
            "url": cmp.get("html_url"),
        })
        files = cmp.get("files") or []
        listed_total = len(files)
        commit_objs = cmp.get("commits") or []

    elif args.commit:
        sha = str(args.commit)
        if sha.lower() in ("latest", "head", "last"):
            lst = api_json(f"/repos/{repo}/commits?per_page=1") or []
            if not lst:
                out({"ok": False, "error": f"{repo} 没有提交"}, 2)
            sha = lst[0].get("sha")
        detail = api_json(f"/repos/{repo}/commits/{urllib.parse.quote(sha)}")
        commit = detail.get("commit") or {}
        meta.update({
            "scope": "commit", "sha": (detail.get("sha") or "")[:12],
            "author": ((detail.get("author") or {}).get("login")),
            "date": ((commit.get("author") or {}).get("date")),
            "message": (commit.get("message") or "")[:400],
            "parents": [(p.get("sha") or "")[:12] for p in detail.get("parents", [])],
            "url": detail.get("html_url"),
        })
        files = detail.get("files") or []
        listed_total = len(files)
        commit_objs = [detail]
    else:
        out({"ok": False, "error": "必须给 --pr / --commit / --compare 之一"}, 2)

    rows, all_hits = [], []
    add_total = del_total = 0
    path_patches = []
    for f in files[:max_files]:
        path = f.get("filename") or ""
        patch = f.get("patch") or ""
        pairs = _patch_added_lines(patch) if patch else []
        hits = scanner.scan_added_lines(pairs) if pairs else []
        # 按文件做「能力 + 指标」关联：同一个文件里两类都出现才升级，只有能力就降一级
        hits, corr = scanner.correlate(hits)
        for h in hits:
            h["path"] = path
        all_hits.extend(hits)
        add_total += int(f.get("additions") or 0)
        del_total += int(f.get("deletions") or 0)
        if patch:
            path_patches.append((path, patch))
        row = {
            "path": path,
            "status": f.get("status"),
            "additions": f.get("additions"),
            "deletions": f.get("deletions"),
            "risk": scanner.classify(path)["risk"],
            # patch 缺失 = 二进制文件或改动过大，GitHub 不给文本，静态就没得看
            "patch_missing": bool(f.get("changes")) and not patch,
            "correlation": corr if corr.get("mode") != "none" else None,
            "findings": hits,
        }
        if not args.no_patch and patch:
            kept = patch[: max(0, int(args.patch_chars))]
            row["patch"] = kept
            row["patch_truncated"] = len(kept) < len(patch)
        rows.append(row)

    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for h in all_hits:
        if h["severity"] in counts:
            counts[h["severity"]] += 1
    top = next((s for s in ("critical", "high", "medium", "low") if counts[s]), None)

    risky_paths = [r["path"] for r in rows if r["risk"] in ("binary", "script")]
    missing = [r["path"] for r in rows if r["patch_missing"]]

    # 提交签名：GitHub 在 commit.verification 里给出 verified 与 reason。
    # 签名只证明「这个提交确实由那把钥匙签的」，不证明代码干净，也不代表作者可信。
    sig = {"checked": 0, "verified": 0, "unverified": 0, "unknown": 0, "details": []}
    for c in (commit_objs or [])[:100]:
        ver = ((c.get("commit") or {}).get("verification") or {})
        state = "verified" if ver.get("verified") is True else ("unknown" if ver.get("verified") is None else "unverified")
        sig["checked"] += 1
        sig[state] += 1
        if len(sig["details"]) < 10:
            sig["details"].append({"sha": (c.get("sha") or "")[:12], "state": state,
                                   "reason": ver.get("reason")})
    sig["all_verified"] = bool(sig["checked"]) and sig["verified"] == sig["checked"]

    # 依赖清单：静态规则看不见「把 requests 换成 requestz」这种一行改动，
    # 所以单独列一份「换了哪些包」。默认不动判定——改名和换包都是正常重构，
    # 这个解析器分不出意图；--strict-deps 才把可疑项当闸门用。
    dep_res = deps.analyze(path_patches)

    if counts["critical"] or counts["high"]:
        verdict = "BLOCK"
    elif counts["medium"] or risky_paths or missing:
        verdict = "REVIEW"
    else:
        verdict = "PASS"

    if getattr(args, "require_signature", False) and not sig["all_verified"]:
        if verdict == "PASS":
            verdict = "REVIEW"

    strict_deps = bool(getattr(args, "strict_deps", False))
    dep_suspicious = bool(dep_res["counts"]["suspicious"] or dep_res["counts"]["registries"])
    verdict = _apply_dep_gate(verdict, strict_deps, dep_suspicious)

    notes = ["只扫新增行（+ 行）；删除行不参与判定，因为能执行的代码是加进去的"]
    if missing:
        notes.append("有文件拿不到 patch（二进制或改动过大），静态体检覆盖不到它们；要看内容得 fetch 进隔离区体检")
    if risky_paths:
        notes.append("改动里包含可执行/脚本文件，即使没命中规则也说明这次更新动到了能直接运行的东西")
    if listed_total > len(rows):
        notes.append(f"共 {listed_total} 个文件，只看了前 {len(rows)} 个（--max-files 可调）")
    if meta["scope"] == "compare" and meta.get("status") == "diverged":
        notes.append("两个提交已经分叉（diverged），这次比较的是共同祖先以来的改动")
    if sig["checked"] and not sig["all_verified"]:
        notes.append(f"提交签名：{sig['verified']}/{sig['checked']} 已验签。签名只说明作者身份，"
                     "不说明代码安全；未签名也不等于恶意。要看强制验签的结果，加 --require-signature")
    if getattr(args, "require_signature", False) and not sig["all_verified"]:
        notes.append("--require-signature 已开启：存在未验签或未知状态的提交，判定被提到 REVIEW")
    notes.extend(deps.summarize(dep_res))
    if dep_res["counts"]["suspicious"] or dep_res["counts"]["registries"]:
        if strict_deps:
            notes.append("--strict-deps 已开启：依赖换名或非官方源会把判定至少提到 REVIEW")
        else:
            notes.append("依赖换名与非官方源默认只列出、不参与判定；要当闸门用就加 --strict-deps")

    out({
        "ok": True,
        "repo": repo,
        **meta,
        "files_total": listed_total,
        "files_shown": len(rows),
        "stats": {"additions": add_total, "deletions": del_total,
                  "findings": counts, "hits": len(all_hits)},
        "verdict": verdict,
        "top_severity": top,
        "signatures": sig,
        "dependencies": dep_res,
        "findings": all_hits[:40],
        "files": rows,
        "notes": notes,
    })


def cmd_fetch(args):
    root = sandbox_root()
    repo = (args.repo or "").strip("/")
    url = args.url
    ref = args.ref
    rel_path = args.path
    filename = args.name

    if not repo and not url:
        out({"ok": False, "error": "需要 owner/repo 或 --url"}, 2)

    # 期望摘要：优先用户钉死的 --sha256，其次 GitHub 给该附件报的 digest。
    # 两者都没有时，完整性只能是「下载时自己算的那个值」，不能假装验过来源。
    expected_hex = None
    digest_source = "none"
    if args.sha256:
        expected_hex = parse_digest(args.sha256)
        if not expected_hex:
            out({"ok": False, "error": "--sha256 需要 64 位十六进制（可带 sha256: 前缀）"}, 2)
        digest_source = "pinned"


    if url:
        parts = urllib.parse.urlsplit(url)
        if not host_ok(parts.hostname or ""):
            out({"ok": False, "error": f"域名不在白名单: {parts.hostname}"}, 2)
        filename = filename or os.path.basename(parts.path) or "download"
    elif args.asset:
        if not ref:
            rels = api_json(f"/repos/{repo}/releases/latest")
            cand = rels.get("assets", [])
        else:
            cand = api_json(f"/repos/{repo}/releases/tags/{urllib.parse.quote(ref)}").get("assets", [])
        match = [a for a in cand if a.get("name") == args.asset] or \
                [a for a in cand if args.asset.lower() in (a.get("name") or "").lower()]
        if not match:
            out({"ok": False, "error": f"该 release 里没有匹配的附件: {args.asset}",
                 "available": [a.get("name") for a in cand]}, 2)
        if len(match) > 1:
            out({"ok": False, "error": "附件名有歧义，请给完整文件名",
                 "matches": [a.get("name") for a in match]}, 2)
        url = match[0]["browser_download_url"]
        filename = match[0]["name"]
        ref = ref or "latest"
        if not expected_hex:
            # 新附件才带 digest；老 release 没有，就只能记「未声明」
            expected_hex = parse_digest(match[0].get("digest"))
            digest_source = "api-digest" if expected_hex else "none"
    elif rel_path:
        ref = ref or api_json(f"/repos/{repo}").get("default_branch")
        url = f"https://raw.githubusercontent.com/{repo}/{urllib.parse.quote(ref)}/{urllib.parse.quote(rel_path.lstrip('/'))}"
        filename = filename or os.path.basename(rel_path)
    elif args.zip:
        ref = ref or "HEAD"
        url = f"https://codeload.github.com/{repo}/zip/{urllib.parse.quote(ref)}"
        filename = filename or f"{repo.split('/')[-1]}-{ref}.zip"
    else:
        out({"ok": False, "error": "请指定 --path（下载单文件）、--asset（下载 release 附件）、--zip（下载整包）或 --url"}, 2)

    filename = re.sub(r"[\\/:*?\"<>|]", "_", filename)[:120] or "download"
    suffix = hashlib.sha1(f"{time.time()}{filename}".encode()).hexdigest()[:4]
    item_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{suffix}-{slugify(filename)}"
    item = root / "items" / item_id
    files_dir = item / "files"
    files_dir.mkdir(parents=True, exist_ok=False)

    dl = download(url, files_dir / filename, max_bytes=args.max_mb * 1024 * 1024)
    target = files_dir / filename

    ttl_min = args.ttl if args.ttl is not None else default_ttl_minutes()
    now = time.time()
    expiry = {
        "created_epoch": int(now),
        "ttl_min": int(ttl_min),
        "expires_epoch": (now + ttl_min * 60) if ttl_min else None,
        "expires_at": (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now + ttl_min * 60))) if ttl_min else None,
    }

    integrity = {
        "algorithm": "sha256",
        "actual": dl["sha256"],
        "expected": expected_hex,
        "source": digest_source,
        "match": (dl["sha256"] == expected_hex) if expected_hex else None,
    }

    # 内容与声明的摘要不符时不进入体检：摘要不符说明拿到的不是声明的那份东西，
    # 后面所有规则命中都没有意义。直接删掉文件，按 BLOCK 记录。
    if expected_hex and dl["sha256"] != expected_hex:
        try:
            target.unlink(missing_ok=True)
        except Exception:
            pass
        manifest = {
            "version": 1,
            "item_id": item_id,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "source": {"repo": repo or None, "ref": ref, "path": rel_path, "url": url},
            "file": filename,
            "sha256": dl["sha256"],
            "size": dl["size"],
            "verdict": "BLOCK",
            "risk_kinds": ["digest-mismatch"],
            "av": {"engine": "none", "status": "skipped", "detail": "摘要不符，未做病毒扫描"},
            "integrity": integrity,
            **expiry,
            "notes": [f"内容摘要与声明的 {expected_hex[:16]}… 不符（实际 {dl['sha256'][:16]}…）："
                      "传输被改过，或附件在 GitHub 侧已被替换。文件已删除，不要再用这次下载的结果。"],
        }
        put_manifest(item, manifest)
        out({"ok": True, "item_id": item_id, "dir": str(item), "file": str(target),
             "verdict": "BLOCK", "risk_kinds": ["digest-mismatch"],
             "sha256": dl["sha256"], "integrity": integrity, "notes": manifest["notes"]})

    # 卡巴斯基的实时防护会在文件落地的瞬间就把它处理掉，这种情况本身就是最强结论
    if not target.exists():
        manifest = {
            "version": 1,
            "item_id": item_id,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "source": {"repo": repo or None, "ref": ref, "path": rel_path, "url": url},
            "file": filename,
            "sha256": dl["sha256"],
            "size": dl["size"],
            "verdict": "BLOCK",
            "risk_kinds": ["removed-by-av"],
            "av": {"engine": "system", "status": "threat", "detail": "文件落地后立即消失，判定为本机杀毒实时防护已处置"},
            "integrity": integrity,
            **expiry,
            "notes": ["下载完成后文件立刻被本机杀毒删除或隔离，说明它已命中特征库；不再提供任何后续操作"],
        }
        put_manifest(item, manifest)
        out({"ok": True, "item_id": item_id, "dir": str(item), "file": str(target),
             "verdict": "BLOCK", "sha256": dl["sha256"], "size": dl["size"],
             "av": manifest["av"], "integrity": integrity, "notes": manifest["notes"]})

    scan = scanner.scan_path(target, use_av=not args.no_av)
    (item / "scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {
        "version": 1,
        "item_id": item_id,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source": {"repo": repo or None, "ref": ref, "path": rel_path, "url": url},
        "file": filename,
        "sha256": dl["sha256"],
        "size": dl["size"],
        "verdict": scan["verdict"],
        "risk_kinds": scan["risk_kinds"],
        "av": scan["av"],
        "integrity": integrity,
        **expiry,
        "notes": scan["notes"],
    }
    vt_res = _vt_block(args, dl["sha256"])
    if vt_res:
        manifest["vt"] = vt_res
        if vt_res.get("summary"):
            manifest["notes"] = list(manifest.get("notes") or []) + [vt_res["summary"]]
    put_manifest(item, manifest)

    cap = max_bytes_for(args)
    cap_res = enforce_cap(cap, keep=item_id)
    if cap_res.get("over"):
        shutil.rmtree(item, ignore_errors=True)
        out({"ok": False,
             "error": "隔离区超出总量上限，这条已撤回；没有为它删掉任何人的东西",
             "cap_bytes": cap, "need_bytes": cap_res.get("need_bytes"),
             "bytes_before": cap_res.get("bytes_before"),
             "hint": f"清掉旧的再下（purge --expired / purge --all），或调大 --max-bytes（当前上限 {cap} 字节）"}, 3)

    out({"ok": True, "item_id": item_id, "dir": str(item), "file": str(target),
         "verdict": scan["verdict"], "risk_kinds": scan["risk_kinds"],
         "sha256": dl["sha256"], "size": dl["size"],
         "integrity": integrity,
         "av": scan["av"],
         **({"vt": vt_res} if vt_res else {}),
         **({"sandbox_cap": cap_res} if cap_res.get("enabled") else {}),
         "expires_at": expiry["expires_at"], "expires_in_min": ttl_min or None,
         "findings": [{"rule": f["rule"], "severity": f["severity"], "note": f["note"], "sample": f["sample"]}
                      for r in scan["files"] for f in r["findings"]][:15],
         "archive_flags": [{"file": os.path.basename(r["path"]), "flags": r["archive"].get("flags")}
                           for r in scan["files"] if r.get("archive")],
         "notes": scan["notes"]})


def _vt_block(args, sha256: str):
    """--vt 时才发请求；只发哈希，不发文件。没 key 就如实说没 key。"""
    if not getattr(args, "vt", False):
        return None
    res = vt.lookup(sha256, getattr(args, "vt_key", None) or "")
    res["summary"] = vt.summarize(res)
    return res


def _write_sarif(res: dict, dest: str, base=None):
    """把已有判定结果另存一份 SARIF 2.1.0。只转格式，不改判定。"""
    payload = scanner.to_sarif(res, base=str(base) if base else None)
    p = Path(dest).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(p), "results": len(payload["runs"][0]["results"])}


def cmd_scan(args):
    arg = args.target or ""
    # 只有「裸名字」才可能是隔离区条目：绝对路径拼进 sandbox_root()/items 会被 Path 直接吃掉，
    # 于是任意一个本地绝对路径都会被当成条目去读 manifest.json（读不到就报条目无效）。
    plain_name = bool(arg) and Path(arg).name == arg and not Path(arg).drive
    if plain_name and (Path(arg).is_dir() and (Path(arg) / "manifest.json").is_file()):
        item = Path(arg)
    elif plain_name and (sandbox_root() / "items" / arg).is_dir():
        item = sandbox_root() / "items" / arg
    else:
        target = Path(args.target)
        if not target.exists():
            out({"ok": False, "error": f"路径不存在: {target}"}, 2)
        res = scanner.scan_path(target, use_av=not args.no_av)
        if target.is_file():
            local_vt = _vt_block(args, hashlib.sha256(target.read_bytes()).hexdigest())
            if local_vt:
                res["vt"] = local_vt
        extra = {"sarif": _write_sarif(res, args.sarif, target)} if getattr(args, "sarif", None) else {}
        out({"ok": True, **res, **extra})
    man = get_manifest(item)
    res = scanner.scan_path(item / "files", use_av=not args.no_av)
    vt_res = _vt_block(args, (man.get("sha256") or "")) if man.get("sha256") else None
    if vt_res:
        res["vt"] = vt_res
        man["vt"] = vt_res
    (item / "scan.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    man["verdict"] = res["verdict"]
    man["av"] = res["av"]
    put_manifest(item, man)
    extra = {"vt": res["vt"]} if res.get("vt") else {}
    if getattr(args, "sarif", None):
        extra["sarif"] = _write_sarif(res, args.sarif, item / "files")
    out({"ok": True, "item_id": item.name, "verdict": res["verdict"], **{k: res[k] for k in ("risk_kinds", "av", "notes", "top_severity")}, **extra,
         "findings": [{"rule": f["rule"], "severity": f["severity"], "note": f["note"], "sample": f["sample"]}
                      for r in res["files"] for f in r["findings"]][:20]})


def cmd_inspect(args):
    item = resolve_item(args.item)
    reports = []
    for p in (item / "files").rglob("*"):
        if p.is_file() and scanner.classify(p.name)["risk"] == "archive":
            reports.append({"file": p.name, **scanner.inspect_archive(p)})
    if not reports:
        out({"ok": False, "error": "该条目里没有可列目录的压缩包"}, 2)
    out({"ok": True, "item_id": item.name, "archives": reports})


def cmd_extract(args):
    root = sandbox_root()
    item = resolve_item(args.item)
    dest = item / "extracted"
    if dest.exists() and any(dest.iterdir()):
        out({"ok": False, "error": f"解包目录已有内容，请换一个条目或手动清理: {dest}"}, 2)
    guard_write(root, dest)
    man = get_manifest(item)
    src_url = (man.get("source") or {}).get("url") or ""
    dest.mkdir(parents=True, exist_ok=True)
    probe = motw.supported(dest)

    extracted, skipped, marks = [], [], []
    for p in (item / "files").rglob("*"):
        if not p.is_file() or scanner.classify(p.name)["risk"] != "archive":
            continue
        try:
            import zipfile
            if zipfile.is_zipfile(p):
                with zipfile.ZipFile(p) as zf:
                    for info in zf.infolist():
                        name = info.filename
                        if name.endswith("/"):
                            continue
                        base = os.path.basename(name.replace("\\", "/"))
                        rel = os.path.normpath(name.replace("\\", "/"))
                        if rel.startswith("..") or os.path.isabs(rel) or re.match(r"^[A-Za-z]:", rel):
                            skipped.append({"name": name, "why": "路径穿越"})
                            continue
                        cls = scanner.classify(base)
                        if cls["risk"] == "unknown":
                            head = zf.read(info)[:4096] if info.file_size <= 4 * 1024 * 1024 else b"\x00"
                            cls = {"risk": "data"} if scanner._looks_text(head) else cls
                        if cls["risk"] != "data":
                            skipped.append({"name": name, "why": cls["risk"]})
                            continue
                        target = (dest / rel).resolve()
                        if not inside(dest, target):
                            skipped.append({"name": name, "why": "越界"})
                            continue
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(info) as src, open(target, "wb") as fh:
                            shutil.copyfileobj(src, fh, 1 << 16)
                        extracted.append(rel)
                        if probe["supported"]:
                            marks.append(motw.mark(target, src_url))
                        if len(extracted) >= 2000:
                            break
            else:
                skipped.append({"name": p.name, "why": "非 zip（tar/7z 请手动处理或只读清单）"})
        except Exception as exc:
            skipped.append({"name": p.name, "why": f"解包失败: {exc}"})
    summary = motw.summarize(marks) if probe["supported"] else {
        "marked": 0, "unmarked": len(extracted), "supported": False, "reason": probe["reason"]}
    out({"ok": True, "item_id": item.name, "dest": str(dest),
         "extracted_count": len(extracted), "extracted": extracted[:50],
         "skipped_count": len(skipped), "skipped": skipped[:50],
         "motw": summary,
         "note": "只解出文本/图片/音视频等惰性文件；可执行文件与脚本一律没解出来"})


def cmd_export(args):
    root = sandbox_root()
    item = resolve_item(args.item)
    dest = Path(args.dest).expanduser().resolve()
    guard_system(dest)
    if inside(root, dest):
        out({"ok": False, "error": "目标在沙箱内，无需 export"}, 2)
    if dest.exists() and dest.is_file():
        out({"ok": False, "error": f"目标是已存在的文件，拒绝覆盖: {dest}"}, 2)
    dest.mkdir(parents=True, exist_ok=True)

    man = get_manifest(item)
    exp = expiry_of(man)
    if exp["expired"]:
        out({"ok": False,
             "error": f"条目已过期（{exp['expires_at']}），隔离区里的旧文件不许再落出去；重新 fetch 后导出",
             "expires_at": exp["expires_at"]}, 2)
    copied, blocked, marks = [], [], []
    src_url = (man.get("source") or {}).get("url") or ""
    probe = motw.supported(dest)
    for p in (item / "files").rglob("*"):
        if not p.is_file():
            continue
        cls = scanner.classify(p.name)
        if cls["risk"] != "data" or man.get("verdict") != "PASS":
            blocked.append({"file": p.name, "risk": cls["risk"], "why": f"类型 {cls['risk']} / 判定 {man.get('verdict')}"})
            continue
        tgt = dest / p.name
        shutil.copy2(p, tgt)
        copied.append(str(tgt))
        if probe["supported"]:
            marks.append(motw.mark(tgt, src_url))
    if not copied:
        out({"ok": False, "error": "没有可导出的惰性文件（可执行/脚本与未通过体检的内容不许落地）",
             "blocked": blocked}, 2)
    summary = motw.summarize(marks) if probe["supported"] else {
        "marked": 0, "unmarked": len(copied), "supported": False, "reason": probe["reason"]}
    out({"ok": True, "exported": copied, "blocked": blocked, "motw": summary})


def _parse_bytes(value) -> int:
    """`500MB` / `2g` / `1048576` / `0`. 0 = no cap. 1024-based, like disk tools."""
    if value is None or value == "":
        return 0
    if isinstance(value, (int, float)):
        return max(0, int(value))
    text = str(value).strip().lower().replace("_", "")
    mult = 1
    for suffix, factor in (("kib", 1024), ("mib", 1024 ** 2), ("gib", 1024 ** 3),
                           ("kb", 1024), ("mb", 1024 ** 2), ("gb", 1024 ** 3),
                           ("k", 1024), ("m", 1024 ** 2), ("g", 1024 ** 3), ("b", 1)):
        if text.endswith(suffix):
            mult = factor
            text = text[: -len(suffix)].strip()
            break
    try:
        num = float(text)
    except ValueError:
        raise ValueError(f"看不懂的大小: {value}（试 500MB / 2GB / 1048576 / 0）")
    return max(0, int(num * mult))


def default_max_bytes() -> int:
    for name in ("AGENT_GITHUB_MAX_BYTES", "DOUBAO_GITHUB_MAX_BYTES"):
        raw = os.environ.get(name, "").strip()
        if raw:
            try:
                return _parse_bytes(raw)
            except ValueError:
                pass
    return 2 * 1024 ** 3


def max_bytes_for(args) -> int:
    """--max-bytes wins; otherwise the environment; otherwise 2 GiB. 0 = no cap."""
    raw = getattr(args, "max_bytes", None)
    if raw not in (None, ""):
        try:
            return _parse_bytes(raw)
        except ValueError as exc:
            out({"ok": False, "error": str(exc)}, 2)
    return default_max_bytes()


def _item_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def sandbox_items(root=None) -> list:
    root = root or sandbox_root()
    items_dir = root / "items"
    rows = []
    if not items_dir.is_dir():
        return rows
    for d in items_dir.iterdir():
        if not d.is_dir():
            continue
        m = read_manifest(d)
        exp = expiry_of(m)
        try:
            size = _item_bytes(d)
        except OSError:
            # 读不动就如实说读不动，不要记成 0：0 会让总量上限以为还有空间。
            size = None
        rows.append({"item_id": d.name, "path": d, "bytes": size,
                     "size_unknown": size is None,
                     "verdict": m.get("verdict"), "created": m.get("created") or "",
                     "expired": bool(exp.get("expired"))})
    return rows


def _plan_eviction(rows, cap: int, keep=None) -> dict:
    """What to delete to get under `cap`. Pure: decides, does not delete.

    Order matters. Expired items go first (they are already refused at export),
    then the oldest items that did not pass. A PASS item is never chosen — it may
    be the thing the agent is about to hand to the user — and the item being
    written right now (`keep`) is never chosen.
    """
    rows = list(rows or [])
    # A row whose size could not be measured counts as 0 here and is reported as
    # `size_unknown`: the total is then a lower bound, never a silent "0 bytes".
    unknown = [r for r in rows if r.get("size_unknown")]
    total = sum((r["bytes"] or 0) for r in rows)
    plan = {"cap": cap, "bytes_before": total, "bytes_after": total,
            "evicted": [], "over": False, "need_bytes": 0,
            "size_unknown": len(unknown), "bytes_estimated": bool(unknown)}
    if not cap or cap <= 0 or total <= cap:
        return plan

    ordered = sorted(rows, key=lambda r: (r.get("created") or "", r["item_id"]))
    expired = [r for r in ordered if r["item_id"] != keep and r["expired"]]
    # Broken items go before merely old ones: an unreadable directory is the item
    # least likely to be wanted, and its size is exactly the number we cannot see.
    failed = [r for r in ordered if r["item_id"] != keep and not r["expired"]
              and r.get("verdict") != "PASS"]
    failed.sort(key=lambda r: (not r.get("size_unknown"), r.get("created") or "", r["item_id"]))
    freed = 0
    for row in expired + failed:
        if total - freed <= cap:
            break
        plan["evicted"].append(row["item_id"])
        freed += row["bytes"] or 0
    plan["bytes_after"] = total - freed
    plan["over"] = plan["bytes_after"] > cap
    plan["need_bytes"] = max(0, plan["bytes_after"] - cap)
    return plan


def enforce_cap(cap: int, keep=None) -> dict:
    """Apply the cap at the point a new item has landed. Nothing is evicted when
    the result would still be over: deleting somebody else's item to make room
    for a download that then fails is the worst of both."""
    res = {"enabled": bool(cap and cap > 0), "cap": cap}
    if not res["enabled"]:
        res.update({"bytes_before": None, "bytes_after": None, "evicted": [], "over": False})
        return res

    rows = sandbox_items()
    plan = _plan_eviction(rows, cap, keep=keep)
    res.update({"bytes_before": plan["bytes_before"], "bytes_after": plan["bytes_after"],
                "over": plan["over"], "need_bytes": plan["need_bytes"], "evicted": [],
                "failed": []})
    if plan["over"]:
        # Nothing was evicted, so the shortfall is against what is on disk now —
        # not against the hypothetical post-eviction size.
        res["need_bytes"] = max(0, plan["bytes_before"] - cap)
        return res

    by_id = {r["item_id"]: r for r in rows}
    for iid in plan["evicted"]:
        d = by_id[iid]["path"]
        try:
            shutil.rmtree(d)
            (res["evicted"] if not d.exists() else res["failed"]).append(iid)
        except OSError:
            res["failed"].append(iid)
    return res


def cmd_list(_args):
    root = sandbox_root()
    rows = []
    expired_count = 0
    for d in sorted((root / "items").iterdir(), key=lambda x: x.name, reverse=True):
        if not d.is_dir():
            continue
        m = read_manifest(d)
        if not m:
            continue
        exp = expiry_of(m)
        if exp["expired"]:
            expired_count += 1
        rows.append({k: m.get(k) for k in ("item_id", "created", "verdict", "file", "risk_kinds", "size")}
                    | {"repo": (m.get("source") or {}).get("repo")}
                    | {"expires_at": exp["expires_at"], "expires_in_min": exp["expires_in_min"],
                       "expired": exp["expired"]}
                    | {"integrity": m.get("integrity")})
        if len(rows) >= 50:
            break
    total = sum((d.stat().st_size for d in (root / "items").rglob("*") if d.is_file()), 0)
    cap = default_max_bytes()
    out({"ok": True, "sandbox_root": str(root), "items": rows,
         "expired_count": expired_count, "total_bytes": total,
         "max_bytes": cap, "over_cap": bool(cap and total > cap),
         "note": "expired=true 的条目已经过期：scan 仍可用，export 会被拒绝；用 purge --expired 清掉"})


def cmd_purge(args):
    root = sandbox_root()
    items = root / "items"
    removed, failed = [], []
    cutoff = time.time() - args.days * 86400

    def doomed(d: Path) -> bool:
        if args.all:
            return True
        if args.expired:
            return bool(expiry_of(read_manifest(d))["expired"])
        return d.stat().st_mtime <= cutoff

    for d in sorted(items.iterdir()):
        if not d.is_dir():
            continue
        if not doomed(d):
            continue
        guard_write(root, d)
        shutil.rmtree(d, ignore_errors=True)
        # 删除在本机可能被系统策略静默拦截，必须回读验证，不许谎报已清理
        (removed if not d.exists() else failed).append(d.name)

    if args.all:
        scope = "全部清理"
    elif args.expired:
        scope = "仅清理已过期的条目"
    else:
        scope = f"仅清理 {args.days} 天前的条目"
    out({"ok": True, "removed": removed, "removed_count": len(removed),
         "failed": failed, "failed_count": len(failed),
         "note": scope + ("；有条目被系统策略拦住，删除不掉，请手动删除目录：" + str(items) if failed else "")})


# ---------------------------------------------------------------- 结构化报告

def _human_size(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


_ADVICE = {
    "PASS": "静态规则与杀毒都没命中。这只说明这份内容没有已知问题，不代表作者可信；"
            "数据文件可以 export，可执行文件/脚本仍然不要运行。",
    "REVIEW": "有中危命中，或内容属于可执行/脚本/压缩包。先看命中条目再决定；"
              "确实要运行，换一台可随时重置的机器。",
    "BLOCK": "有高危命中，或内容与声明的摘要不符。不要导出、不要运行，也不要把这次下载的结果当作该仓库的样子。",
}


def cmd_report(args):
    """把一个隔离区条目整理成可交付的结论：它是什么、从哪来、验没验过、能不能用。"""
    item = resolve_item(args.item)
    man = get_manifest(item)
    scan = {}
    scan_file = item / "scan.json"
    if scan_file.is_file():
        try:
            scan = json.loads(scan_file.read_text(encoding="utf-8"))
        except Exception:
            scan = {}

    exp = expiry_of(man)
    integrity = man.get("integrity") or {"algorithm": "sha256", "actual": man.get("sha256"),
                                         "expected": None, "source": "none", "match": None}
    av_meta = man.get("av")
    if isinstance(av_meta, str):  # 旧 manifest 里只存了 status 字符串
        av_meta = {"engine": "unknown", "status": av_meta}
    findings = [{"file": os.path.basename(r.get("path", "")), "rule": f.get("rule"),
                 "severity": f.get("severity"), "note": f.get("note"), "sample": f.get("sample")}
                for r in scan.get("files", []) for f in r.get("findings", [])]
    verdict = man.get("verdict")

    report = {
        "item_id": man.get("item_id") or item.name,
        "created": man.get("created"),
        "verdict": verdict,
        "risk_kinds": man.get("risk_kinds"),
        "source": man.get("source"),
        "file": man.get("file"),
        "size": man.get("size"),
        "size_human": _human_size(man.get("size")),
        "sha256": man.get("sha256"),
        "integrity": integrity,
        "av": av_meta,
        "vt": man.get("vt") or None,
        "expiry": {"expires_at": exp["expires_at"], "expires_in_min": exp["expires_in_min"],
                   "expired": exp["expired"], "ttl_min": man.get("ttl_min")},
        "findings": findings[:20],
        "findings_total": len(findings),
        "files": [{"name": os.path.basename(r.get("path", "")), "risk": r.get("risk"),
                   "sha256": r.get("sha256"), "reason": r.get("reason")}
                  for r in scan.get("files", [])][:20],
        "advice": _ADVICE.get(verdict, "没有可用的判定"),
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }

    if getattr(args, "vt", False) and report.get("sha256"):
        fresh = _vt_block(args, report["sha256"])
        if fresh:
            man["vt"] = fresh
            put_manifest(item, man)
            report["vt"] = fresh

    if integrity.get("match") is False:
        report["advice"] = "内容与声明的摘要不符：拿到的不是声明的那份东西，文件已按 BLOCK 处理。"
    elif integrity.get("source") == "none" and verdict in ("PASS", "REVIEW"):
        report["advice"] += "（本次没有可对照的声明摘要，完整性只有下载时自己算的值）"

    md = []
    md.append(f"### `{report['file']}` — {verdict}")
    md.append("")
    src = report["source"] or {}
    where = src.get("url") or ""
    if src.get("repo"):
        where = f"{src['repo']} @ {src.get('ref') or 'default'}" + (f" / {src['path']}" if src.get("path") else "")
    md.append(f"- 来源：{where}")
    md.append(f"- 大小：{report['size_human']}（{report['size']} bytes）")
    md.append(f"- SHA-256：`{report['sha256']}`")
    im = integrity
    if im.get("match") is True:
        md.append(f"- 完整性：与{('钉死的摘要' if im.get('source') == 'pinned' else 'GitHub 报的摘要')}一致")
    elif im.get("match") is False:
        md.append(f"- 完整性：**不符**（声明 `{(im.get('expected') or '')[:16]}…`，实际 `{(im.get('actual') or '')[:16]}…`）")
    else:
        md.append("- 完整性：没有可对照的声明摘要，只有下载时自己算的值")
    av = report.get("av") or {}
    md.append(f"- 杀毒：{av.get('engine')} / {av.get('status')}" + (f"（{av.get('detail')}）" if av.get("detail") else ""))
    vt_rep = report.get("vt") or {}
    if vt_rep:
        if vt_rep.get("ok") and vt_rep.get("found"):
            st = vt_rep.get("stats") or {}
            md.append(f"- VirusTotal：{vt_rep.get('detected', 0)} 报 / {sum(st.values())} 引擎"
                      + (f"（{vt_rep['label']}）" if vt_rep.get("label") else "")
                      + f" · [报告]({vt_rep.get('permalink')})")
        elif vt_rep.get("ok"):
            md.append("- VirusTotal：没见过这个哈希（不等于干净）")
        else:
            md.append(f"- VirusTotal：没查成（{vt_rep.get('error')}）")
    if exp["expires_at"]:
        md.append(f"- 隔离区到期：{exp['expires_at']}" + ("（已过期）" if exp["expired"] else ""))
    else:
        md.append("- 隔离区到期：不自动过期")
    if findings:
        md.append("")
        md.append("命中：")
        for f in findings[:10]:
            sample = (f.get("sample") or "")[:120].replace("\n", " ")
            md.append(f"- `{f['severity']}` {f['rule']}（{f['file']}）{f.get('note')}"
                      + (f" · `{sample}`" if sample else ""))
    md.append("")
    md.append(f"**结论**：{report['advice']}")

    payload = {"ok": True, "report": report, "markdown": "\n".join(md)}
    if args.out:
        dest = Path(args.out).expanduser().resolve()
        guard_system(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(("\n".join(md) if args.markdown else json.dumps(report, ensure_ascii=False, indent=2)),
                        encoding="utf-8")
        payload["written"] = str(dest)
        payload["written_format"] = "markdown" if args.markdown else "json"
    out(payload)


# ---------------------------------------------------------------- 入口

def _add_vt_flags(p):
    p.add_argument("--vt", action="store_true",
                   help="额外查一次 VirusTotal（只发哈希，绝不上传文件；需要 VT_API_KEY）")
    p.add_argument("--vt-key", default=None, help="显式传 VirusTotal key，优先于环境变量")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gh_safe", description="GitHub 安全取用（只读 + 沙箱 + 体检）")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--api", choices=["auto", "rest", "gh"], default=None,
                        help="传输方式：auto（默认，REST 优先、gh 兜底）/ rest / gh")

    sub.add_parser("doctor", parents=[common],
                   help="自检：API 通道与配额、沙箱目录、本机杀毒是否可用").set_defaults(func=cmd_doctor)

    s = sub.add_parser("search", parents=[common], help="搜索仓库")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=8)
    s.add_argument("--sort", choices=["stars", "best"], default="stars")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("repo", parents=[common], help="仓库概览（可带 README）")
    s.add_argument("repo")
    s.add_argument("--readme", action="store_true")
    s.set_defaults(func=cmd_repo)

    s = sub.add_parser("tree", parents=[common], help="列目录树")
    s.add_argument("repo")
    s.add_argument("--ref", default=None)
    s.add_argument("--path", default=None)
    s.add_argument("--limit", type=int, default=300)
    s.set_defaults(func=cmd_tree)

    s = sub.add_parser("read", parents=[common], help="远程读单个文本文件（不落盘）")
    s.add_argument("repo")
    s.add_argument("path")
    s.add_argument("--ref", default=None)
    s.add_argument("--max-bytes", type=int, default=200_000)
    s.set_defaults(func=cmd_read)

    s = sub.add_parser("releases", parents=[common], help="列 release 与附件")
    s.add_argument("repo")
    s.add_argument("--limit", type=int, default=5)
    s.set_defaults(func=cmd_releases)

    s = sub.add_parser("diff", parents=[common],
                       help="看 PR / 提交 / 两次提交之间改了什么，只扫新增行")
    s.add_argument("repo")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--pr", type=int, help="PR 编号")
    g.add_argument("--commit", default=None, help="提交 SHA，或 latest 表示最新一次提交")
    g.add_argument("--compare", default=None, help="BASE...HEAD（标签/分支/SHA 都行）")
    s.add_argument("--max-files", type=int, default=20, help="最多看多少个文件（默认 20，上限 100）")
    s.add_argument("--patch-chars", type=int, default=1500, help="每个文件返回的 patch 字数上限")
    s.add_argument("--no-patch", action="store_true", help="只返回命中与统计，不带 patch 文本")
    s.add_argument("--require-signature", action="store_true",
                   help="提交必须全部验签；否则判定至少提到 REVIEW")
    s.add_argument("--strict-deps", action="store_true",
                   help="依赖换名（疑似 typosquat）或从非官方源取包时，把判定至少提到 REVIEW")
    s.set_defaults(func=cmd_diff)

    s = sub.add_parser("fetch", parents=[common], help="下载到沙箱并自动体检")
    s.add_argument("repo", nargs="?", default=None)
    s.add_argument("--path", default=None, help="仓库内单文件路径")
    s.add_argument("--asset", default=None, help="release 附件名")
    s.add_argument("--zip", action="store_true", help="下载整包源码")
    s.add_argument("--url", default=None, help="直链（必须白名单域名）")
    s.add_argument("--ref", default=None, help="分支/标签；--asset 时可用 latest")
    s.add_argument("--name", default=None, help="保存文件名")
    s.add_argument("--max-mb", type=int, default=200)
    s.add_argument("--ttl", type=int, default=None,
                   help=f"隔离区保留分钟数，0=不过期（默认 {default_ttl_minutes()}，可用 AGENT_GITHUB_TTL_MIN 改）")
    s.add_argument("--sha256", default=None,
                   help="钉死内容摘要（64 位 hex，可带 sha256:）；不符直接 BLOCK")
    s.add_argument("--no-av", "--no-defender", dest="no_av", action="store_true", help="跳过杀毒引擎，只做静态体检")
    s.add_argument("--max-bytes", default=None,
                   help=f"隔离区总量上限，如 500MB / 2GB / 0=不限（默认 {default_max_bytes()}，可用 AGENT_GITHUB_MAX_BYTES 改）")
    _add_vt_flags(s)
    s.set_defaults(func=cmd_fetch)

    s = sub.add_parser("scan", parents=[common], help="重扫条目或任意本地路径")
    s.add_argument("target")
    s.add_argument("--no-av", "--no-defender", dest="no_av", action="store_true", help="跳过杀毒引擎，只做静态体检")
    s.add_argument("--sarif", default=None,
                   help="另存一份 SARIF 2.1.0（如 scan.json.sarif），可直接上传到 GitHub code scanning")
    _add_vt_flags(s)
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("inspect", parents=[common], help="压缩包清单体检（不解包）")
    s.add_argument("item")
    s.set_defaults(func=cmd_inspect)

    s = sub.add_parser("extract", parents=[common], help="只解出惰性文件")
    s.add_argument("item")
    s.set_defaults(func=cmd_extract)

    s = sub.add_parser("export", parents=[common], help="把体检通过的数据文件复制出沙箱")
    s.add_argument("item")
    s.add_argument("dest")
    s.set_defaults(func=cmd_export)

    sub.add_parser("list", parents=[common], help="列沙箱条目").set_defaults(func=cmd_list)

    s = sub.add_parser("purge", parents=[common], help="清理沙箱")
    s.add_argument("--all", action="store_true")
    s.add_argument("--expired", action="store_true", help="只清理已过 TTL 的条目")
    s.add_argument("--days", type=int, default=7)
    s.set_defaults(func=cmd_purge)

    s = sub.add_parser("report", parents=[common], help="把一个条目整理成可交付的结论（JSON + Markdown）")
    s.add_argument("item")
    s.add_argument("--out", default=None, help="写到文件；不给就只返回文本")
    s.add_argument("--markdown", action="store_true", help="--out 时写 Markdown 而不是 JSON")
    _add_vt_flags(s)
    s.set_defaults(func=cmd_report)
    return p


def main():
    args = build_parser().parse_args()
    ghapi.configure(getattr(args, "api", None))
    try:
        args.func(args)
    except SystemExit:
        raise
    except Exception as exc:
        out({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 5)


if __name__ == "__main__":
    main()
