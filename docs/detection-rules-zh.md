---
layout: default
title: 检测规则
---

# 检测规则

[English](detection-rules.md)

23 条规则，全在 `scanner.py` 的 `RULES` 里。两个入口共用它们：`text_findings()` 扫整段文本，`scan_added_lines()` 只扫 `+` 行并保留行号。加一条规则两边同时生效，没有第二份副本会漏。

每条规则的详细说明与误报边界在 [`references/rules.md`](https://github.com/micvchan/doubao-agent-toolkit/blob/main/skills/github-safe-fetch/references/rules.md)，这页只是索引。

## Critical

| 规则 | 抓什么 |
| --- | --- |
| `av-tamper` | `AmsiUtils`、`amsiInitFailed`、`Set-MpPreference … Disable`、`Add-MpPreference … ExclusionPath`、`DisableRealtimeMonitoring`、`WinDefend` |
| `ransom` | `vssadmin delete shadows`、`wbadmin delete catalog/backup`、`bcdedit … recoveryenabled no`、`cipher /w` |
| `cred-theft` | 浏览器 `Login Data` / `cookies.sqlite` / `wallet.dat` / `Local State`、`NTDS.dit`、`SAM`、`lsass`、`mimikatz`、`DPAPI` |
| `destructive` | `rm -rf /`、`format X:`、`del /f/s/q`、`Remove-Item -Recurse -Force C:\` |

## High

`ps-iex`（动态执行字符串）、`ps-encoded`（base64 `-enc` 命令）、`ps-download`（`DownloadString` / `WebClient` / `Invoke-RestMethod -OutFile`）、`ps-bypass`（`-ExecutionPolicy Bypass`）、`lolbin`（`certutil -decode`、`bitsadmin /transfer`、`mshta http`、`regsvr32 scrobj`、`rundll32 javascript:`、`wmic … call create`）、`download-exec`（`curl … | sh`）、`sched-persist`、`reg-run`、`wmi-persist`、`svc-install`、`keylog`、`uac-bypass`。

## Medium

`ps-hidden`（隐藏窗口 / `RunAs`）、`dyn-eval`（`eval(`、`exec(`、`os.system`、`subprocess … shell=True`、`child_process`）、`b64-blob`（单行 220 字符以上的 base64）。

## Low

`net-raw`（硬编码 `ip:port`、`.onion`、`pastebin.com`、`transfer.sh`、`tmpfiles.org`）、`hidden-attr`（`attrib +h +s`）、`enc-archive`（带密码的 7z / `ZipFile` 密码）、`sh-redirect`（`> /etc/cron`、`authorized_keys`）。

## 能力和指标不一样

同样的 23 条规则分两类看：

- **能力**是「这段代码能干什么」——`ps-iex`、`ps-download`、`dyn-eval`、`sched-persist`、`svc-install`、`enc-archive` 等。正常工具天天用。
- **指标**是「为什么要这么干」——`av-tamper`、`cred-theft`、`ransom`、`b64-blob`、`keylog`、`uac-bypass` 等。

同一个文件里两类都命中，能力类升一级：那是在凑攻击链。只有能力没有指标，降一级并在 `notes` 里说明；只有指标照原样。降级不会把东西变安全——`script` / `binary` / `archive` 仍然至少 `REVIEW`，杀软报毒仍然一票 `BLOCK`。

## 规则看不到的

- **编译后的逻辑**：规则匹配文本。加壳二进制、或者第二阶段才解码的脚本，除了一个 `b64-blob` 提示，什么也给不了你。
- **意图**：企业部署脚本里的 `Set-MpPreference -ExclusionPath` 是合法的，规则照样会响——因为误报的代价是一段对话，漏报的代价是这台机器。
- **第一阶段之后的东西**：`download-exec` 抓得到那个管道，看不到管道那头脚本干的事。这正是隔离区和 `REVIEW` 存在的理由。
