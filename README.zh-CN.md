# doubao-agent-toolkit

[English](README.md) · **简体中文**

文档（已渲染）：**https://micvchan.github.io/doubao-agent-toolkit/** —— 源在 [`docs/`](docs/index-zh.md)，[wiki](https://github.com/micvchan/doubao-agent-toolkit/wiki) 由 `publish-wiki.ps1` 从它生成。

让 AI Agent 能用 GitHub 上的开源东西，同时**不把本机交给「一行安装脚本」的作者**。

> 状态：豆包是唯一实测路径（安装 / 体检 / MCP / 冒烟全过）。其余十家的接入件在 `integrations/`，按官方文档编写、**本机未实测**，用前请自行核对你装的版本。

目前包含一个技能：[`github-safe-fetch`](skills/github-safe-fetch) —— 搜索、阅读、下载 GitHub 内容，全程走隔离区，带静态恶意代码体检和真实杀毒引擎扫描，并且**绝不执行下载来的东西**。

它能在豆包里用，但没有任何一处绑死豆包：核心是一个输出 JSON 的普通 CLI，外加一个 MCP 服务器，任何会说 MCP 的 Agent 都能直接接。

## 谁写的

这个仓库是人和 AI 一起在对话里做出来的，不是一个人先写完、再让 AI 润色文字。

- 代码、文档、测试、CI 配置、release 说明，大部分是这个 AI Agent（豆包）在对话里写出来的。维护者定方向、看 diff、跑测试、拍板发版。
- 文档里每句「测过了」都对应一次真跑，没跑过的一律标 `docs-only`。AI 不许把「应该能行」写成「能行」。
- AI 不署名作者、不当维护者、不拍板发版，作者始终是人。提交信息里带 `Assisted-by: Doubao (AI agent)` 这个 trailer，来源写在记录上，不靠人猜。
- 责任在人。哪一行出了问题，维护者认这一行，不管是谁敲的。

## 解决什么问题

Agent 很擅长「把这个 release 下下来跑一下」。而这台机器被拿下的方式通常也一模一样：一个没有签名的 `.exe` 附件、一个会顺手关掉 Defender 的 `install.ps1`、一个带着 `..\..\Windows\evil.exe` 的压缩包。用户要的是工具，不是妥协。

这个仓库的立场是：只要把「能读什么」和「能跑什么」分开，便捷和安全不是二选一。

## 和同类工具是什么关系

这块不是空白。过去一年「装之前先看一眼」的工具冒出来不少，把它们放在一起看更诚实：

| 工具 | 它管的是什么 | 和我们的重叠 |
| --- | --- | --- |
| [Snyk `agent-scan`](https://github.com/snyk/agent-scan) | 扫 AI agent、MCP server、agent skill 的安全问题 | 检测面比我们宽，已经是成熟产品 |
| [腾讯 `AI-Infra-Guard`](https://github.com/Tencent/AI-Infra-Guard) | Agent / Skills / MCP 扫描与提示注入红队 | 覆盖 skills，含 MCP 与 prompt injection |
| [Cisco `mcp-scanner`](https://github.com/cisco-ai-defense/mcp-scanner) | 扫 MCP server 的威胁与风险 | 与我们的静态体检部分重合 |
| [DataDog `guarddog`](https://github.com/DataDog/guarddog) | YARA + Semgrep 扫 PyPI / npm / Go / Rust / GitHub Actions 的恶意包 | **规则深度远在我们之上**；我们的「能力 + 指标」关联就是从它学的 |
| [AgentRisk](https://github.com/Renga154/agentrisk) | 零执行预检，输入可以是 GitHub URL、npm 包、tarball | 定位几乎相同，但项目很新、很小 |
| [`sigil`](https://www.npmjs.com/package/@reece_nomark/sigil) | 隔离区优先，六阶段扫描，按分给结论 | 同样隔离区优先、同样分级结论 |
| [`agent-preflight`](https://www.npmjs.com/package/@sinouw/agent-preflight) | 装前检查 MCP / 插件 / skill / hook，锁定义防 rug-pull，可输出 SARIF | 它有的 rug-pull 检测我们还没有 |

它们大多做的是「安检仪」：判断这个东西能不能装，判完就结束。

我们多做两件事，也是这两件事让我们值得单独存在：

1. **寄存处。** 取回来的东西要一直待在隔离区：有 manifest、有 TTL、有总量上限和淘汰规则、有 sha256 钉死的摘要；只有 `PASS` 且没过期才允许 `export`，出库时补打 Mark-of-the-Web。AI 取东西不是一次性的动作，总得有人管它什么时候过期、占多少地方、谁还能动。
2. **可证明不执行。** `tests/smoke.py` 会扫自己所有源码，禁止出现 `eval(`、`exec(`、`os.system(` 这些串。别人通常在 README 里写一句「我们不会执行」，我们把这句话变成了会红的测试。

所以定位说清楚：**安检仪的深度我们不是最好的，我们做的是安检仪 + 寄存处 + 出库登记。**

## `github-safe-fetch` 能干什么

| 能力 | 做法 |
| --- | --- |
| 浏览仓库 | `search` / `repo` / `tree` / `read` / `releases`，只走 API，不落盘 |
| 下载任何东西 | `fetch` → 统一进隔离区，限大小、记 sha256 |
| 体检 | 23 条静态规则 + 压缩包清单检查（不解压）；再做一次「能力 / 指标」关联：两类命中同现才升级，只有能力就降一级 |
| 报告 | `scan --sarif out.sarif` 另存 SARIF 2.1.0，可直接上传到 GitHub code scanning |
| 杀毒 | 优先卡巴斯基 `avp.com`，Defender 兜底 |
| 隔离 | 打 Mark-of-the-Web、域名白名单、代码里没有任何执行路径 |
| 结论 | `PASS` / `REVIEW` / `BLOCK`，并给出人话理由 |

脚本里**没有任何「运行下载内容」的代码路径**。确实需要跑，SKILL.md 要求 Agent 切到一次性的 Linux 云主机，而不是本机。

## 依赖

- Python 3.10+ —— 唯一的硬性要求
- 访问 GitHub：普通 HTTPS REST，不需要装任何东西。令牌是可选的，只影响速率上限，按序取：
  - 环境变量 `GH_TOKEN` 或 `GITHUB_TOKEN`；否则
  - `gh auth token`（前提是本机恰好装了 `gh` 并已登录）；否则
  - 匿名（60 次/小时）
- Windows：卡巴斯基（在 21.26 上验证过）和/或 Windows Defender，可选但强烈建议
- Linux / macOS：只有静态体检——反正那边的隔离区本来就是一次性的

两条可互换的传输通道，自动选择：先走标准库 `urllib`，网络层出问题再退回 `gh api`。用 `--api rest` / `--api gh` 或环境变量 `GF_API` 可以强制指定。这条顺序是有来由的：有些机器上 `gh api` 会卡在 TLS 握手，而标准库直连半秒就通。

## 安装

**最省事：让 AI 帮你装。** 把下面这段整段发给豆包（或任何能跑命令的 agent）。带解释的完整版在 [docs/install-zh.md](docs/install-zh.md)。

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

最后一句最容易被跳过。模型不记得规矩，这工具等于没装——`MEMORY.md` 就是为这件事准备的十行。

手动，豆包（Windows）：

```powershell
.\scripts\install.ps1
# 自定义目录：.\scripts\install.ps1 -Dest "D:\my-skills"
```

豆包（Linux / macOS）：

```bash
./scripts/install.sh
# 自定义目录：./scripts/install.sh ~/.doubao/agent_mode/workspace/.user_skills
```

其他 Agent：把 `skills/github-safe-fetch/` 整个目录放进它的技能目录；或者干脆不打包，直接注册下面的 MCP 服务器。

PowerShell 安装脚本加 `-Force` 重装时会逐个文件覆盖，写完逐个核对哈希。它**从不删除**——豆包的 AppData 树对删除会返回成功但文件仍在，所以「先删后拷」的升级在这里等于什么都没做。

## 任何 MCP 客户端都能用

`skills/github-safe-fetch/scripts/mcp_server.py` 是一个 stdio MCP 服务器，纯标准库——不用 `pip install mcp`，不起服务，不开端口。暴露 15 个工具（搜索、仓库信息、目录树、读文件、**看改动**、release、下载、清单体检、只解惰性文件、导出、重扫、**结论报告**、列隔离区、清理、自检）。

Claude Desktop / Cursor / 任何用 `mcpServers` 配置的客户端：

```json
{
  "mcpServers": {
    "github-safe-fetch": {
      "command": "python",
      "args": ["C:/path/to/skills/github-safe-fetch/scripts/mcp_server.py"]
    }
  }
}
```

Windows 上 JSON 里的反斜杠要写成双份（`"C:\\path\\to\\mcp_server.py"`），macOS / Linux 用 `python3`。

Claude Code 也可以直接当技能用：把目录放到 `.claude/skills/github-safe-fetch/`，`SKILL.md` 的 frontmatter 已经带了 `name` 和 `description`，触发契约不用改。

MCP 这一层**刻意不写任何安全逻辑**：每次调用都以子进程方式转发给 `gh_safe.py`。域名白名单、落点边界、体检规则只有一份实现，换一个入口也绕不过去。

## 豆包是主路径，其他是适配件

**支持级别先讲明白：豆包是本机实测过的唯一路径**（安装、`doctor`、`search`、`fetch` + 卡巴斯基体检、MCP 15 工具、冒烟测试全过）。其余十家是按各家官方文档写的适配件，**本机没装那些客户端，没实测**——`python integrations/install.py --list` 的 status 列就是这个状态，一个 `verified`，其余 `docs-only`。

上面那段 `mcpServers` 能跑，但只解决了"连得上"。各家都有自己的扩展机制，用上才是真的装进去了——所以 `integrations/` 一个宿主一个目录：

```bash
python integrations/install.py --list                    # 十四个目标，带 status
python integrations/install.py --target claude-code      # 装到当前项目
python integrations/install.py --target codex --dry-run  # 先看会写什么
```

| 宿主 | 状态 | 用的是它独有的什么 |
| --- | --- | --- |
| 豆包 | **verified** | 原生技能；外加切一次性云主机真跑 |
| Claude Code | docs-only | `PreToolUse` 钩子——`bypassPermissions` 下照样拦 |
| Codex CLI | docs-only | `env_vars` 白名单 + `[profiles.gh-read] sandbox_mode = "read-only"` |
| Gemini CLI | docs-only | 扩展包，`${extensionPath}` 引脚本，`GH_TOKEN` 进 keychain |
| Cline | docs-only | `autoApprove` 只放行读工具 + `CLINE_COMMAND_PERMISSIONS` 命令策略 |
| Cursor | docs-only | `.mdc` 规则（纯 `.md` 会被忽略）+ `${env:GH_TOKEN}` |
| Windsurf | docs-only | `trigger: model_decision` 规则 + 字符数上限提醒 |
| Continue | docs-only | 列表式 `mcpServers`（写成字典过不了 schema） |
| VS Code / Copilot | docs-only | 便携 `mcpServers` 放仓库根 `.mcp.json` |
| Claude Desktop | docs-only | Projects 常驻指令 |
| Cherry Studio | docs-only | UI 粘贴 JSON，附三个坑 |

`docs-only` 不等于凑数：格式和字段都对着官方文档核过，只是没有客户端可以跑一遍。你要在哪个宿主上用，装完自己跑一次再信——安装器的语法校验只说明"JSON 没错"，不说明"它认"。

还有一句实话：规则文件（`AGENTS.md`、`GEMINI.md`、`.mdc`、`.clinerules`）都是**提示词**，模型想绕就能绕。唯一的硬拦截是 Claude Code 的钩子和 Cline 的命令策略；但真正兜底的还是在下面——隔离区里根本没有"运行"这个动作可调。

## 快速上手

```bash
S=skills/github-safe-fetch/scripts/gh_safe.py

python "$S" doctor                       # 本机到底哪个杀毒引擎能用
python "$S" search "json formatter" --limit 5
python "$S" repo cli/cli --readme
python "$S" diff cli/cli --pr 1           # 这个 PR 新增了哪些危险行
python "$S" diff cli/cli --compare v2.0.0...v2.1.0   # 这个版本升级改了什么
python "$S" fetch jqlang/jq --asset jq-windows-amd64.exe
python "$S" inspect <条目>                # 只看压缩包清单，仍然不解压
python "$S" list                         # 隔离区里有什么、占多少空间
python "$S" purge --all                  # 清理（会回读验证）
```

所有命令输出 JSON，Agent 可以直接串起来，不用去猜散文。`doctor` 会报当前通道、令牌来源和剩余配额，新机器一条命令就能诊断。

## 判定怎么读

| 判定 | 含义 | 该怎么办 |
| --- | --- | --- |
| `PASS` | 惰性数据（文本/图片/音视频/文档），无异常 | 直接读，可以 `export` |
| `REVIEW` | 可执行/脚本/压缩包/未知二进制，或中危特征 | 讲清风险让用户决定，要跑只能去一次性 VM |
| `BLOCK` | 下载即执行、关杀软、持久化、窃凭据、勒索特征、路径穿越，或杀毒报毒 | 停手，说明原因 |

## 安全模型

1. **域名白名单** —— `github.com`、`*.githubusercontent.com`、`codeload`，重定向也重新校验；API 只接受 `api.github.com` 下的路径，绝不接受远端内容给出的完整 URL。
2. **只有一个落点** —— 所有内容只能进 `%LOCALAPPDATA%\doubao-github-sandbox`（可用 `AGENT_GITHUB_SANDBOX`，旧名 `DOUBAO_GITHUB_SANDBOX` 仍兼容），越界直接拒绝。
3. **用之前先体检** —— 关键字规则、压缩包清单、压缩炸弹比例、双扩展名。
4. **引擎交叉验证** —— 解析卡巴斯基报告里的逐条命中（不是那个不可靠的计数器）；Defender 兜底；扫描期间文件消失 = 实时防护已经处置，直接 `BLOCK`。
5. **不执行、不安装、不自动解压** —— 解包只产出惰性文件。

## 测试

```bash
python tests/smoke.py
```

查四件事：源码里根本不存在执行通道（`shell=True`、`os.system`、`eval`、`startfile`）、CLI 端到端能跑、真起一个 MCP stdio 进程回答 `initialize` / `tools/list` / `tools/call`、`integrations/` 的模板齐全且钩子自测通过。会联网，需要能访问 GitHub。

`python tests/offline.py` 跑不联网的那一半——不变量、接入模板、钩子闸门、diff 行号对位——CI 每次推送跑的就是它。

## 参与

这是个双语仓库：每个面向使用者的文档都有中英两份，改一份就该同步另一份。开发循环、测试命令、发版规矩见 [CONTRIBUTING.md](CONTRIBUTING.md)。

- [SECURITY.md](SECURITY.md) —— 怎么私下报漏洞，以及这个项目把什么算在范围内。
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) —— 采用 Contributor Covenant 2.1。
- [Wiki](https://github.com/micvchan/doubao-agent-toolkit/wiki) —— 展开讲的部分：威胁模型、规则目录、MCP 工具说明、各家宿主配置。
- [CHANGELOG.zh-CN.md](CHANGELOG.zh-CN.md) —— 每个版本改了什么、为什么（[English](CHANGELOG.md)）。

## 已知限制

- 家庭版卡巴斯基 `avp.com` 不接受 `/A:` 参数，扫描走「Ask after scan」，所以报告里的 `Total detected` 恒为 0，判定按逐行命中解析。
- 卡巴斯基的自保护或密码保护会让 `avp.com` 拒绝执行，此时 `av.status = unavailable`，工具会如实说「只做了静态体检」，不会假装干净。
- 豆包自己的 AppData 目录拒绝删除文件，所以隔离区放在外面，`purge` 每次都会回读验证，删不掉就报 `failed`。
- 同一棵树导致安装只能覆盖不能删。如果你是从 0.1.0 升上来的，可能残留一个嵌套的 `github-safe-fetch\github-safe-fetch` 副本；它是惰性的，需要手动删。
- 匿名访问 GitHub 只有 60 次/小时，搜索多的场景建议设 `GH_TOKEN`。
- 静态规则只有 23 条，比 [GuardDog](https://github.com/DataDog/guarddog) 的 YARA + Semgrep 规则库浅得多：真实恶意样本上，我们主要靠杀软兜底，不靠规则。
- 没有 rug-pull 检测（「今天干净、明天改成恶意」），也没有包生态层扫描（lockfile 对比、全量 typosquat 数据）。这两块 [`agent-preflight`](https://www.npmjs.com/package/@sinouw/agent-preflight) 和 [`pkgbouncer`](https://www.npmjs.com/package/pkgbouncer) 做得比我们好。

## 目录结构

```
skills/github-safe-fetch/
├── SKILL.md              # 触发描述 + Agent 工作流
├── MEMORY.md             # 十行，贴进宿主记忆面板的那份
├── agents/               # 豆包 / OpenAI 风格技能面板的元数据
├── references/rules.md   # 每条检测规则的含义，以及已知误报
├── references/mcp.md     # MCP 工具参考 + 客户端接入
└── scripts/
    ├── gh_safe.py        # CLI：浏览、下载、隔离、导出、清理
    ├── ghapi.py          # 传输层：REST 优先，gh 兜底，令牌解析
    ├── mcp_server.py     # stdio MCP 服务器，全部转发给 gh_safe.py
    ├── scanner.py        # 静态引擎 + 卡巴斯基/Defender 集成
    ├── deps.py           # diff 里的依赖清单变动
    ├── vt.py             # 可选的 VirusTotal 哈希查询（没有上传通道）
    └── motw.py           # 给 extract/export 写出的文件补 Mark-of-the-Web
scripts/                  # 往豆包技能目录安装的脚本
integrations/             # 十一个宿主的接入件，一个宿主一个目录
├── install.py            # 替换占位符、写入、语法校验
├── claude-code/          # 钩子 + 斜杠命令 + .mcp.json
├── codex/  gemini-cli/  cursor/  windsurf/  cline/  continue/
├── copilot-vscode/  claude-desktop/  cherry-studio/  doubao/
tests/smoke.py            # 不变量 + CLI + MCP 往返 + 接入件
tests/offline.py          # 不联网的那一半；CI 跑的就是它
docs/                     # 正文的唯一源；x.md 与 x-zh.md 成对
publish-wiki.ps1          # docs/ → wiki 页、_Sidebar.md、_Footer.md
sync-issues.ps1           # issue → %LOCALAPPDATA%\doubao-agent-toolkit\_State，维护 TRIAGE.md
make-release-notes.ps1    # 从 CHANGELOG 抽一节，生成 release notes 文本
```

`docs/` 是源，wiki 是产物。别在网页上直接改 wiki 页——下一次 `publish-wiki.ps1` 会把它覆盖掉。

## 移植到其他 Agent

两种路子：`integrations/` 里已经有十一个宿主的现成件，直接用 `install.py` 装；不在列表里的，看 `SKILL.md` 的 frontmatter（触发契约）和 `agents/*.yaml`（面板元数据），或者直接把 `gh_safe.py` 当普通 CLI 用——它输出 JSON，不依赖任何框架。

## 许可

MIT

