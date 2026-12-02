# doubao-agent-toolkit

让 AI Agent 能用 GitHub 上的开源东西，同时**不把本机交给「一行安装脚本」的作者**。

目前包含一个技能：[`github-safe-fetch`](skills/github-safe-fetch) —— 搜索、阅读、下载 GitHub 内容，全程走隔离区，带静态恶意代码体检和真实杀毒引擎扫描，并且**绝不执行下载来的东西**。

## 解决什么问题

Agent 很擅长「把这个 release 下下来跑一下」。而这台机器被拿下的方式通常也一模一样：一个没有签名的 `.exe` 附件、一个会顺手关掉 Defender 的 `install.ps1`、一个带着 `..\..\Windows\evil.exe` 的压缩包。用户要的是工具，不是妥协。

这个仓库的立场是：只要把「能读什么」和「能跑什么」分开，便捷和安全不是二选一。

## `github-safe-fetch` 能干什么

| 能力 | 做法 |
| --- | --- |
| 浏览仓库 | `search` / `repo` / `tree` / `read` / `releases`，只走 API，不落盘 |
| 下载任何东西 | `fetch` → 统一进隔离区，限大小、记 sha256 |
| 体检 | 23 条静态规则 + 压缩包清单检查（不解压） |
| 杀毒 | 优先卡巴斯基 `avp.com`，Defender 兜底 |
| 隔离 | 打 Mark-of-the-Web、域名白名单、代码里没有任何执行路径 |
| 结论 | `PASS` / `REVIEW` / `BLOCK`，并给出人话理由 |

脚本里**没有任何「运行下载内容」的代码路径**。确实需要跑，SKILL.md 要求 Agent 切到一次性的 Linux 云主机，而不是本机。

## 依赖

- Python 3.10+
- 已登录的 [`gh`](https://cli.github.com/)（`gh auth login`）；脚本调 `gh api`，自己不存令牌
- Windows：卡巴斯基（在 21.26 上验证过）和/或 Windows Defender，可选但强烈建议
- Linux / macOS：只有静态体检——反正那边的隔离区本来就是一次性的

## 安装

豆包（Windows）：

```powershell
.\scripts\install.ps1
# 自定义目录：.\scripts\install.ps1 -Dest "D:\my-skills"
```

豆包（Linux / macOS）：

```bash
./scripts/install.sh
# 自定义目录：./scripts/install.sh ~/.doubao/agent_mode/workspace/.user_skills
```

其他 Agent：把 `skills/github-safe-fetch/` 整个目录放进它的技能目录即可。脚本是普通 CLI，不绑定任何框架。

## 快速上手

```bash
S=skills/github-safe-fetch/scripts/gh_safe.py

python "$S" doctor                       # 本机到底哪个杀毒引擎能用
python "$S" search "json formatter" --limit 5
python "$S" repo cli/cli --readme
python "$S" fetch jqlang/jq --asset jq-windows-amd64.exe
python "$S" inspect <条目>                # 只看压缩包清单，仍然不解压
python "$S" list                         # 隔离区里有什么、占多少空间
python "$S" purge --all                  # 清理（会回读验证）
```

所有命令输出 JSON，Agent 可以直接串起来，不用去猜散文。

## 判定怎么读

| 判定 | 含义 | 该怎么办 |
| --- | --- | --- |
| `PASS` | 惰性数据（文本/图片/音视频/文档），无异常 | 直接读，可以 `export` |
| `REVIEW` | 可执行/脚本/压缩包/未知二进制，或中危特征 | 讲清风险让用户决定，要跑只能去一次性 VM |
| `BLOCK` | 下载即执行、关杀软、持久化、窃凭据、勒索特征、路径穿越，或杀毒报毒 | 停手，说明原因 |

## 安全模型

1. **域名白名单** —— `github.com`、`*.githubusercontent.com`、`codeload`，重定向也重新校验。
2. **只有一个落点** —— 所有内容只能进 `%LOCALAPPDATA%\doubao-github-sandbox`（可用 `DOUBAO_GITHUB_SANDBOX` 改），越界直接拒绝。
3. **用之前先体检** —— 关键字规则、压缩包清单、压缩炸弹比例、双扩展名。
4. **引擎交叉验证** —— 解析卡巴斯基报告里的逐条命中（不是那个不可靠的计数器）；Defender 兜底；扫描期间文件消失 = 实时防护已经处置，直接 `BLOCK`。
5. **不执行、不安装、不自动解压** —— 解包只产出惰性文件。

## 已知限制

- 家庭版卡巴斯基 `avp.com` 不接受 `/A:` 参数，扫描走「Ask after scan」，所以报告里的 `Total detected` 恒为 0，判定按逐行命中解析。
- 卡巴斯基的自保护或密码保护会让 `avp.com` 拒绝执行，此时 `av.status = unavailable`，工具会如实说「只做了静态体检」，不会假装干净。
- 豆包自己的 AppData 目录拒绝删除文件，所以隔离区放在外面，`purge` 每次都会回读验证，删不掉就报 `failed`。
- GitHub 未登录 API 有速率限制，脚本依赖 `gh` 已登录。

## 目录结构

```
skills/github-safe-fetch/
├── SKILL.md              # 触发描述 + Agent 工作流
├── agents/               # 豆包 / OpenAI 风格技能面板的元数据
├── references/rules.md   # 每条检测规则的含义，以及已知误报
└── scripts/
    ├── gh_safe.py        # CLI：浏览、下载、隔离、导出、清理
    └── scanner.py        # 静态引擎 + 卡巴斯基/Defender 集成
scripts/                  # 往豆包技能目录安装的脚本
```

## 移植到其他 Agent

`SKILL.md` 的 frontmatter 就是触发契约，`agents/*.yaml` 是面板元数据。对于没有技能体系的 Agent，把工具描述指向 `SKILL.md`、直接让模型调 `gh_safe.py` 即可——它就是个输出 JSON 的普通 CLI。

## 许可

MIT
