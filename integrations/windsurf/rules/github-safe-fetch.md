---
trigger: model_decision
description: 需要获取 GitHub 代码、release 或压缩包时
globs: 
---

需要 GitHub 内容时用 github-safe-fetch 的 MCP 工具，不要 curl / wget / git clone。

先 `read` 或 `tree`，压缩包只读清单不解压；二进制 `fetch` 进隔离区后必须 `scan`，报出 verdict。`BLOCK` 就停，不换源、不建议关杀软。要"跑起来看看"的，说明这得在一次性环境里做。

结论要带 verdict 和命中规则。
