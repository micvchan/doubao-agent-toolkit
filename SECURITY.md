# Security policy / 安全策略

**English** · [简体中文](#简体中文)

## Reporting a vulnerability / 报告漏洞

Use GitHub's private advisory form: **https://github.com/micvchan/doubao-agent-toolkit/security/advisories/new**

Please do not open a public issue for anything in the scope below. If the form is unavailable to you, open a public issue that says nothing but "I have a security report, please open a channel" — no details, no reproducer.

通过 GitHub 的私下漏洞报告入口提交：**https://github.com/micvchan/doubao-agent-toolkit/security/advisories/new**

下面范围内的东西请不要开公开 issue。如果入口用不了，就开一个只写「有安全问题，请开私密通道」的 issue，别写细节、别贴复现步骤。

What helps: the command you ran, the JSON output, the file or patch that triggered it, and whether antivirus was active.

有用的信息：你跑的命令、JSON 输出、触发它的文件或 patch、杀软当时是否在跑。

## What counts as a vulnerability / 什么算漏洞

In scope — anything that breaks one of these:

- **执行**：下载来的内容被运行、被 `eval`、被 `shell=True`、被 `pip install`、被写进 `PATH`/计划任务/启动项
- **逃逸**：写入落在隔离区之外，或路径穿越（`..`、符号链接、`realpath` 没归一）
- **绕过**：域名白名单被绕过、`api.github.com` 路径被诱导成任意 URL、重定向没被重新校验
- **误判为安全**：把危险的改动判成 `PASS`（例如 `diff` 只看新增行时的行号错位、规则漏了一条能直接下毒的写法）
- **杀软失效被掩盖**：杀软不可用时仍报告「干净」，或把「文件扫描中消失」当成通过
- **凭据**：令牌被写进日志、被带进子进程环境、被远端内容读到

范围外：某个上游仓库本身有毒（这是检测对象，不是本项目的漏洞）、宿主接入件在本机没实测（文档已标明 `docs-only`）、杀软自身误报。

## What I will do / 我会做什么

- 48 小时内确认收到，给一个初步判断（是不是漏洞、大概影响面）。
- 修复走正常提交；如果已经发了 release，**不改已发布的 release 页**，在 `CHANGELOG.md` 对应条目的 Archive note 里写更正。
- 修复前会问你希望怎么署名。不署名完全可以。

- Confirm within 48 hours with a first judgement (real or not, rough blast radius).
- Fix lands as a normal commit. If a release is already published, the release page is **not** edited; the correction goes into the Archive note of that CHANGELOG entry.
- You get credited however you want, including not at all.

## Supported versions / 支持范围

Only `main` is supported. There are no published releases yet; when there are, this section gets a table.
