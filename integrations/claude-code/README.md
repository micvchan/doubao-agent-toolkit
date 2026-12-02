# Claude Code

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Claude Code 值得单独写代码的地方只有一个：**PreToolUse 钩子**。规则文件它也会读，但规则是建议，钩子是执行——这是十家里唯一能在模型"想通了要绕一下"的时候把它按回去的机制。

## 装

```bash
python integrations/install.py --target claude-code                  # 装到当前项目
python integrations/install.py --target claude-code --scope user     # 装到 ~/.claude（对所有项目生效）
```

会写三个文件：

| 文件 | 作用 |
| --- | --- |
| `.mcp.json` | 注册 MCP 服务器，14 个工具 |
| `.claude/hooks/guard_sandbox.py` | 真正的拦截器 |
| `.claude/commands/gh-audit.md` | `/gh-audit owner/repo` 一条命令走完审计流程 |

`settings.fragment.json` **不会**自动写入——它得并进你已经有的 `.claude/settings.json`，否则会覆盖你的其他配置。合并方法：

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "python \"C:/你的路径/guard_sandbox.py\"" }] }
    ]
  }
}
```

把这段并进 `hooks.PreToolUse` 数组即可（同 matcher 可以有多条 hook）。

## 钩子拦什么

只在命令**碰到隔离区路径**时才介入，平时完全不干扰你干活：

- 直接跑隔离区里的东西：`./setup.exe`、`python item/x.py`、`powershell -File .../build.ps1`
- `chmod +x` / `icacls /grant` 给隔离区文件加执行权限
- 从隔离区装依赖：`pip install <隔离区路径>`、`npm i`
- 在隔离区落点写注册表、建计划任务、装服务

另外与隔离区无关也一律拦：`Add-MpPreference -ExclusionPath`、`Set-MpPreference -DisableRealtimeMonitoring`、`sc stop windefend`、`net stop avp`。给自己杀软开口子这条路上没有"合理场景"。

放行时输出 `{}`，拒绝时输出 `permissionDecision: "deny"` 并附中文理由。**没有环境变量开关**——有开关就等于没有这一层。

## 验

```bash
python .claude/hooks/guard_sandbox.py --selftest
# guard selftest ok (11 cases)
```

11 条样例覆盖了"该拦的"和"不该拦的"（`ls` 隔离区、看 README、正常调 gh_safe 都要放行）。改了钩子就跑一遍。

## 关于 bypassPermissions

文档写明了 hook 返回的 deny 在该模式下依然生效，所以这一层不依赖你用什么权限档位。但你如果为了省事长期开 bypass，`permissions.deny` 之类的东西就全废了，只剩这个钩子还在——所以别删它。
