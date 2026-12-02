# 豆包（Doubao）

> 状态：**verified** — 本机实测通过：安装、`doctor`、`search`、`fetch` + 卡巴斯基体检、MCP 14 工具、冒烟测试。

豆包不需要适配文件——`skills/github-safe-fetch/` 本身就是它的原生技能形态（`SKILL.md` + `agents/*.yaml`）。

```powershell
.\scripts\install.ps1          # 装到 .user_skills\github-safe-fetch\
python tests\smoke.py          # 验一遍
```

## 这条路径实测过什么

不是"按理说应该能跑"，是逐项跑过的：

| 项 | 结果 |
| --- | --- |
| `install.ps1` 覆盖升级 | 9 个文件逐个哈希核对通过，不再嵌套（0.1.0 的 bug 已修） |
| `gh_safe.py doctor` | `backend=rest`、`token_source=gh auth token`、剩余配额 4993、`av=kaspersky` |
| `gh_safe.py search` | 正常返回，走标准库 REST（这台机器 `gh api` 会 TLS 握手超时） |
| `fetch` + `scan` | 下载进隔离区，卡巴斯基逐行命中解析，三档 verdict 正确 |
| MCP 服务器 | 真起 stdio 子进程，`initialize` / `tools/list`（14 个）/ `tools/call` 全通；缺参数正确返回 `isError` |
| 冒烟测试 | `smoke.py` 五项全过，含"源码里不存在执行通道"的静态断言 |

其余十家的适配件同结构，但没有客户端可跑，所以标 `docs-only`。

## 豆包独有的那项能力：换执行环境

别的宿主最多能在同一台机器上"不执行"，豆包可以直接**换一台一次性机器**执行：

| 诉求 | 做法 |
| --- | --- |
| 只是想看代码 | 本机 `read` / `tree`，不落盘 |
| 要下载、看内容 | 本机隔离区 + 体检，`PASS` 才导出 |
| 要编译、装依赖、跑测试、真的运行 | `manage_environment` 切到云主机，跑完丢弃 |

这是唯一能安全回答"这玩意儿跑起来是什么样"的路径——因为那台机器本来就没有价值可损失。

隔离区和卡巴斯基都不跨环境：云主机上没有 `avp.com`，只有静态体检，`doctor` 会如实报 `av.engine = none`。所以别把"云主机上能跑"当成"本机就安全"。

## 面板元数据

`agents/doubao.yaml` 和 `agents/openai.yaml` 是两家技能面板的展示格式，内容一致。其他 Agent 用了也别删，不影响。
