---
layout: default
title: doubao-agent-toolkit 中文说明
---

[English](index.md) | **中文**

# doubao-agent-toolkit

让 AI Agent 能用 GitHub 上的开源东西，同时**不把本机交给「一行安装脚本」的作者**。

> 状态：豆包是唯一实测路径（安装、体检、MCP、冒烟全过）。其余十家的接入件按官方文档编写，**本机没有跑过**，所以全仓统一标 `docs-only`。

`github-safe-fetch` 让 Agent 能搜索、阅读、下载 GitHub 内容，全程走隔离区，带静态规则和真杀软扫描，而且**没有任何一条代码路径能运行下载来的东西**。

> 这个仓库是人和 AI 一起做的，不藏着：见 README 的 [谁写的](https://github.com/micvchan/doubao-agent-toolkit/blob/main/README.zh-CN.md#谁写的)。

## 从这几页看起

- [安装](install-zh.md) —— 三种装法，包含一段「让 AI 帮你装」的话。
- [安全模型](safety-model-zh.md) —— 边界到底划在哪，以及它不是什么。
- [判定口径](verdicts-zh.md) —— `PASS` / `REVIEW` / `BLOCK` 各代表什么，以及各自不承诺什么。
- [VirusTotal](virustotal-zh.md) —— 可选的哈希查询：默认关、key 自备、只发哈希、永不上传。
- [检测规则](detection-rules-zh.md) —— 23 条规则抓什么、在哪里会误报。
- [MCP 工具](mcp-tools-zh.md) —— 15 个工具，只读或只进隔离区，附客户端配置。
- [宿主接入](hosts-zh.md) —— 十一家，每家只用它自己的机制。
- [Issue 处理规范](issue-triage-zh.md) —— 每个 issue 必须以什么状态结束，回复里必须有什么。

## 一段话说清

你让 Agent「从 GitHub 装个东西」，它会很乐意下载一个没签名的 `.exe` 然后跑起来。常见的防线是 prompt 里写一句「小心一点」，那不是防线。这个仓库把决定权往下压了一层：能读任何东西，只能往一个隔离区目录写，交给你之前先体检，压缩包不就地解，而且根本没有「执行」这个动作。判定是对证据的陈述，不是对安全的承诺。

## 代码在哪

| 路径 | 是什么 |
| --- | --- |
| `skills/github-safe-fetch/scripts/gh_safe.py` | CLI；边界只在这里实现一次 |
| `skills/github-safe-fetch/scripts/ghapi.py` | 传输层：REST 优先，`gh` 兜底，令牌逐级取 |
| `skills/github-safe-fetch/scripts/mcp_server.py` | stdio MCP 服务器，全部转发给 CLI |
| `skills/github-safe-fetch/scripts/scanner.py` | 静态规则 + 卡巴斯基 / Defender 集成 |
| `skills/github-safe-fetch/scripts/deps.py` | 从 diff 里读依赖清单变动（新增、换包、放宽版本、非官方源） |
| `skills/github-safe-fetch/scripts/vt.py` | 可选的 VirusTotal 哈希查询；没有上传通道 |
| `skills/github-safe-fetch/scripts/motw.py` | 给 extract/export 的产出补 Mark-of-the-Web；不支持就如实说 |
| `integrations/` | 各家接入件与安装器 |
| `tests/offline.py` | 不联网的那一半冒烟；CI 跑的就是它 |

## 在这个仓库里干活

```powershell
python tests\offline.py          # 不联网
python tests\smoke.py            # 需要能访问 GitHub
.\sync-issues.ps1                # 拉 issue，追加到分诊台账
.\publish-wiki.ps1               # 把 docs/*.md 同步进 wiki
```

改 `docs/` 再发布到 wiki，不要直接改 wiki 页面——那是生成物。


