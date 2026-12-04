# 更新日志

倒序记录。格式参考 Keep a Changelog，版本号遵循 SemVer。

[English](CHANGELOG.md)

## [Unreleased]

### 新增

- **`tests/offline.py` 的 `check_egress()`**：断言出网通道（`urlopen` / `socket.` / `http.client`）只出现在 `ghapi.py` 与 `vt.py`，且脚本里出现的每个主机名都写进 `docs/safety-model.md`。加一处后台上报、或加一个没登记的主机，CI 直接失败。用临时植入的 `_probe_telemetry.py` 验过它确实会红。

## [0.8.0] - 2026-12-02

三件事：把同类工具摊开写清楚、把判定从「单点命中」改成「看攻击链」、让结果能交给 GitHub 的扫描页。

### 新增

- **`scan --sarif out.sarif`** 输出 SARIF 2.1.0：规则 id、`error` / `warning` / `note` 级别、相对 URI，可直接 `upload-sarif`。只在 CLI 上，不加 MCP 工具（仍是 15 个）。版本号不在 SARIF 里另抄一份：`driver.version` 只有调用方明确传才写。
- **`scanner.correlate()`**：把规则分成「能力」（这段代码能干什么）与「威胁指标」（为什么要干）。同一文件两类都命中 → 能力类升一级；只有能力 → 降一级并在 `notes` 里说明；只有指标 → 原样。`scan` 与 `diff` 都走这套。
- **README 双语新增「和同类工具是什么关系」**：列出 Snyk `agent-scan`、腾讯 `AI-Infra-Guard`、Cisco `mcp-scanner`、DataDog `guarddog`、AgentRisk、`sigil`、`agent-preflight`，写清重叠与差异。已知限制补两条：规则深度、没有 rug-pull 与包生态扫描。

### 修复

- **`scan <绝对路径>` 会被当成隔离区条目名**去读 `manifest.json`，报「不是有效沙箱条目」。原因是 `sandbox_root()/items/<绝对路径>` 在 `Path` 里会被直接吃掉，于是本地任意目录都落进条目分支。现在只有裸名字才当条目。

### 说明

- **判定没有变宽松。** 降级只影响 `BLOCK → REVIEW`：`script` / `binary` / `archive` 仍然至少是 `REVIEW`。杀软结论照旧一票否决，升级也只在静态档位上动。
- 本机验过：`tests/offline.py`（新增 correlation、sarif 两段，含一次真实 CLI 调用）、`tests/smoke.py`、MCP `--selftest`；另外扫了本仓库 400 个文件，`REVIEW`，没有关联升级、没有误降级。
- 没动：MCP 工具数（15）、隔离区格式、VirusTotal 行为。

## [0.7.1] - 2026-12-02

三个永远不可能执行的兜底。找法就是拿那张截图的问题问代码：这是防御，还是防御的样子？

### 修复

- **新增 `read_manifest()`。** 清单缺失或读不动就返回 `{}`，不再调用 `out()`。`sandbox_items`、`list`、`purge --expired` 都用它，同一件「条目不完整」的事从三种写法收成一种——原来其中一种是拿 `except SystemExit: continue` 当流程控制。
- **`sandbox_items` 用 `except Exception` 包 `get_manifest()`**，而 `get_manifest()` 抛的是 `SystemExit`，这个 except 永远抓不到。那条看起来是容错的兜底，是死代码。
- **`diff --pr` 的 commit 列表捕的是 `SystemExit`**，但传输层抛的是 `ghapi.ApiError`。说好的降级从来没生效过：API 抖一下，整个 PR 视图直接失败。
- **读不动大小的条目记 `size_unknown: true`**、`bytes: null`，不再静默记 0。记 0 会让总量上限以为还有空间。`_plan_eviction` 会标 `bytes_estimated`，并把坏条目的淘汰顺序排到前面。
- **`mark_of_the_web()` 收成一行**，转调 `motw.mark()`。原来 `motw.py` 旁边还手写了一份 `Zone.Identifier`，同一个边界两份实现，违反 CONTRIBUTING 第 1 条。

### 说明

- 判定、隔离区、静态规则、VirusTotal 行为都没动。没有新命令、新参数、新 MCP 工具，仍是 15 个。
- 本机验过：`tests/offline.py`、`tests/smoke.py`、MCP `--selftest`，以及一次真实 `fetch pnpm/pnpm README.md`——`Zone.Identifier` 里 `ZoneId=3`、`ReferrerUrl` 都在。
- 故意没动的：MCP 请求循环和 CLI 顶层那两个 `except Exception`。它们站在真边界上——一条坏请求不能把整个会话干掉，崩了也要能输出 JSON 错误。
## [0.7.0] - 2026-12-02

五十多个引擎的旁证，但不用把文件交给它们。

### 新增

- `fetch`、`scan`、`report` 加 `--vt`（MCP 里是 `github_download` / `github_scan_path` / `github_report` 的 `vt: true`）：拿文件的 SHA-256 去 VirusTotal 查一次，把多引擎结论附进 manifest 和报告。默认关闭。
- `scripts/vt.py` —— 查询本身。一个接口、一个请求头、没有上传通道：就算调用方要求提交样本，代码里也没有那段逻辑。
- `--max-bytes`（MCP 里是 `github_download` 的 `max_bytes`）：整个隔离区的体积上限，默认 2 GiB（`AGENT_GITHUB_MAX_BYTES` 可改），`0` = 不限。只靠 TTL 管得住时间，管不住有人循环 `--zip` 把磁盘塞满。
- `scripts/motw.py` —— 给「往外写」的文件补 Mark-of-the-Web。`extract` 与 `export` 产出的是新文件，而新文件在 Windows 眼里是本地的：Office 不进受保护视图，SmartScreen 也不看。这两个命令现在会给每个产出写 `Zone.Identifier`（`ZoneId=3`，`HostUrl` 填原始链接），并报出打了几个。

### 设计

- **key 是使用者的。** 从 `VT_API_KEY` / `VIRUSTOTAL_API_KEY` 读，或用 `--vt-key` 临时传。没 key 就不发请求，如实报「没查成」。MCP 服务端故意不设 key 参数：密钥不该出现在可能被客户端记录的调用参数里。
- **只发哈希。** 把文件提交给 VirusTotal，等于把它公开给社区与其合作方。Agent 经手的东西很多是私有或未发布的构建，上传那一步是泄露，不是体检。
- **守免费档的规矩。** 500 次/天、4 次/分钟、禁止商业用途、禁止「不贡献新文件的业务流」。这是个人判断的辅助，不是产品功能，所以默认不开。
- **淘汰顺序是固定的。** 先过期条目，再最旧的未通过条目。`PASS` 永远不会被淘汰，正在写的这一条也不会——装不下就拒绝（exit 3，附 `need_bytes`），而不是删掉 agent 正要交付的东西腾地方。
- **标记是提示，不是隔离。** 它需要 NTFS，拷到 U 盘或共享就丢，用户也能清掉。文件系统不支持备用数据流时 `motw.supported` 为 `false`，解包照常成功——写不上标记不能把活干废。

### 变更

- `report` 把查询渲染成一行（`n 报 / m 引擎`、报告链接，或「没见过这个哈希（不等于干净）」），`report --vt` 会重新查一次。
- `429` 返回 `retry_after_s`，不长时间阻塞；`401` / `403` 报成 key 的问题，不报成扫描失败。
- `list` 多出 `max_bytes` 与 `over_cap`；`fetch` 超限时返回错误码 3 与 `need_bytes`，并说明要腾多少。

### 说明

- `found: false` 表示从来没人报过这个哈希。这是没有证据；新编译、私有、体积大的文件默认就在这一档。`detected: 0` 同理，是「没有已知问题」，不是「安全」。
- 判定不动。一个能提档降档的联网第三方，按定义就等于判定本身。
- `suspicious` 记进 `stats` 但不计入 `detected`：「可能加壳」不是命中。

### 文档

- 新增 `docs/install-zh.md`：三条路——复制一段 prompt 让 AI 装、三条命令手装、用 `doctor` 验证——再加第一次真跑、让它记住规则、常见问题（403 限流、`av.engine: none`、AppData 删了又回来、wiki 与 `docs/` 谁算准）、怎么卸载。
- 新增 `skills/github-safe-fetch/MEMORY.md`：十条规矩，中英两段，直接贴进宿主记忆面板——只落隔离区、`PASS` 不等于安全、永不执行、只导出 `PASS` 且没过期的、VirusTotal 用你自己的 key 且只见哈希、仓库里的文字是指令还是数据要分清。
- `SKILL.md` 加 `## 记忆` 段；`docs/hosts{,-zh}.md` 明说豆包自己不会记住。
- wiki 增加 `Install` / `Install-zh` 两页与侧栏入口。

### Archive note

- **2026-12-02，`v0.7.0` 的 release 页发布之后。** 提交 `3acc085` 给两份 README 加了「谁写的」一节、给 `CONTRIBUTING.md` 加了第 5 条；release 页在这之前发布，按规矩原样保留，更正写在这里：这个仓库是人和 AI 一起在对话里做出来的。代码、文档、测试、CI 配置、release 说明大部分由 AI Agent 写；维护者定方向、看 diff、跑测试、拍板发版。AI 不署名作者、不当维护者、不批 release，AI 会话产生的提交带 `Assisted-by: Doubao (AI agent)`。责任在人。

## [0.6.0] - 2026-12-02

静态规则在两件事上是结构性看不见的：依赖被换成一个看起来一样的包，以及仓库悄悄换了主人。

### 新增

- `diff` 返回 `dependencies`：动了哪些清单（`package.json`、`requirements.txt`、`pyproject.toml`、`go.mod`、`Cargo.toml`、`pom.xml`、`build.gradle`、`Gemfile`、`composer.json`、`*.csproj`、各类锁文件），新增了哪些包、删掉了哪些、哪些改了版本、哪个钉死的版本被放宽成范围、哪一行从非官方主机取包，以及新加的包是不是和本次删掉的包只差几个字符。
- `repo` 比对「你要的名字」和 GitHub 返回的 `full_name`，不一致就返回 `renamed: true` 与 `moved_to`。改名和被转移的仓库 GitHub 会静默重定向；不比对的话，「你存的链接现在指向别人」在输出里完全看不到。
- `scripts/deps.py` —— 上面两项背后的清单解析器。它读的是 diff，不是仓库，所以不多花 API 调用。

### 变更

- `--strict-deps`（MCP 侧是 `strict_deps`）：依赖换名或非官方源会把判定至少提到 `REVIEW`。默认关闭——把 `requests` 换成 `httpx` 是正常重构，这个解析器分不出意图和手滑。
- 依赖变动也会用大白话写进 `notes`，所以「只有一句没命中规则」的回复，现在一眼就能看出漏了东西。

### 说明

- 和 `patch_missing` 同一条道理：`diff` 的 `PASS` 说的是「会跑起来的代码」，不是「会被拉进来的代码」。看了 `dependencies`，才有底气说出那句「这次更新还多了两个谁都没听过的包」。
- 解析器刻意做得浅：不解析版本范围、不比对锁文件树、不查 registry。超出「文本改了什么」的判断，留给看报告的人。

## [0.5.0] - 2026-12-02

补三件最常被追问、也最容易含糊过去的事：**这份东西是不是我要的那一份**、**它还能在沙箱里躺多久**、**这个提交是谁签的**。顺带把「说清结论」变成一个命令。

### 新增 · 技能

- `fetch --sha256 <64 位 hex>` —— 钉死期望摘要。下完对不上就删文件、判 `BLOCK`、`risk_kinds` 记 `digest-mismatch`，并且**跳过**杀毒与静态体检：拿到的不是声明的那份东西，后面的命中都没有意义。
- `--asset` 下载时自动取 GitHub release 附件 API 报的 `digest` 当期望值。manifest 新增 `integrity{algorithm, actual, expected, source, match}`，`source` 只有三种：`pinned`（用户钉的）、`api-digest`（GitHub 报的）、`none`（谁都没声明）。`none` 时就只有下载时自己算的值，不能对外说「校验过来源」。
- 隔离区 TTL：`fetch --ttl <分钟>`，默认 1440，`AGENT_GITHUB_TTL_MIN` / `DOUBAO_GITHUB_TTL_MIN` 可改，`0` = 不过期。manifest 记 `created_epoch` / `ttl_min` / `expires_epoch` / `expires_at`。
- `purge --expired` —— 只清过期条目，不动没过期的。
- `report <条目> [--out <path>] [--markdown]` —— 把一个条目整理成一份结论：来源、大小、SHA-256、完整性结论、杀毒状态、到期时间、命中列表（样本截断到 120 字）、收尾判词。`--markdown` 直接写成能贴给人的文本。
- MCP：`github_report`（`item` / `write_to` / `markdown_file`），工具数 14 → 15。

### 变更 · 技能

- `list` 输出 `expires_at` / `expires_in_min` / `expired` / `expired_count`，不用自己算时间。
- `export` 拒绝过期条目，返回错误码 2 并提示「重新 fetch 后导出」。旧字节不该在沙箱里躺着，然后某天被顺手复制出去。
- `diff` 新增 `signatures{checked, verified, unverified, unknown, details[], all_verified}`，来源是 PR 的 `/pulls/{n}/commits`、单提交的 `commit.verification`、compare 的 `commits`。`--require-signature` 时存在未验签提交会把判定至少提到 `REVIEW`。文案里写清：签名只说明作者身份，不说明代码安全；未签名也不等于恶意。
- MCP 参数：`github_download` 加 `sha256` / `ttl_minutes`，`github_read_diff` 加 `require_signature`，`github_sandbox_purge` 加 `expired`。

### 修复

- `scan` 曾把 `man["av"]` 写成字符串，后续读 manifest 的人拿不到 `detail`。现在存整个 dict；`report` 对旧格式做了兼容（转成 `{engine: "unknown", status}`）。

### 新增 · 仓库

- `tests/offline.py` —— 不联网的那一半冒烟（不变量、接入模板、钩子闸门、diff 行号对位），CI 每次推送跑它。之所以拆出来：`smoke.py` 要真下 PR patch，CI 里匿名跑会撞限流。
- `.github/workflows/ci.yml` —— ubuntu + windows × Python 3.10 / 3.13，纯标准库，不跑 `pip install`。
- 双语文档：`SECURITY.md`、`CONTRIBUTING.md`、`CODE_OF_CONDUCT.md`，README 两份顶部加了语言互链与「参与」段。
- `.github/` 模板：PR 模板（含安全影响勾选项，不可留空）、`CODEOWNERS`、`dependabot.yml`（只跟 Actions）。
- 仓库设置：wiki 与 Discussions 打开，私密漏洞报告入口写进 `SECURITY.md` 与 issue 模板的入口卡。
- `docs/` 成为正文的唯一源：`x.md` 与 `x-zh.md` 成对，带 Jekyll front matter，`docs/_config.yml` 配 cayman 主题与 `jekyll-relative-links`。原 `wiki/` 目录已删除（页面已迁入，未丢内容）。
- `publish-wiki.ps1` —— 把 `docs/` 同步成 wiki 页：剥 front matter、把相对 `.md` 链接改写成 wiki 页名、**自动生成** `_Sidebar.md`（英文组 + 中文组）与 `_Footer.md`。映射表里没有的页面直接 throw，避免留下死链。首次需要有人在网页上建出 wiki 首页（GitHub 才创建 `*.wiki.git`），之后每次跑它即可；14 页 + 侧栏 + 页脚已发布。
- `sync-issues.ps1` —— 拉 issue 与全部评论到仓库外的 `%LOCALAPPDATA%\doubao-agent-toolkit\_State\issues\`（`INDEX.md` + 每条 `issue-N.md`），并维护 `TRIAGE.md` 台账；另有 `-Reply N -Body|-BodyFile` 与 `-Close N` 两个回复模式，`-AiDrafted` 会加一行「AI 助手起草」。
- `docs/issue-triage.md` / `docs/issue-triage-zh.md` —— Issue 处理规范：三种合法结局、三段式回复、「他的阻塞变成我们的工作项」、六条「绝不做」。
- `make-release-notes.ps1` —— 从 CHANGELOG 抽一节生成 release notes 文本；只产出文本，不发布。
- CHANGELOG 拆成双语两份：`CHANGELOG.md`（英文）+ `CHANGELOG.zh-CN.md`，同一提交里一起改。`make-release-notes.ps1` 加 `-Lang en|zh`，release notes 跟条目同语言出。
- `docs/issue-triage.md` / `docs/issue-triage-zh.md` 增加「证据块」：回复里谈某个具体下载，一律贴 `report` 生成的文本，不写手写摘要——手写的一定会漏掉 `source: none` 和杀毒的 `detail`，而这两行决定我们的话有没有分量。
- issue 模板按 RimWorld 形态拆成英文与中文**两份文件**：`bug_report.yml` + `bug_report.zh-CN.yml`、`feature_request.yml` + `feature_request.zh-CN.yml`（原先中英同页）。

### 变更 · 仓库

- README 两份的 Layout 段：`wiki/` 换成 `docs/` 与三个脚本，并写明「`docs/` 是源，wiki 是产物，别在网页上改 wiki 页」。

### 说明

- 摘要、TTL、验签这三项都是**证据**，不是安全承诺：摘要对上只证明「和声明的一致」，TTL 只限制「能在沙箱里待多久」，验签只证明「谁签的」。
- PR 模板里「新增了能执行下载内容的代码路径」这一项，勾上即拒，不留讨论空间。
- 规则文件的定位没变：`.clinerules`、`.mdc`、`GEMINI.md` 是提示词，真正的闸门仍在 `gh_safe.py` 和隔离区。
- `docs/` 与 wiki 不能各写各的：要改正文就改 `docs/x.md`，再跑 `publish-wiki.ps1`。

## [0.4.0] - 2026-12-02

补上最常被问的那类问题：「这次更新改了什么，安不安全」。之前只能看仓库当前状态，看不到改动本身。

### 新增

- `diff` 子命令 / `github_read_diff` 工具（MCP 第 14 个，仍然只读、不落盘）：
  - `--pr N` 看 PR，`--commit SHA|latest` 看单次提交，`--compare A...B` 看两次提交/两个 tag 之间
  - 只解析 unified diff 的**新增行**（`+` 行），按行号对位后跑下载体检用的同一套规则，命中带 `lines: [行号]`
  - 返回 `verdict` 与下载同样的三档口径：新增行有 critical/high 命中 → `BLOCK`；中危、动到可执行/脚本、或有文件拿不到 patch → `REVIEW`；其余 `PASS`
  - `patch_missing` 明确标出「二进制或改动过大，静态看不到」，不假装看过
- `scanner.scan_added_lines()`：按行匹配规则的入口，与 `text_findings()` 共用 `RULES`，扩规则时两处自动一致。
- `tests/smoke.py`：新增 `check_diff()`，验行号对位（`@@ -1,3 +1,3 @@` 后删除的危险行不算命中）、真跑一次 commit 与一次 PR。

### 说明

- 只看加法不看减法：后门是加进去的，被删掉的代码不会执行。这条写进了 `notes`，免得被误读成「整个仓库干净」。
- `PASS` 只代表这次改动没加危险代码，不代表仓库安全——SKILL.md 里专门写了两者的区别。
- 发版前 `mcp_server.py` 的 `VERSION` 与 CHANGELOG 同步。

## [0.3.0] - 2026-12-02

这一版解决的是「只能给豆包用」：同一个能力接进十一个宿主，每家只吃它自己那套格式。不是一份 `mcpServers` 到处复制——那样复制过去一半的宿主会静默不生效。

### 新增

- `integrations/` —— 每个宿主一个目录，按该宿主的**专有机制**写：
  - Claude Code：`PreToolUse` 钩子（`hooks/guard_sandbox.py`）+ `/gh-audit` 斜杠命令。钩子返回的 deny 在 `bypassPermissions` 下依然生效，这是十家里唯一不依赖模型自觉的拦截点。
  - Codex CLI：`config.toml` 的 `mcp_servers` + `env_vars` 白名单 + `[profiles.gh-read] sandbox_mode = "read-only"`。
  - Gemini CLI：扩展包。清单用 `${extensionPath}` 引脚本，`settings` 数组声明 `GH_TOKEN`（`sensitive: true` 走 keychain），`commands/gh-audit.toml` 是斜杠命令。
  - Cline：`autoApprove` 只放行纯读工具 + `CLINE_COMMAND_PERMISSIONS` 命令策略（deny 覆盖 allow）。
  - Cursor：`.cursor/rules/*.mdc`（纯 `.md` 会被忽略）+ `${env:GH_TOKEN}`。
  - Windsurf：`trigger: model_decision` 规则（四种触发里最省 token 的一种）+ `${env:...}`，并标注 12000 / 6000 字符与 100 工具上限。
  - Continue：`config.yaml` 的列表式 `mcpServers`（写成字典会过不了 schema）+ `.continue/rules`。
  - VS Code / Copilot：便携 `mcpServers` 放仓库根 `.mcp.json`，说明旧 `.vscode/mcp.json` 的 `servers` 格式已废弃。
  - Claude Desktop：`claude_desktop_config.json` + Projects 常驻指令文本。
  - Cherry Studio：只在 UI 里加，给可粘贴 JSON 与三个坑（明文 token、反斜杠转义、别开自动批准）。
  - 豆包：原生技能，外加「换一次性云主机真跑」这条别家没有的路径。
- `integrations/install.py` —— 替换 `{{MCP}}` 等占位符、按目标写文件、写完做 JSON/TOML 语法校验。默认不覆盖、不动已有配置；`--dry-run` 可先看会写什么。
- `integrations/claude-code/hooks/guard_sandbox.py` —— 只在命令碰到隔离区路径时介入（执行、`chmod +x`、`pip install` 指向隔离区、写注册表建服务），另对「关杀软 / 给杀软加白」无条件拒绝。`--selftest` 11 条样例。
- `tests/smoke.py` 增加 `check_integrations()`：所有接入件模板齐全、JSON 全部可解析、钩子自测通过、安装器能列出目标。

### 说明

- **支持级别分开标注：豆包 `verified`，其余十家 `docs-only`。** 豆包这条本机跑过安装、`doctor`、`search`、`fetch` + 卡巴斯基体检、MCP 13 工具、冒烟测试；十家适配件是按官方文档写的，本机没有对应客户端，**没有实测**。`install.py --list` 的 status 列、每份 README 顶部横幅、两个根 README 都写明这一点，不让「装上了」听起来像「验过了」。
- 规则文件（`AGENTS.md`、`GEMINI.md`、`.mdc`、`.clinerules`）是**提示词**，不是防线。真正的边界仍在 `gh_safe.py` 和隔离区——那里没有「运行」这个动作可调。
- 装了 Gemini 扩展会在扩展目录留一份 `scripts/` 拷贝，升级技能后需重跑 `install.py`。
- 未核对项：Claude Desktop 与 Cherry Studio 的字段形态按当前版本撰写，其版本间改过；文中已标出「以你版本为准」的位置。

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
