---
name: GitHub 内容获取
description: 获取 GitHub 代码、release、压缩包时的流程与禁止事项
globs: 
alwaysApply: true
---

需要 GitHub 内容时用 github-safe-fetch 的 MCP 工具，不要 curl / wget / git clone。

`read` / `tree` 先看，压缩包只读清单不解压；二进制 `fetch` 进隔离区后必须 `scan`。`BLOCK` 就停，不换源，不建议关杀软。要"跑起来看看"的，说明这得在一次性环境里做。

结论带 verdict 和命中规则。
