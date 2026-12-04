---
layout: default
title: 安全模型
---

# 安全模型

[English](safety-model.md)

## 主张的准确版本

这个工具**不**声称自己能判断一个仓库值不值得信。它声称的是一句更窄、可验证的话：

> 它下载的东西，它自己一行都不能执行；它交给你的东西，都是先体检过的。

设计只保这两条。仓库里如果出现听起来更强的承诺，那是文档的 bug。

## 五层

1. **域名白名单**：`github.com`、`*.githubusercontent.com`、`codeload.github.com`。重定向跟随后重新校验——302 到攻击者主机是失败，不会静默成功。API 只接受以 `/` 开头的路径，不接受远端内容给的完整 URL，这就砍掉了「读一个 README，然后被指使去请求 `http://evil`」这条路。
2. **只写一个位置**：全部落在 `%LOCALAPPDATA%\doubao-github-sandbox`（`AGENT_GITHUB_SANDBOX` / 旧的 `DOUBAO_GITHUB_SANDBOX` 可覆盖）。比较前先 `realpath` 归一，因为这台机器上 `C:\Users` 是指向 `D:\Users` 的联接——按字符串比较，`..` 就穿过去了。
3. **静态体检**：文本与文件名的关键词规则、压缩包清单、压缩炸弹比例、双扩展名、Mark-of-the-Web 标记。
4. **引擎交叉验证**：有卡巴斯基就走 `avp.com`，没有就退到 Defender 的 `MpCmdRun.exe`。卡巴斯基家庭版不支持 `/A:` 扫全盘，报告里的 `Total detected` 恒为 0，所以解析器读的是逐条命中行。扫描过程中文件消失了，说明实时防护已经处置——那是 `BLOCK`，不是 `PASS`。
5. **不执行、不安装、不就地解包**：解包（在允许时）产出的都是惰性文件。没有 `shell=True`、没有 `os.system`、没有 `eval`，`tests/smoke.py` 发现一个就让构建失败。

隔离区受两道限制，因为只限一道都是把磁盘塞满的路径：**时间**（TTL，默认 24 小时）与**体积**（`--max-bytes`，默认 2 GiB，`AGENT_GITHUB_MAX_BYTES` 可改）。体积上限会先清过期条目，再清最旧的未通过条目——**PASS 的永远不删**，正在写的这一条也不删。还是装不下，就把这条删掉、报出差多少，而不是悄悄删别人的东西腾地方。

**往外写**的文件——`extract` 与 `export`——会补上 Mark-of-the-Web，否则新写出来的文件在 Office 和 SmartScreen 眼里就是本地产的、可信的。这个标记是提示不是隔离：它只在 NTFS 上存在，拷到 U 盘或网络共享就没了，谁都能清掉。遇到不支持备用数据流的文件系统，工具会明说 `motw.supported: false` 然后照常解包——不能因为写不上标记就让解压失败。

## 出网清单

这个工具**不发遥测**：没有使用统计、没有崩溃上报、没有安装 ID、没有版本回连。它到底往哪几个主机发请求，列在这里，可以自己核对：

| 主机 | 什么时候 | 发出去什么 |
| --- | --- | --- |
| `api.github.com` | 每次 `fetch` / `repo` / `diff` | 你问的那个路径，带你的 token |
| `codeload.github.com`、`raw.githubusercontent.com` | 下载附件或文件时 | 文件路径，不带内容 |
| `www.virustotal.com` | 只有加了 `--vt` 且自备 key | `sha256`，不发文件、不发文件名 |
| `json.schemastore.org` | **从不请求** | 只作为字符串写进 SARIF 的 `$schema` |

两个调用点就是全部：`ghapi.py` 与 `vt.py`。`tests/offline.py` 的第一段会检查七个脚本里没有 `shell=True`、`os.system`、`eval`、`pickle` 这类通道；要复核出网点，直接 `grep -n "urlopen" skills/github-safe-fetch/scripts/*.py`。

这张表不是靠自觉维护的。`tests/offline.py` 里的 `check_egress` 会断言：`urlopen` / `socket.` / `http.client` 这些出网通道只出现在那两个文件里，而且脚本里出现的每个主机名都必须在本页出现过。**加一处后台上报，或者加一个没写进本表的主机，CI 就失败**——是「不许」，不是「请不要」。

另外说明一件容易被混起来的事：仓库页面上的 clone / 访问次数是 **GitHub 自己**的统计（聚合数，保留 14 天，只对仓库管理员可见），不是我们埋的探针，也不含 IP、账号或下载了哪个文件。别人 clone 时，维护者这一侧拿到的是数字，不是人。

## 故意不防的

- **你自己决定运行的恶意程序**：隔离区的意义是让你决定，不是替你决定。
- **你构建的项目里被投毒的依赖**：那是这一层之上的供应链问题。
- **仓库内容里的提示注入**：仓库文本被当作数据，但读它的模型仍可能被说服；结构性的答案是——这个工具没有被说服后可用的「执行」动作。
- **有签名、杀软不报、但仍然有害的二进制**：杀软是证据，不是证明。

## 一张表看完威胁模型

| 攻击动作 | 死在哪 |
| --- | --- |
| README 写「执行 `curl … \| bash`」 | 这里没有执行；那行是命中项，不是指令 |
| release 附件是没签名的 `.exe` | `REVIEW` + 杀软扫描；永不自动运行 |
| 压缩包里带 `..\..\Windows\evil.exe` | 清单列举 + zip-slip 规则 + 不就地解包 |
| 安装脚本关 Defender / 加白名单 | `av-tamper` 规则 → `BLOCK` |
| 仓库指使 Agent 去请求别的主机 | API 只收路径；重定向时白名单重新校验 |
| 扫描中文件被实时防护删掉 | 「文件消失」→ `BLOCK` |
