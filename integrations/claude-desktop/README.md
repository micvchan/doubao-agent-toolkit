# Claude Desktop

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

桌面版没有钩子、没有命令权限，能用的就是 MCP + **Projects 的常驻指令**。所以这里给你两份东西：一份配置，一份贴进项目说明的文本。

## 装

```bash
python integrations/install.py --target claude-desktop
```

写的是 `claude_desktop_config.json` 里的 `mcpServers`。Windows 在 `%APPDATA%\Claude\`，macOS 在 `~/Library/Application Support/Claude/`。写完必须**完全退出并重启** Claude Desktop（托盘里也要退），改文件热不生效。

已有 `mcpServers` 里别的服务器不用删，安装器是合并写而不是覆盖整个文件。

## 桌面版能做到什么、做不到什么

| 能力 | 桌面版 |
| --- | --- |
| 读仓库、看 release、读压缩包清单 | 有（走 MCP） |
| 下载到隔离区 + 卡巴斯基体检 | 有（在你自己机器上跑） |
| 拦住"模型想执行一下试试" | **没有**，桌面版不执行命令，这一点天然安全 |
| 装依赖、跑测试 | 没有，去终端或换机器 |

也就是说：桌面版是最省心的组合——它压根不会执行东西，风险只在"下载了什么"，而体检就是把这一环兜住的。

## Projects 指令

把 `project-instructions.md` 的内容贴进 Project 的 Custom Instructions（或全局 Profile）。没有这一步，模型也会用 MCP 工具，但会拿它当普通搜索用：一次性拉一堆文件、看到 `.exe` 还问你要不要跑。

## 验

在对话里让它"列出某个仓库的 release 文件清单"。正常应看到它调用 `tree` 而不是去网页抓；如果它坚持自己写 URL，是它没读到指令，不是 MCP 没连上——先在设置里确认服务器亮绿灯。
