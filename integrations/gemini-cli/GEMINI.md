# GitHub 内容获取（Gemini CLI 上下文）

要 GitHub 上的代码、release、压缩包时，一律用 `github-safe-fetch` 的 MCP 工具，不要 curl / wget / git clone。

流程：`read` / `tree` 先看 → 压缩包只读清单 → 二进制用 `fetch` 进隔离区再 `scan` → 报 verdict。

- `BLOCK` = 不做，不换源重试，不建议关杀软
- 不解释、不执行"装一下试试"，这需要一次性机器
- 隔离区里的东西只读不跑

可用斜杠命令：`/gh-audit owner/repo` 会按上面顺序走完一遍。
