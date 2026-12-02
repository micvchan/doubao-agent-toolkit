# -*- coding: utf-8 -*-
"""只读静态安全判定引擎。

设计前提：本模块绝不执行、绝不加载、绝不联网任何被扫描对象。
只做三件事：
  1) 按扩展名给文件定风险档（inert data / archive / script / binary / unknown）
  2) 对文本做恶意特征正则匹配（免杀、持久化、凭据窃取、勒索等）
  3) 对压缩包做「不落盘」清单体检（路径穿越、软链、内部可执行文件、压缩炸弹）
  4) 可选调用本机 Defender 做一次按需扫描（失败不伪造结果）

对外接口：
    scan_path(path, use_defender=True) -> dict
    inspect_archive(path) -> dict
    classify(name) -> dict
    text_findings(text) -> list
    scan_added_lines(pairs) -> list
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import tempfile as _tempfile
import time as _time
import zipfile
from pathlib import Path

TEXT_EXT = {
    ".txt", ".md", ".markdown", ".rst", ".adoc", ".json", ".jsonc", ".json5",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".env",
    ".csv", ".tsv", ".xml", ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".srt", ".vtt", ".log", ".sql", ".diff", ".patch", ".gitignore",
    ".gitattributes", ".editorconfig", ".lock", ".map", ".graphql", ".proto",
}

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".svg", ".avif", ".tif", ".tiff"}
MEDIA_EXT = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".mp4", ".mkv", ".webm", ".mov", ".avi"}
DOC_EXT = {".pdf", ".epub", ".txt~", ".rtf", ".odt", ".ods", ".odp", ".pages", ".numbers", ".key"}
DOC_MACRO_EXT = {".docm", ".xlsm", ".pptm", ".dotm", ".xlam", ".doc", ".xls", ".ppt"}  # 老格式/带宏 → 按脚本档

ARCHIVE_EXT = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz", ".7z", ".rar", ".zst", ".cab", ".iso", ".img"}

SCRIPT_EXT = {
    ".ps1", ".psm1", ".psd1", ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse",
    ".wsf", ".wsh", ".hta", ".sh", ".bash", ".zsh", ".fish", ".py", ".pyw",
    ".rb", ".pl", ".php", ".lua", ".ahk", ".au3", ".reg", ".inf", ".scf",
    ".lnk", ".url", ".desktop", ".applescript", ".vb", ".cs", ".java", ".go", ".rs", ".c", ".cpp", ".h",
}

BINARY_EXT = {
    ".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".dll", ".sys",
    ".drv", ".com", ".scr", ".cpl", ".ocx", ".pif", ".jar", ".war", ".apk", ".ipa",
    ".dmg", ".pkg", ".deb", ".rpm", ".appimage", ".vhd", ".vhdx", ".vmdk", ".bin",
    ".dat", ".so", ".dylib", ".elf", ".node", ".wasm",
}

# 规则：id, 严重度, 正则, 说明
RULES = [
    ("ps-iex", "high", r"(?i)\bInvoke-Expression\b|\bIEX\s*\(", "PowerShell 动态执行字符串"),
    ("ps-encoded", "high", r"(?i)\s-e(?:nc|ncodedcommand)?\s+[A-Za-z0-9+/=]{32,}", "PowerShell 编码命令（常见免杀手法）"),
    ("ps-download", "high", r"(?i)DownloadString|DownloadFile\(|DownloadData|Net\.WebClient|Invoke-RestMethod[^\n]*-OutFile", "把远程内容拉进内存/落地"),
    ("ps-bypass", "high", r"(?i)-ExecutionPolicy\s+Bypass|Set-ExecutionPolicy\s+(Bypass|Unrestricted|Hidden)", "绕过脚本执行策略"),
    ("ps-hidden", "medium", r"(?i)-WindowStyle\s+Hidden|-w\s+hidden|Start-Process[^\n]*-Verb\s+RunAs", "隐藏窗口或提权启动"),
    ("av-tamper", "critical", r"(?i)AmsiUtils|amsiInitFailed|Set-MpPreference[^\n]*(Disable|Exclusion)|Add-MpPreference[^\n]*ExclusionPath|DisableRealtimeMonitoring|WinDefend", "关闭/绕过杀毒软件"),
    ("lolbin", "high", r"(?i)certutil[^\n]*-decode|bitsadmin[^\n]*\/transfer|mshta\s+https?://|regsvr32[^\n]*scrobj|rundll32[^\n]*javascript:|wmic[^\n]*process[^\n]*call[^\n]*create", "滥用系统签名工具落地/执行"),
    ("download-exec", "high", r"(?i)(curl|wget|iwr|Invoke-WebRequest)[^\n|]*\|\s*(sudo\s+)?(ba|z|k|pw|fi)?sh\b", "下载后直接管道执行"),
    ("sched-persist", "high", r"(?i)schtasks[^\n]*\/create|Register-ScheduledTask|New-ScheduledTask|Start-Job[^\n]*-RunAs", "创建计划任务持久化"),
    ("reg-run", "high", r"(?i)\\CurrentVersion\\Run(Once)?\b|New-ItemProperty[^\n]*Run|reg(\.exe)?\s+add[^\n]*\\Run", "写注册表自启动"),
    ("wmi-persist", "high", r"(?i)__EventFilter|CommandLineEventConsumer|__FilterToConsumerBinding", "WMI 事件订阅持久化"),
    ("svc-install", "high", r"(?i)sc(\.exe)?\s+create|New-Service|InstallUtil|CreateService", "注册系统服务"),
    ("ransom", "critical", r"(?i)vssadmin[^\n]*delete[^\n]*shadows|wbadmin[^\n]*delete[^\n]*(catalog|backup)|bcdedit[^\n]*recoveryenabled\s+no|cipher\s+\/w", "删除卷影/备份（勒索软件特征）"),
    ("cred-theft", "critical", r"(?i)Login\s*Data|cookies\.sqlite|wallet\.dat|Local\s*State|NTDS\.dit|\bSAM\b|lsass|mimikatz|DPAPI", "读取浏览器/系统凭据"),
    ("keylog", "high", r"(?i)GetAsyncKeyState|SetWindowsHookEx|keylog|LogKeys", "键盘记录"),
    ("destructive", "critical", r"(?i)rm\s+-rf\s+\/(\s|$)|format\s+[a-z]:|del\s+\/[fsq]+\s|cipher\s+\/w|Remove-Item[^\n]*-Recurse[^\n]*-Force[^\n]*C:\\", "破坏性删除/擦除"),
    ("uac-bypass", "high", r"(?i)ConsentPromptBehaviorAdmin|fodhelper|computerdefaults|eventvwr[^\n]*msc", "UAC 绕过手法"),
    ("dyn-eval", "medium", r"(?i)\beval\s*\(|\bexec\s*\(|os\.system|subprocess\.(run|call|Popen)[^\n]*shell\s*=\s*True|child_process|Function\s*\(", "运行期动态执行代码"),
    ("b64-blob", "medium", r"[A-Za-z0-9+/]{220,}={0,2}", "超长 Base64 负载（可能内嵌二进制）"),
    ("net-raw", "low", r"(?i)\b\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}\b|\.onion\b|pastebin\.com|transfer\.sh|tmpfiles\.org", "硬编码 IP/匿名文件托管地址"),
    ("hidden-attr", "low", r"(?i)attrib\s+\+[hs]|\+s\s+\+h", "设置隐藏/系统属性"),
    ("enc-archive", "low", r"(?i)7z[^\n]*\s-p\S+|ZipFile[^\n]*password|Invoke-Expression[^\n]*FromBase64", "带密码压缩/Base64 解包（可规避扫描）"),
    ("sh-redirect", "low", r"(?i)>\s*\/etc\/(cron|passwd|sudoers)|authorized_keys", "篡改系统账户/定时文件"),
]

_DOUBLE_EXT = re.compile(r"(?i)\.(pdf|docx?|xlsx?|pptx?|jpg|jpeg|png|txt|csv|mp4|zip|rar|7z)\.(exe|scr|com|pif|bat|cmd|js|vbs|lnk|hta|jar)$")

# 规则分两类。能力（capability）= 这段代码能干什么；指标（indicator）= 为什么要干。
# 分开的理由很实际：`subprocess.run` 能跑命令，但它是每个工具都有的东西；
# 只有「能力」和「指标」出现在同一个文件里，才说明它打算干什么坏事。
# 单看能力就判高危，会把所有正常脚本都判成恶意；单看指标又容易误报。
CAPABILITY_RULES = {
    "ps-iex", "ps-download", "ps-hidden", "lolbin", "sched-persist",
    "reg-run", "wmi-persist", "svc-install", "dyn-eval", "enc-archive",
}
INDICATOR_RULES = {
    "ps-encoded", "ps-bypass", "av-tamper", "download-exec", "ransom",
    "cred-theft", "keylog", "destructive", "uac-bypass", "b64-blob",
    "net-raw", "hidden-attr", "sh-redirect",
}

_SEV_ORDER = ["low", "medium", "high", "critical"]


def _step(severity: str, delta: int) -> str:
    if severity not in _SEV_ORDER:
        return severity
    i = _SEV_ORDER.index(severity) + delta
    return _SEV_ORDER[max(0, min(len(_SEV_ORDER) - 1, i))]


def correlate(hits: list) -> tuple:
    """按「能力 + 指标」重算严重度，返回 (hits, summary)。

    同一文件里两类都命中：升级一级（真的在凑攻击链）。
    只有能力没有指标：降一级，并说明为什么降（不能因为能执行就判死）。
    只有指标：原样保留。
    """
    caps = [h for h in hits if h.get("rule") in CAPABILITY_RULES]
    inds = [h for h in hits if h.get("rule") in INDICATOR_RULES]
    if not hits:
        return [], {"mode": "none", "capability": 0, "indicator": 0}

    if caps and inds:
        for h in hits:
            if h.get("rule") in CAPABILITY_RULES:
                h["severity"] = _step(h["severity"], +1)
                h["correlation"] = "escalated"
        summary = {"mode": "chain", "capability": len(caps), "indicator": len(inds),
                   "note": "能力与威胁指标同时命中：按攻击链升级一级"}
    elif caps:
        for h in caps:
            h["severity"] = _step(h["severity"], -1)
            h["correlation"] = "downgraded"
        summary = {"mode": "capability-only", "capability": len(caps), "indicator": 0,
                   "note": "只有能力特征、没有威胁指标：降一级，仍需人工复核"}
    else:
        summary = {"mode": "indicator-only", "capability": 0, "indicator": len(inds),
                   "note": "只有威胁指标：按原档位"}

    hits.sort(key=lambda x: _SEV_ORDER[::-1].index(x["severity"]) if x["severity"] in _SEV_ORDER else 9)
    return hits, summary


def classify(name: str) -> dict:
    """按文件名给出风险档位。"""
    low = name.lower()
    ext = os.path.splitext(low)[1]
    if _DOUBLE_EXT.search(low):
        return {"risk": "binary", "ext": ext, "reason": "双扩展名伪装（如 invoice.pdf.exe）"}
    if ext in BINARY_EXT:
        return {"risk": "binary", "ext": ext, "reason": "可执行/安装包，运行即有完整本机权限"}
    if ext in DOC_MACRO_EXT:
        return {"risk": "script", "ext": ext, "reason": "Office 文档可携带宏代码"}
    if ext in SCRIPT_EXT:
        return {"risk": "script", "ext": ext, "reason": "脚本/源码，执行即获得当前用户权限"}
    if ext in ARCHIVE_EXT:
        return {"risk": "archive", "ext": ext, "reason": "压缩包，需先看清单再决定是否解包"}
    if ext in TEXT_EXT:
        return {"risk": "data", "ext": ext, "reason": "纯文本，不会自动执行"}
    if ext in IMAGE_EXT or ext in MEDIA_EXT or ext in DOC_EXT:
        return {"risk": "data", "ext": ext, "reason": "静态资源，不会自动执行"}
    if not ext:
        return {"risk": "unknown", "ext": "", "reason": "无扩展名，类型不明"}
    return {"risk": "unknown", "ext": ext, "reason": "未知扩展名"}


def sha256_file(path: Path, limit: int = 512 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _looks_text(blob: bytes) -> bool:
    if b"\x00" in blob[:4096]:
        return False
    try:
        blob[:4096].decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def text_findings(text: str, max_hits: int = 12) -> list:
    hits = []
    for rid, sev, pattern, note in RULES:
        found = 0
        sample = ""
        for m in re.finditer(pattern, text):
            found += 1
            if found == 1:
                s = max(0, m.start() - 40)
                sample = re.sub(r"\s+", " ", text[s:m.end() + 40]).strip()[:140]
            if found >= 3:
                break
        if found:
            hits.append({"rule": rid, "severity": sev, "count": found, "note": note, "sample": sample})
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    hits.sort(key=lambda x: order.get(x["severity"], 9))
    return hits[:max_hits]


def scan_added_lines(pairs, max_hits: int = 10) -> list:
    """只对 diff 的「新增行」跑规则，命中结果带行号。

    pairs = [(新文件行号, 该行文本)]
    只看加法不看减法：后门是加进去的，被删掉的代码不会执行。
    返回结构与 text_findings 一致，多一个 lines 字段（命中的行号）。
    """
    pairs = [(no, text or "") for no, text in (pairs or []) if text]
    hits = []
    for rid, sev, pattern, note in RULES:
        rx = re.compile(pattern)
        hit_lines, sample = [], ""
        for no, text in pairs:
            if rx.search(text):
                hit_lines.append(no)
                if not sample:
                    sample = text.strip()[:140]
                if len(hit_lines) >= 50:
                    break
        if hit_lines:
            hits.append({"rule": rid, "severity": sev, "count": len(hit_lines),
                         "note": note, "lines": hit_lines[:8], "sample": sample})
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    hits.sort(key=lambda x: order.get(x["severity"], 9))
    return hits[:max_hits]


def inspect_archive(path: Path, max_members: int = 300) -> dict:
    """只看清单，不解包。"""
    result = {"format": None, "member_count": 0, "total_uncompressed": 0, "flags": [], "members": []}
    names = []
    infos = []
    try:
        if zipfile.is_zipfile(path):
            result["format"] = "zip"
            with zipfile.ZipFile(path) as zf:
                for info in zf.infolist():
                    infos.append({"name": info.filename, "size": info.file_size,
                                  "link": bool(info.external_attr >> 16 & 0o170000 == 0o120000)})
                result["total_uncompressed"] = sum(i["size"] for i in infos)
        elif tarfile.is_tarfile(path):
            result["format"] = "tar"
            with tarfile.open(path) as tf:
                for m in tf.getmembers():
                    infos.append({"name": m.name, "size": m.size, "link": m.issym() or m.islnk()})
                result["total_uncompressed"] = sum(i["size"] for i in infos)
        else:
            return {"format": None, "error": "不是可识别的 zip/tar 包", "flags": ["unreadable"], "members": [], "member_count": 0, "total_uncompressed": 0}
    except Exception as exc:  # 损坏/加密/分卷
        return {"format": None, "error": f"清单读取失败: {exc}", "flags": ["unreadable"], "members": [], "member_count": 0, "total_uncompressed": 0}

    result["member_count"] = len(infos)
    flags = set()
    if len(infos) > 5000:
        flags.add("member-flood")
    for i in infos:
        n = i["name"]
        if i["link"]:
            flags.add("symlink")
        if n.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", n) or "..\\" in n or "../" in n:
            flags.add("path-traversal")
        base = os.path.basename(n.replace("\\", "/"))
        c = classify(base)
        if c["risk"] == "binary":
            flags.add("contains-binary")
        elif c["risk"] == "script":
            flags.add("contains-script")
        if base.startswith(".") and c["risk"] != "data":
            flags.add("hidden-member")
        names.append({"name": n, "size": i["size"], "risk": c["risk"]})
    compressed = max(path.stat().st_size, 1)
    ratio = result["total_uncompressed"] / compressed
    if result["total_uncompressed"] > 600 * 1024 * 1024 or (ratio > 120 and path.stat().st_size > 5 * 1024 * 1024):
        flags.add("zip-bomb")
    result["ratio"] = round(ratio, 2)
    result["flags"] = sorted(flags)
    result["members"] = names[:max_members]
    result["truncated"] = len(names) > max_members
    return result


def _finddefender() -> str | None:
    if os.name != "nt":
        return None
    base = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows Defender" / "Platform"
    if not base.is_dir():
        return shutil.which("MpCmdRun.exe")
    for sub in sorted(base.iterdir(), reverse=True):
        exe = sub / "MpCmdRun.exe"
        if exe.is_file():
            return str(exe)
    return shutil.which("MpCmdRun.exe")


def defender_scan(target: Path, timeout: int = 240) -> dict:
    exe = _finddefender()
    if not exe:
        return {"status": "unavailable", "detail": "未找到 MpCmdRun.exe"}
    try:
        proc = subprocess.run([exe, "-Scan", "-ScanType", "3", "-File", str(target)],
                              capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "detail": f"超过 {timeout}s 未返回"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)[:200]}
    out = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode("utf-8", "replace")
    flat = re.sub(r"\s+", " ", out).strip()[:400]
    if re.search(r"0x8[0-9A-Fa-f]{7}", out):
        return {"status": "unavailable", "detail": "Defender 服务不可用（本机未启用实时防护）：" + flat, "exit": proc.returncode}
    if re.search(r"(?i)no threats|未发现|没有发现|found no", out):
        return {"status": "clean", "detail": flat, "exit": proc.returncode}
    if re.search(r"(?i)threat|发现|病毒|恶意", out):
        return {"status": "threat", "detail": flat, "exit": proc.returncode}
    return {"status": "unknown", "detail": flat or f"exit={proc.returncode}", "exit": proc.returncode}


def _find_kaspersky() -> str | None:
    """找卡巴斯基控制台接口 avp.com（KIS/KES 21.x 都带）。"""
    if os.name != "nt":
        return None
    cands = []
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env)
        if not base:
            continue
        root = Path(base) / "Kaspersky Lab"
        if root.is_dir():
            cands += sorted(root.glob("*/avp.com"))
            cands += sorted(root.glob("*/*/avp.com"))
    exe = shutil.which("avp.com")
    if exe:
        cands.append(Path(exe))
    for c in cands:
        if c.is_file():
            return str(c)
    return None


def _read_text_any(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw.decode("utf-8-sig", "replace")
    for enc in ("utf-8", "cp936", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


# 报告里每命中一行：<时间>\t<文件路径>\t<动作>\t<威胁名>
_KL_HIT = re.compile(r"(?m)^[^\t]*\t(?P<file>[^\t]+?)\t(?P<action>detected|suspicion[^\t]*|deleted|quarantined|disinfected|cured|skipped)\t?(?P<threat>[^\t\r\n]*)")
_KL_STAT = {"processed": "Processed objects", "ok": "Total OK", "detected": "Total detected",
            "suspicion": "Suspicions", "skipped": "Total skipped", "encrypted": "Password protected",
            "corrupted": "Corrupted", "errors": "Errors"}


def kaspersky_scan(target: Path, timeout: int = 300) -> dict:
    exe = _find_kaspersky()
    if not exe:
        return {"engine": "kaspersky", "status": "unavailable", "detail": "未找到 avp.com"}
    stamp = f"{os.getpid()}-{int(_time.time())}"
    report = Path(_tempfile.gettempdir()) / f"kl-scan-{stamp}.txt"
    cmd = [exe, "SCAN", str(target), f"/R:{report}"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        report.unlink(missing_ok=True)
        return {"engine": "kaspersky", "status": "timeout", "detail": f"卡巴斯基扫描超过 {timeout}s 未返回"}
    except Exception as exc:
        report.unlink(missing_ok=True)
        return {"engine": "kaspersky", "status": "error", "detail": str(exc)[:200]}
    console = ((proc.stdout or b"") + (proc.stderr or b"")).decode("utf-8", "replace")
    console = re.sub(r"\s+", " ", console).strip()[:300]
    text = ""
    if report.is_file():
        try:
            text = _read_text_any(report)
        except Exception as exc:
            text = f"__read_error__ {exc}"
        finally:
            report.unlink(missing_ok=True)
    if re.search(r"(?i)Unknown parameter|KAVShellSTART failed|0x8[0-9A-Fa-f]{7}", console or text):
        return {"engine": "kaspersky", "status": "unavailable",
                "detail": "avp.com 拒绝执行（可能是自保护/密码保护/参数不支持）：" + console, "exit": proc.returncode}
    if not text:
        return {"engine": "kaspersky", "status": "unknown", "detail": "没拿到扫描报告：" + console, "exit": proc.returncode}

    stats = {}
    for k, label in _KL_STAT.items():
        m = re.search(rf";\s*{re.escape(label)}:\s*(\d+)", text)
        if m:
            stats[k] = int(m.group(1))

    threats, seen = [], set()
    for m in _KL_HIT.finditer(text):
        action = m.group("action").lower()
        if action.startswith("skipped"):
            continue
        f, t = m.group("file").strip(), (m.group("threat") or "").strip()
        key = (f, t)
        if key in seen:
            continue
        seen.add(key)
        threats.append({"file": f, "action": action, "threat": t})

    if threats:
        status = "threat"
    elif stats.get("processed") or stats.get("ok"):
        status = "clean"
    else:
        status = "unknown"
    return {"engine": "kaspersky", "status": status, "threats": threats, "stats": stats,
            "detail": f"hits={len(threats)}; " + ("; ".join(f"{k}={v}" for k, v in stats.items()) or console),
            "exit": proc.returncode}


def av_engines() -> list:
    rows = []
    kl = _find_kaspersky()
    if kl:
        rows.append({"engine": "kaspersky", "path": kl})
    df = _finddefender()
    if df:
        rows.append({"engine": "defender", "path": df})
    return rows


def av_scan(target: Path, timeout: int = 300) -> dict:
    """优先用卡巴斯基（本机装的就是它），退而用 Defender，都没有就如实说没有。"""
    kl = kaspersky_scan(target, timeout=timeout)
    if kl["status"] in ("clean", "threat", "unknown"):
        return kl
    others = av_engines()
    if any(e["engine"] == "defender" for e in others):
        d = defender_scan(target, timeout=min(timeout, 240))
        d["engine"] = "defender"
        if d["status"] in ("clean", "threat"):
            return d
        return {"engine": "none", "status": "unavailable",
                "detail": f"卡巴斯基：{kl.get('detail')}；Defender：{d.get('detail')}"}
    return {"engine": "none", "status": "unavailable", "detail": kl.get("detail") or "没有可用的命令行杀毒"}


def scan_path(path: Path, use_av: bool = True) -> dict:
    """扫描单个文件或目录，返回判定结果（不执行任何内容）。"""
    path = Path(path)
    if not path.exists():
        return {"verdict": "BLOCK", "error": f"路径不存在: {path}"}

    files = []
    if path.is_dir():
        for p in sorted(path.rglob("*")):
            if p.is_file() and not p.is_symlink():
                files.append(p)
            if len(files) >= 400:
                break
    else:
        files = [path]

    file_reports = []
    worst = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    top_sev = None

    for p in files:
        cls = classify(p.name)
        rep = {"path": str(p), "size": p.stat().st_size, "risk": cls["risk"], "ext": cls["ext"],
               "reason": cls["reason"], "findings": [], "correlation": None, "archive": None}
        try:
            rep["sha256"] = sha256_file(p)
        except Exception:
            rep["sha256"] = None

        blob = b""
        if rep["size"] <= 4 * 1024 * 1024:
            try:
                blob = p.read_bytes()
            except Exception:
                blob = b""

        if rep["risk"] == "unknown" and blob and _looks_text(blob):
            rep["risk"] = "data"
            rep["reason"] = "无扩展名但内容为纯文本"

        if cls["risk"] == "archive" and blob:
            rep["archive"] = inspect_archive(p)
            af = rep["archive"].get("flags", [])
            if "path-traversal" in af or "symlink" in af or "unreadable" in af:
                rep["findings"].append({"rule": "archive-" + ("traversal" if "path-traversal" in af else ("symlink" if "symlink" in af else "unreadable")),
                                        "severity": "high" if "unreadable" not in af else "medium",
                                        "count": 1, "note": "压缩包内含路径穿越/软链接或结构异常", "sample": ", ".join(af)})
            if "zip-bomb" in af:
                rep["findings"].append({"rule": "archive-bomb", "severity": "high", "count": 1,
                                        "note": "解压后体积异常（压缩炸弹）", "sample": f"ratio={rep['archive'].get('ratio')}"})
            if "contains-binary" in af:
                rep["findings"].append({"rule": "archive-binary", "severity": "medium", "count": 1,
                                        "note": "包内含可执行文件，解包后切勿运行", "sample": ", ".join(af)})
        elif blob and (cls["risk"] in ("data", "script", "unknown") or _looks_text(blob)):
            text = blob.decode("utf-8", "replace") if _looks_text(blob) else blob.decode("latin-1", "replace")
            rep["findings"], rep["correlation"] = correlate(text_findings(text))
        elif cls["risk"] == "binary":
            rep["findings"] = [{"rule": "binary-blob", "severity": "medium", "count": 1,
                                "note": "二进制无法静态读懂，只能依赖杀毒引擎与隔离运行", "sample": ""}]

        for f in rep["findings"]:
            if top_sev is None or worst[f["severity"]] < worst[top_sev]:
                top_sev = f["severity"]
        file_reports.append(rep)

    av_status = {"engine": "none", "status": "skipped", "detail": "未启用"}
    if use_av:
        av_status = av_scan(path)

    # 杀软可能在扫描时直接处置掉文件，这种情况本身就是要报给用户的结论
    vanished = [str(p) for p in files if not p.exists()]

    risks = {r["risk"] for r in file_reports}
    has = lambda sev: any(f["severity"] == sev for r in file_reports for f in r["findings"])

    if av_status["status"] == "threat" or vanished or has("critical") or has("high"):
        verdict = "BLOCK"
    elif has("medium") or risks & {"binary", "archive", "script", "unknown"}:
        verdict = "REVIEW"
    else:
        verdict = "PASS"

    notes = []
    if av_status.get("threats"):
        for t in av_status["threats"][:3]:
            notes.append(f"杀毒引擎报毒：{t.get('threat') or '未知威胁'}（{os.path.basename(t.get('file', ''))}）")
    if vanished:
        notes.append("扫描期间文件被本机杀毒直接处置（隔离或删除），说明它已经进了黑名单")
    if av_status["status"] in ("unavailable", "error", "timeout", "unknown", "skipped"):
        notes.append("本机杀毒没给出结论，本次判定仅基于静态特征，不等于『无毒』")
    if av_status["status"] == "unavailable":
        notes.append("需要运行该内容时不要用本机，切到可随时重置的 Linux 云主机环境")
    if risks & {"binary", "script"}:
        notes.append("运行可执行文件/脚本即等于把本机交给作者，务必先确认来源与用途")

    chains = [r for r in file_reports if (r.get("correlation") or {}).get("mode") == "chain"]
    cap_only = [r for r in file_reports if (r.get("correlation") or {}).get("mode") == "capability-only"]
    if chains:
        notes.append(f"{len(chains)} 个文件同时命中能力与威胁指标，按攻击链升级了一级（{os.path.basename(chains[0]['path'])} 等）")
    if cap_only:
        notes.append(f"{len(cap_only)} 个文件只有能力特征、没有威胁指标，已各自降一级（{os.path.basename(cap_only[0]['path'])} 等）："
                     "这是『不因为它能执行就判死』，并不等于安全，仍需人工看一眼")

    return {
        "verdict": verdict,
        "top_severity": top_sev,
        "target": str(path),
        "file_count": len(file_reports),
        "risk_kinds": sorted(risks),
        "correlation": {"chain": len(chains), "capability_only": len(cap_only)},
        "av": av_status,
        "vanished": vanished,
        "notes": notes,
        "files": file_reports[:40],
        "files_truncated": len(file_reports) > 40,
    }


_SARIF_LEVEL = {"critical": "error", "high": "error", "medium": "warning", "low": "note"}


def to_sarif(result: dict, version: str = "", base: str | None = None) -> dict:
    """把 scan_path 的结果翻成 SARIF 2.1.0。

    只做格式转换：不重新判定、不改严重度、不补新发现。
    GitHub code scanning 要相对 URI，所以路径相对 base（默认扫描目标）算；
    落在 base 之外的，只留文件名，免得把本机绝对路径写进公开的告警里。
    """
    root = Path(base or result.get("target") or ".").resolve()
    if root.is_file():
        root = root.parent

    def uri(p: str) -> str:
        try:
            return Path(p).resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            return Path(p).name

    rules, rows = {}, []
    for rep in result.get("files") or []:
        for f in rep.get("findings") or []:
            rid = f.get("rule") or "unknown"
            if rid not in rules:
                rules[rid] = {
                    "id": rid,
                    "shortDescription": {"text": f.get("note") or rid},
                    "defaultConfiguration": {"level": _SARIF_LEVEL.get(f.get("severity"), "warning")},
                    "properties": {"category": "capability" if rid in CAPABILITY_RULES else "indicator"},
                }
            msg = f.get("note") or rid
            if f.get("sample"):
                msg = f"{msg}: {f['sample']}"
            row = {
                "ruleId": rid,
                "level": _SARIF_LEVEL.get(f.get("severity"), "warning"),
                "message": {"text": msg},
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": uri(rep.get("path") or "")}}}],
                "properties": {"severity": f.get("severity"), "count": f.get("count", 1)},
            }
            if f.get("correlation"):
                row["properties"]["correlation"] = f["correlation"]
            rows.append(row)

    driver = {
        "name": "github-safe-fetch",
        "informationUri": "https://github.com/micvchan/doubao-agent-toolkit",
        "rules": list(rules.values()),
    }
    if version:
        # 只有调用方明确给了版本才写：版本号只留一处（mcp_server.VERSION），不在这里再抄一遍
        driver["version"] = version

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": driver},
            "properties": {"verdict": result.get("verdict"),
                           "av": (result.get("av") or {}).get("status")},
            "results": rows,
        }],
    }


if __name__ == "__main__":
    import json
    import sys

    target = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(json.dumps(scan_path(target), ensure_ascii=False, indent=2))
