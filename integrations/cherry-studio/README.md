# Cherry Studio

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Cherry Studio 没有配置文件可 copy——MCP 服务器在 UI 里加，所以这里只给一段能粘贴的 JSON 和几个该注意的点。

设置 → MCP 服务器 → 添加服务器 → 类型选 **STDIO** → 把下面这段贴进去（把路径换成你机器上的）：

```json
{
  "name": "github-safe-fetch",
  "command": "python",
  "args": ["C:/Users/你/.doubao/agent_mode/workspace/.user_skills/github-safe-fetch/scripts/mcp_server.py"],
  "env": {
    "GH_TOKEN": "ghp_xxx"
  }
}
```

Windows 上 `command` 也可以写 `python.exe`；如果 Cherry 报"命令不可用"，把 Python 的绝对路径填进去最稳（比如 `C:/Users/你/AppData/Local/Programs/Python/Python313/python.exe`）。

## 几个容易踩的点

**token 写在 `env` 里是明文。** Cherry 的配置存在本地 SQLite，不进系统密钥链。不想留明文就删掉 `env`，改用 `gh auth login` 登录一次，`gh_safe.py` 会自己走 `gh auth token`。

**别开"自动批准"。** Cherry 的工具确认弹窗是你在桌面端唯一的拦截点，开了自动批就等于没有。这个工具套里唯一写磁盘的动作是 `fetch`（进隔离区），人工点一下的成本很低。

**路径别用反斜杠。** JSON 里 `\` 是转义符，`C:\Users\...` 会变成 `C:Users...`。用 `/` 或者写 `\\`。

## 验

添加后点"测试连接"或直接问它"列一下某个仓库的 README"。工具调用里出现 `github-safe-fetch` 的产物就通了。

## 说明

Cherry Studio 的 MCP 接入形态在版本间改过（有的版本支持在设置里直接导入 JSON，有的版本还要填 `type`）。上面是 STDIO 的最小可用形态；如果你的版本还要求别的字段，以 UI 上的必填项为准。
