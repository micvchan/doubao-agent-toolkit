# doubao-agent-toolkit 中文说明

[English](Home)

> 状态：豆包是唯一实测路径（安装、体检、MCP、冒烟全过）。其余十家的接入件按官方文档编写，**本机没有跑过**，所以全仓统一标 `docs-only`。

`github-safe-fetch` 让 Agent 能读 GitHub、能把 release 拉进隔离区、能用静态规则和真杀软体检，而且**没有任何一条代码路径能运行下载来的东西**。

## 从这几页看起

- [安全模型](Safety-model.zh-CN) —— 边界到底划在哪，以及它不是什么。
- [判定口径](Verdicts.zh-CN) —— `PASS` / `REVIEW` / `BLOCK` 各代表什么，以及各自不承诺什么。
- [检测规则](Detection-rules.zh-CN) —— 每条规则抓什么、在哪里会误报。
- [MCP 工具](MCP-tools.zh-CN) —— 14 个工具，只读或只进隔离区，附客户端配置。
- [宿主接入](Hosts.zh-CN) —— 十一家，每家只用它自己的机制。

## 一段话说清

你让 Agent「从 GitHub 装个东西」，它会很乐意下载一个没签名的 `.exe` 然后跑起来。常见的防线是 prompt 里写一句「小心一点」，那不是防线。这个仓库把决定权往下压了一层：能读任何东西，只能往一个隔离区目录写，交给你之前先体检，压缩包不就地解，而且根本没有「执行」这个动作。判定是对证据的陈述，不是对安全的承诺。

## 代码在哪

| 路径 | 是什么 |
| --- | --- |
| `skills/github-safe-fetch/scripts/gh_safe.py` | CLI；边界只在这里实现一次 |
| `skills/github-safe-fetch/scripts/ghapi.py` | 传输层：REST 优先，`gh` 兜底，令牌逐级取 |
| `skills/github-safe-fetch/scripts/mcp_server.py` | stdio MCP 服务器，全部转发给 CLI |
| `skills/github-safe-fetch/scripts/scanner.py` | 静态规则 + 卡巴斯基 / Defender 集成 |
| `integrations/` | 各家接入件与安装器 |

## 参与

见仓库里的 `CONTRIBUTING.md`。简版：安全边界只有一份实现、永远不加执行路径、文档双语、没实测就得说没实测。
