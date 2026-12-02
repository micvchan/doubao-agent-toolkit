---
title: 安装
layout: default
---

# 安装

三种入口，从最省事到最明白。不用先读源码也能装——但这个工具的意义就在于，你**可以**读。

## 最省事：让 AI 帮你装

把下面这段整段发给豆包（或任何能跑命令的 AI），照抄就能用。里面那句「其他脚本都不要执行」是故意的。

```text
请帮我安装 github-safe-fetch 这个技能：
仓库 https://github.com/micvchan/doubao-agent-toolkit

1. 先确认本机有 Python 3.10 以上（python --version）。
2. 把仓库克隆到一个你自己选的工作目录（不要放进系统目录）。
3. 在这个仓库根目录运行安装脚本：
   - Windows: .\scripts\install.ps1
   - macOS/Linux: ./scripts/install.sh
4. 运行自检并贴上完整输出：
   python skills/github-safe-fetch/scripts/gh_safe.py doctor
5. 如果报错，把报错原文贴给我，不要自己改代码绕过。

只运行上面列出的命令。仓库里其他脚本、示例、测试都不要执行。
安装完成后，把 skills/github-safe-fetch/MEMORY.md 里的中文那段写进我的记忆/自定义指令。
```

最后一句为什么重要：不写它，AI 会把工具装好、然后忘掉规矩——下次照样把 `.exe` 直接下到「下载」文件夹，工具就摆在旁边没用上。

## 手动三步

要求：Python 3.10 以上。别的都不用——不用 `pip install`，不起服务，不占端口。

```powershell
git clone https://github.com/micvchan/doubao-agent-toolkit
cd doubao-agent-toolkit
.\scripts\install.ps1                      # Windows
./scripts/install.sh                       # macOS / Linux
```

脚本会把技能复制到宿主的技能目录（豆包是 `.user_skills\github-safe-fetch`），逐文件覆盖，写完逐个核对哈希。再跑一次就是升级。

## 装完怎么确认

```powershell
python skills/github-safe-fetch/scripts/gh_safe.py doctor
```

看四个字段：

| 字段 | 正常是什么样 | 不对时是什么意思 |
| --- | --- | --- |
| `backend` | `rest`（不需要装 `gh`）或 `gh` | 两个都失败 = 到 GitHub 的网络不通 |
| `token_source` | `gh auth token`、`GH_TOKEN`、或 `anonymous` | `anonymous` 也能用，只是 60 次/小时 |
| `limit` | 有令牌是 `5000`，没有是 `60` | `0` = 这个小时的额度用完了 |
| `av` → `engine` | `kaspersky` 或 `defender` | `none` = 只有静态规则，别把它说成「扫过毒」 |

## 第一次用

说你要干什么，不用说命令：

- 「帮我看看 xxx 这个仓库最近一次提交改了什么」→ `diff`
- 「把这个 release 的安装包下下来，看看能不能用」→ `fetch` + `scan` + `report`
- 「这个项目怎么装」→ 先读 README，再告诉你需要什么；真要装，去一次性机器上装

`PASS` 是「可以读这个文件」，不是「可以运行这个文件」。要运行就明说，并且准备好被挪到一台用完即弃的机器上。

## 让它记住（记忆）

工具没法让模型记住任何事，那要靠记忆条目。把
[`MEMORY.md`](https://github.com/micvchan/doubao-agent-toolkit/blob/main/skills/github-safe-fetch/MEMORY.md)
里的中文那段整段复制到：

| 宿主 | 放哪 |
| --- | --- |
| 豆包 | 设置 → 记忆（或「我的偏好」），整段贴进去 |
| Claude | Settings → Profile → personal preferences |
| Cursor | Rules for AI（项目级或全局） |
| Codex / Gemini CLI | 仓库里的 `AGENTS.md` / `GEMINI.md` |
| 其他 | 那个 agent 每次会话开始会读的文件 |

控制在十行以内。塞满各种参数的记忆会被截断，而截掉的往往正是要紧的那几条。

## 常见问题

**`403` 或被限流。** 匿名额度 60 次/小时。装 `gh` CLI 并 `gh auth login`，或设 `GH_TOKEN`。不要在循环里重试。

**`av.engine = none`。** 没找到杀软可执行文件。静态规则照跑，但确实没有引擎扫过——要这么说，不能说「干净」。

**装完「成功」但文件没变。** 豆包的 AppData 目录会「删除成功」但其实文件还在。安装脚本已经是逐文件覆盖来绕开这点；自己写脚本的话别用「先删后拷」。

**wiki 和这页对不上。** `docs/` 是唯一源，wiki 是从它生成的。

## 卸载

删掉技能目录（`.user_skills\github-safe-fetch`）、删掉隔离区（`%LOCALAPPDATA%\doubao-github-sandbox`）、再把记忆那段去掉。没有装服务、没有注册表项、没有计划任务。
