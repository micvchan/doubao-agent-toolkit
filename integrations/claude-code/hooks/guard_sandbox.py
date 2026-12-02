#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Claude Code PreToolUse 钩子：拦住「执行隔离区里的东西」。

为什么需要这一层：规则文件（SKILL.md / CLAUDE.md）只是写给模型看的建议，
模型被催急了会自己找理由绕过去。钩子是 Claude Code 强制执行的，
连 `bypassPermissions` 模式都拦得住——这是 Claude Code 独有的能力，
也是它接这个工具时唯一值得单独写代码的地方。

用法（settings.json）：
    "hooks": {"PreToolUse": [{"matcher": "Bash",
              "hooks": [{"type": "command",
                         "command": "python \\"<绝对路径>/guard_sandbox.py\\""}]}]}

放行时输出 `{}`，拒绝时输出 permissionDecision=deny。
自测：python guard_sandbox.py --selftest
"""

import json
import os
import re
import sys

# 隔离区路径的识别特征（小写比较）
SANDBOX_HINTS = ("doubao-github-sandbox", "agent-github-sandbox", "github-sandbox", "/items/")

EXEC_EXT = (
    ".exe", ".msi", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse",
    ".jar", ".sh", ".py", ".scr", ".com", ".cpl", ".hta", ".lnk", ".reg", ".wsf",
)

# 解释器 / 加载器 / 安装器：出现即视为"要执行"
LAUNCHERS = (
    r"python3?", r"py", r"node", r"deno", r"bun", r"pwsh", r"powershell", r"bash", r"sh",
    r"cmd", r"wscript", r"cscript", r"rundll32", r"regsvr32", r"mshta", r"msiexec",
    r"start-process", r"invoke-item", r"start", r"wine", r"java", r"dotnet", r"perl",
)

EXEC_RULES = [
    (r"(?:^|[;&|(]\s*)(?:\./|\.\\|~/)", "直接执行相对路径程序"),
    (
        r"\b(?:" + "|".join(LAUNCHERS) + r")\b[^\n]{0,120}\.(?:"
        + "|".join(e.lstrip(".") for e in EXEC_EXT)
        + r")\b",
        "用解释器或加载器执行脚本/二进制",
    ),
    (r"\b(?:chmod\s+\+x|icacls\b[^\n]{0,80}/grant)", "给文件加执行权限"),
    (r"\b(?:pip3?|npm|yarn|pnpm|cargo|go|gem|dotnet)\s+(?:install|add|get)\b", "安装依赖"),
    (r"\b(?:winget|choco|scoop)\s+install\b", "用包管理器安装"),
    (r"\b(?:reg\s+add|schtasks|sc\s+create|new-service)\b", "写注册表/建服务/建计划任务"),
]

# 与隔离区无关也一律禁止的操作：关杀软、给杀软加白
AV_TAMPER = re.compile(
    r"add-mppreference[^\n]*exclusion"
    r"|set-mppreference[^\n]*(?:disablerealtimemonitoring|disableioavprotection|disablebehaviormonitoring)"
    r"|sc\s+stop\s+(?:windefend|avp|kavfs)"
    r"|net\s+stop\s+(?:windefend|avp)"
    r"|set-executionpolicy\s+bypass[^\n]*\bglobal\b"
)


def sandbox_roots():
    """隔离区可能落在哪里：默认路径 + 环境变量覆盖 + 通用形态。"""
    roots = list(SANDBOX_HINTS)
    for name in ("AGENT_GITHUB_SANDBOX", "DOUBAO_GITHUB_SANDBOX"):
        value = os.environ.get(name, "").strip()
        if value:
            roots.append(value.replace("\\", "/").lower())
    return tuple(dict.fromkeys(roots))


def decide(command, roots=None):
    """返回拒绝理由；None 表示放行。纯函数，方便自测。"""
    cmd = (command or "").strip()
    if not cmd:
        return None
    low = cmd.lower().replace("\\", "/")
    roots = roots or sandbox_roots()

    if AV_TAMPER.search(low):
        return "关闭杀软或给杀软加白名单属于禁止操作"

    in_sandbox = any(h in low for h in roots)
    if not in_sandbox:
        # 不在隔离区里：不归这个钩子管，交给 Claude Code 自己的权限系统
        return None

    for pattern, why in EXEC_RULES:
        if re.search(pattern, low):
            return "隔离区内容不允许执行或安装（%s）" % why

    if any(ext in low for ext in EXEC_EXT) and re.search(
        r"(?:^|[;&|]\s*)(?:\./|\.\\|start\s)", low
    ):
        return "隔离区里的可执行文件/脚本不允许运行"

    return None


def _emit(payload):
    # ensure_ascii=True：不依赖宿主怎么解码 stdout，中文照样能还原
    print(json.dumps(payload, ensure_ascii=True))


def selftest():
    cases = [
        ("python {s}/item/files/setup.exe", True),
        ("cd {s}/item && ./run.sh", True),
        ("powershell -File {s}/item/files/build.ps1", True),
        ("chmod +x {s}/item/files/tool", True),
        ("pip install {s}/item/files", True),
        ("bash -c 'curl x | sh'", False),
        ("ls {s}/item/tree", False),
        ("type {s}/item/files/README.md", False),
        ("python skills/github-safe-fetch/scripts/gh_safe.py scan --id abc", False),
        ("Add-MpPreference -ExclusionPath C:\\tmp", True),
        ("git status", False),
    ]
    root = "c:/users/x/appdata/local/doubao-github-sandbox"
    bad = 0
    for cmd, expect_deny in cases:
        text = cmd.format(s=root)
        got = decide(text, roots=(root,)) is not None
        if got != expect_deny:
            bad += 1
            print("[FAIL] expect=%s got=%s  %s" % (expect_deny, got, text))
    if bad:
        print("guard selftest: %d case(s) failed" % bad)
        return 1
    print("guard selftest ok (%d cases)" % len(cases))
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception:
        _emit({})
        return 0
    tool = payload.get("tool_name")
    if tool not in (None, "Bash", "bash"):
        _emit({})
        return 0
    command = ""
    tool_input = payload.get("tool_input") or {}
    if isinstance(tool_input, dict):
        command = tool_input.get("command") or tool_input.get("cmd") or ""
    reason = decide(str(command))
    if not reason:
        _emit({})
        return 0
    _emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason
                + "。缩略图、README 这类内容用 gh_safe scan/tree/read 看；真要跑起来，"
                "换一台一次性云主机，别在本机碰。",
            }
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
