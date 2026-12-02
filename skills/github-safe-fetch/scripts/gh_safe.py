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
import ghapi  # noqa: E402
import scanner  # noqa: E402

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


def get_manifest(item: Path) -> dict:
    f = item / "manifest.json"
    if not f.is_file():
        out({"ok": False, "error": f"不是有效沙箱条目（缺少 manifest.json）: {item}"}, 2)
    return json.loads(f.read_text(encoding="utf-8"))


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
        except Exception:
            pass
        out({"ok": False, "error": f"下载失败: {exc}", "url": url}, 3)

    mark_of_the_web(dest, url)
    return {"sha256": h.hexdigest(), "size": size, "final_url": final}


def mark_of_the_web(path: Path, url: str):
    """给文件打上「来自 Internet」标记，让 SmartScreen/Office 走受保护视图。"""
    if os.name != "nt":
        return
    try:
        with open(f"{path}:Zone.Identifier", "w", encoding="utf-8", newline="\r\n") as f:
            f.write(f"[ZoneTransfer]\r\nZoneId=3\r\nHostUrl={url}\r\n")
    except Exception:
        pass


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
    res = {
        "ok": True,
        "repo": info.get("full_name"),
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


def cmd_diff(args):
    """看 PR / 单次提交 / 两次提交之间「改了什么」，只对新增行跑规则。"""
    repo = args.repo.strip("/")
    max_files = max(1, min(int(args.max_files), 100))
    meta = {"scope": None}
    files = []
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
    else:
        out({"ok": False, "error": "必须给 --pr / --commit / --compare 之一"}, 2)

    rows, all_hits = [], []
    add_total = del_total = 0
    for f in files[:max_files]:
        path = f.get("filename") or ""
        patch = f.get("patch") or ""
        pairs = _patch_added_lines(patch) if patch else []
        hits = scanner.scan_added_lines(pairs) if pairs else []
        for h in hits:
            h["path"] = path
        all_hits.extend(hits)
        add_total += int(f.get("additions") or 0)
        del_total += int(f.get("deletions") or 0)
        row = {
            "path": path,
            "status": f.get("status"),
            "additions": f.get("additions"),
            "deletions": f.get("deletions"),
            "risk": scanner.classify(path)["risk"],
            # patch 缺失 = 二进制文件或改动过大，GitHub 不给文本，静态就没得看
            "patch_missing": bool(f.get("changes")) and not patch,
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

    if counts["critical"] or counts["high"]:
        verdict = "BLOCK"
    elif counts["medium"] or risky_paths or missing:
        verdict = "REVIEW"
    else:
        verdict = "PASS"

    notes = ["只扫新增行（+ 行）；删除行不参与判定，因为能执行的代码是加进去的"]
    if missing:
        notes.append("有文件拿不到 patch（二进制或改动过大），静态体检覆盖不到它们；要看内容得 fetch 进隔离区体检")
    if risky_paths:
        notes.append("改动里包含可执行/脚本文件，即使没命中规则也说明这次更新动到了能直接运行的东西")
    if listed_total > len(rows):
        notes.append(f"共 {listed_total} 个文件，只看了前 {len(rows)} 个（--max-files 可调）")
    if meta["scope"] == "compare" and meta.get("status") == "diverged":
        notes.append("两个提交已经分叉（diverged），这次比较的是共同祖先以来的改动")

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
            "notes": ["下载完成后文件立刻被本机杀毒删除或隔离，说明它已命中特征库；不再提供任何后续操作"],
        }
        put_manifest(item, manifest)
        out({"ok": True, "item_id": item_id, "dir": str(item), "file": str(target),
             "verdict": "BLOCK", "sha256": dl["sha256"], "size": dl["size"],
             "av": manifest["av"], "notes": manifest["notes"]})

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
        "notes": scan["notes"],
    }
    put_manifest(item, manifest)

    out({"ok": True, "item_id": item_id, "dir": str(item), "file": str(target),
         "verdict": scan["verdict"], "risk_kinds": scan["risk_kinds"],
         "sha256": dl["sha256"], "size": dl["size"],
         "av": scan["av"],
         "findings": [{"rule": f["rule"], "severity": f["severity"], "note": f["note"], "sample": f["sample"]}
                      for r in scan["files"] for f in r["findings"]][:15],
         "archive_flags": [{"file": os.path.basename(r["path"]), "flags": r["archive"].get("flags")}
                           for r in scan["files"] if r.get("archive")],
         "notes": scan["notes"]})


def cmd_scan(args):
    if args.target and (Path(args.target).is_dir() and (Path(args.target) / "manifest.json").is_file()):
        item = Path(args.target)
    elif args.target and (sandbox_root() / "items" / args.target).is_dir():
        item = sandbox_root() / "items" / args.target
    else:
        target = Path(args.target)
        if not target.exists():
            out({"ok": False, "error": f"路径不存在: {target}"}, 2)
        res = scanner.scan_path(target, use_av=not args.no_av)
        out({"ok": True, **res})
    res = scanner.scan_path(item / "files", use_av=not args.no_av)
    (item / "scan.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    man = get_manifest(item)
    man["verdict"] = res["verdict"]
    man["av"] = res["av"].get("status")
    put_manifest(item, man)
    out({"ok": True, "item_id": item.name, "verdict": res["verdict"], **{k: res[k] for k in ("risk_kinds", "av", "notes", "top_severity")},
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

    extracted, skipped = [], []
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
                        if len(extracted) >= 2000:
                            break
            else:
                skipped.append({"name": p.name, "why": "非 zip（tar/7z 请手动处理或只读清单）"})
        except Exception as exc:
            skipped.append({"name": p.name, "why": f"解包失败: {exc}"})
    out({"ok": True, "item_id": item.name, "dest": str(dest),
         "extracted_count": len(extracted), "extracted": extracted[:50],
         "skipped_count": len(skipped), "skipped": skipped[:50],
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
    copied, blocked = [], []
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
    if not copied:
        out({"ok": False, "error": "没有可导出的惰性文件（可执行/脚本与未通过体检的内容不许落地）",
             "blocked": blocked}, 2)
    out({"ok": True, "exported": copied, "blocked": blocked})


def cmd_list(_args):
    root = sandbox_root()
    rows = []
    for d in sorted((root / "items").iterdir(), key=lambda x: x.name, reverse=True):
        if not d.is_dir():
            continue
        try:
            m = get_manifest(d)
        except SystemExit:
            continue
        rows.append({k: m.get(k) for k in ("item_id", "created", "verdict", "file", "risk_kinds", "size")} | {"repo": (m.get("source") or {}).get("repo")})
        if len(rows) >= 50:
            break
    total = sum((d.stat().st_size for d in (root / "items").rglob("*") if d.is_file()), 0)
    out({"ok": True, "sandbox_root": str(root), "items": rows, "total_bytes": total})


def cmd_purge(args):
    root = sandbox_root()
    items = root / "items"
    removed, failed = [], []
    cutoff = time.time() - args.days * 86400
    for d in sorted(items.iterdir()):
        if not d.is_dir():
            continue
        if not args.all and d.stat().st_mtime > cutoff:
            continue
        guard_write(root, d)
        shutil.rmtree(d, ignore_errors=True)
        # 删除在本机可能被系统策略静默拦截，必须回读验证，不许谎报已清理
        (removed if not d.exists() else failed).append(d.name)
    out({"ok": True, "removed": removed, "removed_count": len(removed),
         "failed": failed, "failed_count": len(failed),
         "note": ("全部清理" if args.all else f"仅清理 {args.days} 天前的条目")
                 + ("；有条目被系统策略拦住，删除不掉，请手动删除目录：" + str(items) if failed else "")})


# ---------------------------------------------------------------- 入口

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
    s.add_argument("--no-av", "--no-defender", dest="no_av", action="store_true", help="跳过杀毒引擎，只做静态体检")
    s.set_defaults(func=cmd_fetch)

    s = sub.add_parser("scan", parents=[common], help="重扫条目或任意本地路径")
    s.add_argument("target")
    s.add_argument("--no-av", "--no-defender", dest="no_av", action="store_true", help="跳过杀毒引擎，只做静态体检")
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
    s.add_argument("--days", type=int, default=7)
    s.set_defaults(func=cmd_purge)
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
