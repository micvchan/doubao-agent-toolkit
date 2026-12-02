# -*- coding: utf-8 -*-
"""Mark-of-the-Web for files that leave the sandbox.

`fetch` already marks what it downloads. `extract` and `export` write *new*
files — unzipped documents, copies handed to the user — and a fresh file carries
no marker, so Windows treats it as locally produced and trusted: Office opens it
without Protected View, macros run with one click, SmartScreen does not look.

The marker is an NTFS alternate data stream next to the file:

    <file>:Zone.Identifier
    [ZoneTransfer]
    ZoneId=3
    HostUrl=https://github.com/owner/repo/releases/download/...

Two honest limits, both reported rather than papered over:

* It is a hint, not a boundary. Anybody can clear it, and it does not survive a
  copy to FAT32, exFAT, a network share, or a non-NTFS volume.
* It only exists on NTFS. On Linux and macOS this module reports
  `supported: false` and the caller carries on — the extraction itself must never
  fail because a marker cannot be written.
"""

import os
from pathlib import Path

STREAM = "Zone.Identifier"
ZONE_INTERNET = 3
MAX_URL = 2048

_probe_cache = {}


def _is_windows() -> bool:
    return os.name == "nt"


def _clean(text):
    """One line only: a newline here would let a URL forge extra stream fields."""
    return "".join(ch for ch in str(text or "") if ch not in "\r\n").strip()[:MAX_URL]


def _stream_path(path: Path) -> str:
    raw = str(Path(path).resolve())
    if raw.startswith("\\\\?\\"):
        return raw + ":" + STREAM
    # The \\?\ form lifts the 260-character limit; ADS syntax needs the prefix
    # in front of the drive, not in the middle.
    if len(raw) >= 240:
        return "\\\\?\\" + raw + ":" + STREAM
    return raw + ":" + STREAM


def supported(directory) -> dict:
    """Can this directory hold an alternate data stream? Cached per volume."""
    if not _is_windows():
        return {"supported": False, "reason": "alternate data streams are an NTFS feature; 本机不是 Windows"}

    target = Path(directory)
    try:
        target = target.resolve()
    except OSError:
        pass
    drive = os.path.splitdrive(str(target))[0].upper() or "?"
    if drive in _probe_cache:
        return _probe_cache[drive]

    probe = target / ".motw-probe"
    result = {"supported": False, "reason": "无法确认该卷支持备用数据流"}
    try:
        probe.write_bytes(b"probe")
        try:
            Path(_stream_path(probe)).write_text("[ZoneTransfer]\nZoneId=3\n", encoding="ascii")
            result = {"supported": True, "reason": ""}
        except OSError as exc:
            result = {"supported": False, "reason": f"该卷不保存备用数据流（{exc.__class__.__name__}）："
                                                    "FAT32/exFAT/网络共享都会丢标记"}
    finally:
        for victim in (_stream_path(probe), str(probe)):
            try:
                os.remove(victim)
            except OSError:
                pass
    _probe_cache[drive] = result
    return result


def mark(path, url: str = "") -> dict:
    """Write the marker on one file. Never raises: the file is the point."""
    if not _is_windows():
        # On POSIX "name:Zone.Identifier" is an ordinary filename, not a stream.
        # Writing it would scatter junk files next to the user's data.
        return {"marked": False, "reason": "not windows: no alternate data streams"}
    p = Path(path)
    try:
        exists = p.is_file()
    except OSError:
        exists = False
    if not exists:
        return {"marked": False, "reason": "文件不存在"}

    body = ["[ZoneTransfer]", f"ZoneId={ZONE_INTERNET}"]
    host = _clean(url)
    if host.startswith(("http://", "https://")):
        body.append(f"HostUrl={host}")
        body.append(f"ReferrerUrl={host}")

    try:
        Path(_stream_path(p)).write_text("\n".join(body) + "\n", encoding="ascii")
    except OSError as exc:
        return {"marked": False, "reason": f"{exc.__class__.__name__}: {exc}"}
    return {"marked": True, "reason": ""}


def read(path) -> str:
    """The marker text, for tests and for `report`. Empty string when absent."""
    try:
        return Path(_stream_path(Path(path))).read_text(encoding="ascii", errors="replace")
    except OSError:
        return ""


def summarize(results) -> dict:
    """Collapse per-file results so a caller can say one sentence about it."""
    results = list(results or [])
    marked = sum(1 for r in results if r.get("marked"))
    first_reason = next((r.get("reason") for r in results if r.get("reason")), "")
    return {
        "marked": marked,
        "unmarked": len(results) - marked,
        "supported": marked > 0 or not results,
        "reason": first_reason,
    }

