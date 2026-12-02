# Changelog

倒序记录。格式参考 Keep a Changelog，版本号遵循 SemVer。

## [0.2.0] - 2026-12-02

这一版解决的是可移植性：`0.1.0` 把 `gh` 当成唯一入口，等于没装 `gh` 的机器上一行也读不了。

### 移除

- **`gh` 不再是硬依赖。** 传输层换成标准库 REST 优先，`gh api` 只在网络层失败时兜底。原因不只是「少一个依赖」：实测有机器上 `gh api` 会卡在 TLS 握手，而标准库直连 0.5 秒就通。
- 旧输出里的 `gh_authenticated` / `gh_error` 两个键移除，由新的 `api` 对象取代（`mode` / `backend` / `token_source` / `authenticated` / `limit` / `remaining` / `error`）。

### 新增

- `scripts/ghapi.py` —— 传输层。令牌按 `GH_TOKEN` → `GITHUB_TOKEN` → `gh auth token` → 匿名 逐级取；匿名 60 次/小时，有令牌 5000 次/小时，被限流时错误信息里直接给出重置时间。
- `scripts/mcp_server.py` —— stdio MCP 服务器，13 个工具，纯标准库，不需要 `pip install mcp`。**不含任何独立安全逻辑**，全部转发给 `gh_safe.py` 子进程，所以换入口绕不过域名白名单与隔离区。
- `references/mcp.md` —— MCP 工具表与客户端配置。
- `tests/smoke.py` —— 不变量（源码里不存在执行通道）+ CLI 端到端 + 真起 MCP 进程跑 `initialize` / `tools/list` / `tools/call`。
- 每个子命令都接受 `--api auto|rest|gh`，也可用 `GF_API` 环境变量。
- `AGENT_GITHUB_SANDBOX` 作为隔离区变量的中性名，`DOUBAO_GITHUB_SANDBOX` 保持兼容。

### 修复

- `install.ps1 -Force` 在目标已存在时会嵌套复制成 `github-safe-fetch\github-safe-fetch`（0.1.0 的 bug，等于重装从没真正升级过）。改为逐文件覆盖，写完逐个核对哈希，写不进去就报错退出，不再打印「已安装」骗人。
- 安装时如果发现 0.1.0 留下的嵌套副本会给出提示——那棵树拦截删除，只能手动清。

### 安全

- API 只接受以 `/` 开头的路径，传完整 URL 一律拒绝，防远端内容诱导工具去请求别的地址。
- 下载、落点校验、解包放行、导出规则一行未改，安全边界仍只有 `gh_safe.py` 一份实现。

### 兼容性

命令行接口向后兼容：`--no-defender` 仍是 `--no-av` 的别名，旧的隔离区路径与旧环境变量继续可用。

## [0.1.0] - 2026-12-02

首个版本。

- `gh_safe.py`：搜索、仓库概览、目录树、远程读文件、release 列表、下载到隔离区、压缩包清单体检、只解惰性文件、导出、重扫、清理。
- `scanner.py`：23 条静态规则 + 卡巴斯基 `avp.com` 集成（Defender 兜底），解析逐条命中而不是那个恒为 0 的计数器。
- 判定三档 `PASS` / `REVIEW` / `BLOCK`；下载打 Mark-of-the-Web；压缩包不解包；没有任何执行下载内容的代码路径。
