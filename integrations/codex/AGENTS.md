# GitHub 内容获取

需要 GitHub 上的代码、release 或压缩包时，用 `github_safe_fetch` 这组 MCP 工具，不要自己 curl、wget、git clone。

- 看结构/文件：`read`、`tree`；release 资产先 `list_releases` 看名字和体积
- 压缩包：`tree` 读清单，不解压
- 二进制或安装包：`fetch` 进隔离区，然后必须 `scan`，把 verdict 一起报出来
- `BLOCK` 就是不做，不要换镜像源重试，不要建议关杀软
- 要求"跑起来看看"：说清楚这要在一次性机器上做，本机不执行

隔离区默认在 `%LOCALAPPDATA%\doubao-github-sandbox`，那里面的东西一律只读不执行。
