---
description: 审计一个 GitHub 仓库或 release，全程不落本机可执行位置
argument-hint: owner/repo 或 owner/repo@v1.2.3
allowed-tools: Bash(python:*), Read, Write
---

目标：`$ARGUMENTS`。全程只用 github-safe-fetch 的 CLI，**不要** curl / wget / git clone / npm install，也不要运行任何下载下来的东西。

1. 先看有没有值钱的线索，不下载：
   `python "{{TOOLKIT}}/scripts/gh_safe.py" search --repo $ARGUMENTS`
2. 按上一步给出的 item id 列出文件清单（压缩包只读清单，不解压到磁盘）：
   `python "{{TOOLKIT}}/scripts/gh_safe.py" tree --id <id>`
3. 只把可疑文件拉进隔离区并体检：
   `python "{{TOOLKIT}}/scripts/gh_safe.py" fetch --id <id> --paths <path>`
   `python "{{TOOLKIT}}/scripts/gh_safe.py" scan --id <id>`
4. 报告四件事，缺一条就不算完：`verdict`（PASS/WARN/BLOCK）、命中规则、二进制/脚本清单、是否建议在本机使用。
5. 如果结论是"想跑起来才知道"，明确说：需要在一次性云主机上跑，本机不执行。不要为了给出答案而破例。

`verdict=BLOCK` 时不要重试、不要换镜像源、不要建议关杀软。
