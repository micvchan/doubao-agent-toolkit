# GitHub 内容获取（Cline 规则）

要 GitHub 上的代码、release、压缩包，用 github-safe-fetch 的 MCP 工具，不要 curl / wget / git clone。

- `read` / `tree` 先看；压缩包只读清单，不解压
- 二进制或安装包：`fetch` 进隔离区，然后 `scan`
- `BLOCK` 就停，不换源重试，不建议关杀软
- 要"跑起来看看"的，说明这需要在一次性环境里做
- 结论带 verdict 和命中规则

不要在终端里执行隔离区路径下的任何文件，也不要用 `pip install` / `npm i` 指向那些目录。
