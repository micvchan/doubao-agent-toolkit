#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 github-safe-fetch 装进各个 AI 宿主，用各家自己的格式。

    python integrations/install.py --list
    python integrations/install.py --target claude-code
    python integrations/install.py --target cursor --project D:/code/foo
    python integrations/install.py --target codex --dry-run
    python integrations/install.py --target gemini-cli --force

只会做三件事：替换 {{MCP}} 这类占位符、写到目标位置、写完做语法校验。
不覆盖已有文件（除非 --force），不改你的模型/权限设置，不联网。
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SKILL = REPO / "skills" / "github-safe-fetch"
HOME = Path.home()
APPDATA = Path(os.environ.get("APPDATA") or (HOME / "AppData" / "Roaming"))
IS_MAC = sys.platform == "darwin"
CLAUDE_DESKTOP = (
    HOME / "Library" / "Application Support" / "Claude"
    if IS_MAC
    else APPDATA / "Claude"
)

TARGETS = {
    "claude-code": {
        "desc": "Claude Code — MCP + PreToolUse 钩子 + /gh-audit 命令",
        "scope": "project",
        "root": "{project}/.claude",
        "files": [
            ("claude-code/mcp.json", "{project}/.mcp.json", "copy"),
            ("claude-code/hooks/guard_sandbox.py", "{root}/hooks/guard_sandbox.py", "copy"),
            ("claude-code/commands/gh-audit.md", "{root}/commands/gh-audit.md", "copy"),
        ],
        "manual": [
            ("claude-code/settings.fragment.json",
             "并进 {project}/.claude/settings.json 的 hooks.PreToolUse（不自动写，避免覆盖你现有配置）"),
        ],
    },
    "claude-desktop": {
        "desc": "Claude Desktop — MCP 配置 + 项目指令文本",
        "scope": "user",
        "root": "{claude_desktop}",
        "files": [
            ("claude-desktop/claude_desktop_config.json",
             "{claude_desktop}/claude_desktop_config.json", "merge-json"),
            ("claude-desktop/project-instructions.md",
             "{claude_desktop}/github-safe-fetch-instructions.md", "copy"),
        ],
        "manual": [],
    },
    "codex": {
        "desc": "Codex CLI — config.toml 的 mcp_servers + AGENTS.md",
        "scope": "user",
        "root": "{home}/.codex",
        "files": [
            ("codex/config.toml", "{home}/.codex/config.toml", "append-toml"),
            ("codex/AGENTS.md", "{home}/.codex/AGENTS.md", "copy"),
        ],
        "manual": [],
    },
    "gemini-cli": {
        "desc": "Gemini CLI — 扩展包（清单 + 上下文 + 斜杠命令 + scripts）",
        "scope": "user",
        "root": "{home}/.gemini/extensions/github-safe-fetch",
        "files": [
            ("gemini-cli/gemini-extension.json", "{root}/gemini-extension.json", "copy"),
            ("gemini-cli/GEMINI.md", "{root}/GEMINI.md", "copy"),
            ("gemini-cli/commands/gh-audit.toml", "{root}/commands/gh-audit.toml", "copy"),
        ],
        "scripts": True,
        "manual": [],
    },
    "cursor-user": {
        "desc": "Cursor（用户级）— ~/.cursor/mcp.json",
        "scope": "user",
        "root": "{home}/.cursor",
        "files": [("cursor/mcp.json", "{home}/.cursor/mcp.json", "merge-json")],
        "manual": [],
    },
    "cursor": {
        "desc": "Cursor（项目级）— .cursor/mcp.json + .mdc 规则",
        "scope": "project",
        "root": "{project}/.cursor",
        "files": [
            ("cursor/mcp.json", "{project}/.cursor/mcp.json", "merge-json"),
            ("cursor/rules/github-safe-fetch.mdc",
             "{project}/.cursor/rules/github-safe-fetch.mdc", "copy"),
        ],
        "manual": [],
    },
    "windsurf": {
        "desc": "Windsurf（用户级）— mcp_config.json",
        "scope": "user",
        "root": "{home}/.codeium/windsurf",
        "files": [
            ("windsurf/mcp_config.json",
             "{home}/.codeium/windsurf/mcp_config.json", "merge-json"),
        ],
        "manual": [],
    },
    "windsurf-project": {
        "desc": "Windsurf（项目级）— .windsurf/rules 规则",
        "scope": "project",
        "root": "{project}/.windsurf",
        "files": [
            ("windsurf/rules/github-safe-fetch.md",
             "{project}/.windsurf/rules/github-safe-fetch.md", "copy"),
        ],
        "manual": [],
    },
    "cline": {
        "desc": "Cline（用户级）— cline_mcp_settings.json",
        "scope": "user",
        "root": "{home}/.cline/data/settings",
        "files": [
            ("cline/cline_mcp_settings.json",
             "{home}/.cline/data/settings/cline_mcp_settings.json", "merge-json"),
        ],
        "manual": [],
    },
    "cline-project": {
        "desc": "Cline（项目级）— .cline/mcp.json + .clinerules",
        "scope": "project",
        "root": "{project}/.cline",
        "files": [
            ("cline/cline_mcp_settings.json", "{project}/.cline/mcp.json", "merge-json"),
            ("cline/.clinerules/github-safe-fetch.md",
             "{project}/.clinerules/github-safe-fetch.md", "copy"),
        ],
        "manual": [],
    },
    "continue": {
        "desc": "Continue（用户级）— ~/.continue/config.yaml",
        "scope": "user",
        "root": "{home}/.continue",
        "files": [
            ("continue/config.yaml", "{home}/.continue/config.yaml", "append-yaml"),
            ("continue/rules/github-safe-fetch.md",
             "{home}/.continue/rules/github-safe-fetch.md", "copy"),
        ],
        "manual": [],
    },
    "copilot-vscode": {
        "desc": "VS Code / Copilot — .mcp.json + copilot-instructions.md",
        "scope": "project",
        "root": "{project}",
        "files": [
            ("copilot-vscode/mcp.json", "{project}/.mcp.json", "merge-json"),
            ("copilot-vscode/copilot-instructions.md",
             "{project}/.github/copilot-instructions.md", "copy"),
        ],
        "manual": [],
    },
    "cherry-studio": {
        "desc": "Cherry Studio — 只能在 UI 里粘贴，无可写文件",
        "scope": "manual",
        "root": "",
        "files": [],
        "manual": [("cherry-studio/README.md", "按 README 里的 JSON 在设置 → MCP 服务器里添加")],
    },
    "doubao": {
        "desc": "豆包 — 唯一实测过的路径，用 scripts/install.ps1 装",
        "scope": "manual",
        "root": "",
        "files": [],
        "manual": [
            ("doubao/README.md",
             "PowerShell 里跑 .\\scripts\\install.ps1（这是实测路径，不用 install.py）"),
        ],
    },
}

# 只有豆包这条是真跑过的：装、doctor、search、fetch/scan、MCP、smoke 全过。
# 其余宿主是按各家官方文档写的适配件，本机没有对应客户端，所以没实测——
# 这个区分必须出现在 --list 里，不能让「装上了」听起来像「验过了」。
VERIFIED = {"doubao"}

MARKERS = {
    "toml": "[mcp_servers.github_safe_fetch]",
    "yaml": "github-safe-fetch",
}


def ctx_for():
    python = Path(sys.executable).as_posix()
    return {
        "{{PYTHON}}": python,
        "{{MCP}}": (SKILL / "scripts" / "mcp_server.py").as_posix(),
        "{{TOOLKIT}}": SKILL.as_posix(),
        "{{HOOK}}": "",  # 写每个文件前按目标位置补
    }


def render(text, ctx):
    out = text
    for key, value in ctx.items():
        if value:
            out = out.replace(key, value)
    return out


def expand(path_tpl, project):
    return Path(
        path_tpl.format(
            project=Path(project).as_posix(),
            home=HOME.as_posix(),
            root="__ROOT__",
            claude_desktop=CLAUDE_DESKTOP.as_posix(),
        )
    )


def validate(path):
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        elif suffix == ".toml":
            try:
                import tomllib  # py3.11+
            except ImportError:
                return "skip (python<3.11 无 tomllib)"
            tomllib.loads(path.read_text(encoding="utf-8"))
        elif suffix in (".yaml", ".yml"):
            return "skip (无 yaml 依赖)"
    except Exception as exc:  # noqa: BLE001
        return "FAIL %s" % exc
    return "ok"


def leftover_placeholders(text):
    return [k for k in ("{{PYTHON}}", "{{MCP}}", "{{TOOLKIT}}", "{{HOOK}}") if k in text]


def merge_json(dest, text, force):
    """已有 JSON 时只并 mcpServers，不覆盖别的键。"""
    if not dest.exists():
        dest.write_text(text, encoding="utf-8")
        return "created"
    try:
        old = json.loads(dest.read_text(encoding="utf-8"))
    except Exception:
        return "SKIP 已有文件不是合法 JSON，没敢动"
    try:
        new = json.loads(text)
    except Exception:
        return "SKIP 模板不合法"
    if not isinstance(old, dict):
        return "SKIP 已有文件不是对象"
    servers = old.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    if "github-safe-fetch" in servers and not force:
        return "SKIP 已有同名服务器（--force 覆盖）"
    servers.update(new.get("mcpServers", {}))
    old["mcpServers"] = servers
    dest.write_text(json.dumps(old, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return "merged"


def append_section(dest, text, force, kind):
    """给 config.toml / config.yaml 追加一节，不碰其余内容。"""
    marker = MARKERS[kind]
    if not dest.exists():
        dest.write_text(text, encoding="utf-8")
        return "created"
    body = dest.read_text(encoding="utf-8")
    if marker in body:
        # 重复追加同一张表会让 TOML/YAML 整份失效，force 也不行
        return "SKIP 已有 %s（重复追加会破坏语法，请手动改）" % marker
    if kind == "yaml" and "mcpServers:" in body:
        return "SKIP 已有 mcpServers 段，请手动合并（YAML 重复键会整份失效）"
    start = text.find(marker)
    if start < 0:
        return "SKIP 模板里找不到锚点"
    section = text[start:]
    with dest.open("a", encoding="utf-8") as handle:
        handle.write("\n" if not body.endswith("\n") else "")
        handle.write("# --- github-safe-fetch (install.py 追加) ---\n")
        handle.write(section.rstrip() + "\n")
    return "appended"


def install(target_name, spec, project, force, dry_run):
    root = ""
    if spec["root"]:
        root = spec["root"].format(
            project=Path(project).as_posix(),
            home=HOME.as_posix(),
            claude_desktop=CLAUDE_DESKTOP.as_posix(),
        )

    plan = []
    hook_dest = None
    for src_rel, dest_tpl, mode in spec["files"]:
        dest_str = dest_tpl.format(
            project=Path(project).as_posix(),
            home=HOME.as_posix(),
            root=root,
            claude_desktop=CLAUDE_DESKTOP.as_posix(),
        )
        dest = Path(dest_str)
        if src_rel.endswith("guard_sandbox.py"):
            hook_dest = dest
        plan.append((HERE / src_rel, dest, mode))

    ctx = ctx_for()
    if hook_dest:
        ctx["{{HOOK}}"] = hook_dest.as_posix()

    print("== %s -> %s" % (target_name, root or "(无文件)"))
    if target_name not in VERIFIED:
        print("   注意：这个宿主只有文档依据，没有在本机实测过。装完请自己跑一次再信。")
    for src, dest, mode in plan:
        if not src.exists():
            print("  [MISS] 模板缺失: %s" % src)
            return 1
        text = render(src.read_text(encoding="utf-8"), ctx)
        left = leftover_placeholders(text)
        if left:
            print("  [WARN] %s 里还有未替换的 %s" % (src.name, left))
        if dry_run:
            print("  [DRY]  %-8s %s" % (mode, dest))
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if mode == "copy":
            if dest.exists() and not force:
                print("  [SKIP] 已存在: %s" % dest)
            else:
                dest.write_text(text, encoding="utf-8")
                print("  [ok]   %s  %s" % (validate(dest), dest))
        elif mode == "merge-json":
            result = merge_json(dest, text, force)
            print("  [%s] %s" % (result.split()[0].lower(), dest) if result in ("created", "merged")
                  else "  [%s] %s" % (result, dest))
            if result in ("created", "merged"):
                print("         语法: %s" % validate(dest))
        elif mode == "append-toml":
            result = append_section(dest, text, force, "toml")
            print("  [%s] %s" % (result, dest))
            if result in ("created", "appended"):
                print("         语法: %s" % validate(dest))
        elif mode == "append-yaml":
            result = append_section(dest, text, force, "yaml")
            print("  [%s] %s" % (result, dest))
        else:
            print("  [??] 未知模式 %s" % mode)

    if spec.get("scripts") and not dry_run:
        dst = Path(root) / "scripts"
        dst.mkdir(parents=True, exist_ok=True)
        copied = 0
        for py in sorted((SKILL / "scripts").glob("*.py")):
            shutil.copyfile(py, dst / py.name)
            copied += 1
        print("  [ok]   scripts/ %d 个文件（升级技能后要重跑本命令）" % copied)

    for src_rel, note in spec.get("manual", []):
        print("  [手动] %s" % note.format(project=Path(project).as_posix()))
    return 0


def main():
    parser = argparse.ArgumentParser(description="把 github-safe-fetch 装进各个 AI 宿主")
    parser.add_argument("--target", help="目标宿主，见 --list")
    parser.add_argument("--project", default=os.getcwd(), help="项目根目录，默认当前目录")
    parser.add_argument("--force", action="store_true", help="覆盖已存在的文件")
    parser.add_argument("--dry-run", action="store_true", help="只打印要写什么")
    parser.add_argument("--list", action="store_true", help="列出所有目标")
    args = parser.parse_args()

    if args.list or not args.target:
        print("skill 目录: %s" % SKILL.as_posix())
        print("python:    %s\n" % Path(sys.executable).as_posix())
        print("  %-16s %-10s %-10s %s" % ("target", "scope", "status", "desc"))
        for name, spec in TARGETS.items():
            status = "verified" if name in VERIFIED else "docs-only"
            print("  %-16s %-10s %-10s %s" % (name, spec["scope"], status, spec["desc"]))
        print("\nverified = 本机实测跑过；docs-only = 按官方文档写、未实测，用前请自行核对版本。")
        if not args.target:
            print("用 --target <名字> 装某一个；豆包走 scripts/install.ps1。")
        return 0

    if args.target not in TARGETS:
        print("没有这个目标: %s（用 --list 看全部）" % args.target)
        return 2
    return install(args.target, TARGETS[args.target], args.project, args.force, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
