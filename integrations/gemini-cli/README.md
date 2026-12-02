# Gemini CLI

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Gemini CLI 的独有形态是**扩展包**：一个目录 + 一份清单，就把 MCP 服务器、上下文文件和斜杠命令一起装走。所以这里不用"贴配置"，而是做成一个能拎走的扩展。

## 装

```bash
python integrations/install.py --target gemini-cli
# 装到 ~/.gemini/extensions/github-safe-fetch/，并把 scripts/ 一起拷进去
```

装完：

```bash
gemini extensions list          # 能看到 github-safe-fetch
```

## 目录长这样

```
~/.gemini/extensions/github-safe-fetch/
├── gemini-extension.json     # 清单：MCP 服务器 + 两个可选设置
├── GEMINI.md                 # 上下文文件，contentFileName 指它
├── commands/gh-audit.toml    # /gh-audit 斜杠命令
└── scripts/                  # 从 skills/github-safe-fetch/scripts/ 拷来
    ├── mcp_server.py  gh_safe.py  ghapi.py  scanner.py
```

`args` 里写的是 `${extensionPath}/scripts/mcp_server.py`——这是 Gemini 的变量替换，所以整个目录**搬到哪台机器都能跑**，不写死绝对路径。代价是 `scripts/` 是一份拷贝，升级技能后要重跑一次 `install.py`（它会覆盖 `scripts/`，不动你改过的 GEMINI.md）。

## 两个设置项，别忽略

清单里的 `settings` 数组做了两件别家做不了的事：

| 项 | 意义 |
| --- | --- |
| `GH_TOKEN`（`sensitive: true`） | 装的时候问你一次，值进系统 keychain，不落明文配置文件 |
| `AGENT_GITHUB_SANDBOX` | 想把隔离区挪到别处时改这个，不用改代码 |

关键点：**Gemini CLI 默认不把宿主环境变量透给 MCP 子进程**，只有在这里声明过的才会传。所以不写 `GH_TOKEN` 这一条，工具就一路匿名 60 次/小时，查两个仓库就见底——这不是工具的问题，是没声明。

如果你的 Gemini CLI 版本还不认 `settings` 字段（清单报校验错），把整段 `settings` 删掉即可，其余照常工作，只是 token 得靠匿名额度。

## 斜杠命令

`/gh-audit owner/repo` 走完整流程（看 → 读清单 → 体检 → 报 verdict）。TOML 里 `prompt` 用 `{{args}}` 接参数，改文案直接改这个文件。
