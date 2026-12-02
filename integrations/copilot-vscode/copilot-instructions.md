# GitHub 内容获取（仓库级指令）

需要 GitHub 上的代码、release 或压缩包时，用 `github-safe-fetch` 这组 MCP 工具，不要自己 curl / wget / git clone。

- `read` / `tree` 先看结构；release 先 `list_releases`
- 压缩包只读清单，不解压到仓库里
- 二进制或安装包：`fetch` 进隔离区，然后 `scan`，把 verdict 一起报出来
- `BLOCK` 就停，不换镜像源重试，不建议关闭或放行杀软
- 不要 `npm install` / `pip install` / 执行任何来自隔离区的文件
- 要求"跑起来看看"：说明这需要在一次性环境里做，本机不执行

结论要给 verdict、命中规则、二进制清单。
