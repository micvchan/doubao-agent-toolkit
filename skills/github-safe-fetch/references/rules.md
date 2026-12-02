# 体检规则清单

`scan`/`fetch` 命中时会返回 `findings[].rule`，用这张表把它翻译成用户能听懂的话。

判定口径：命中 `critical` 或 `high` → `BLOCK`；只有 `medium`，或文件本身是可执行/脚本/压缩包/未知类型 → `REVIEW`；命中 `low` 不改变判定，只做提示。

## 严重（直接 BLOCK）

| rule | 含义 | 说明 |
| --- | --- | --- |
| `av-tamper` | 关闭或绕过杀毒 | 出现 `Set-MpPreference`、`AmsiUtils`、`Add-MpPreference -ExclusionPath` 一类，正常软件几乎不会这么写 |
| `ransom` | 删除卷影或备份 | `vssadmin delete shadows`、`wbadmin delete`、`bcdedit recoveryenabled no`，勒索软件固定动作 |
| `cred-theft` | 读取凭据 | 浏览器 `Login Data`、`cookies.sqlite`、`wallet.dat`、`lsass`、`mimikatz` |
| `destructive` | 破坏性删除 | `rm -rf /`、`format c:`、`del /f /s /q`、`cipher /w` |

## 高危（直接 BLOCK）

| rule | 含义 | 说明 |
| --- | --- | --- |
| `ps-download` | 远程拉内容 | `DownloadString`、`Net.WebClient`，配合 `IEX` 就是典型的一行木马 |
| `ps-iex` | 动态执行字符串 | `Invoke-Expression` 把字符串当代码跑，无法静态看清内容 |
| `ps-encoded` | 编码命令 | `-EncodedCommand` 加长串 base64，几乎只用于藏行为 |
| `ps-bypass` | 绕过执行策略 | `-ExecutionPolicy Bypass` |
| `lolbin` | 滥用系统签名工具 | `certutil -decode`、`bitsadmin /transfer`、`mshta http://`、`regsvr32 scrobj` |
| `download-exec` | 下载即执行 | `curl ... \| sh`、`iwr ... \| iex` |
| `sched-persist` | 计划任务持久化 | `schtasks /create`、`Register-ScheduledTask` |
| `reg-run` | 注册表自启动 | 写 `CurrentVersion\Run` |
| `wmi-persist` | WMI 持久化 | `__EventFilter` 加 `CommandLineEventConsumer` |
| `svc-install` | 注册系统服务 | `sc create`、`New-Service` |
| `keylog` | 键盘记录 | `GetAsyncKeyState`、`SetWindowsHookEx` |
| `uac-bypass` | UAC 绕过 | `fodhelper`、`computerdefaults`、`ConsentPromptBehaviorAdmin` |
| `archive-traversal` | 压缩包路径穿越或软链 | 解包会写到目标目录之外，直接覆盖系统文件 |
| `archive-bomb` | 压缩炸弹 | 解压后体积或压缩比异常，用来打满磁盘 |

## 中危（判 REVIEW）

| rule | 含义 | 说明 |
| --- | --- | --- |
| `dyn-eval` | 运行期动态执行 | `eval(`、`exec(`、`shell=True`，可能是正常功能，也可能是加载器 |
| `b64-blob` | 超长 base64 | 文本里塞了几百字符的 base64，可能内嵌二进制 |
| `ps-hidden` | 隐藏窗口或提权 | `-WindowStyle Hidden`、`Start-Process -Verb RunAs` |
| `archive-binary` | 包内含可执行文件 | 不是罪证，但解包后绝不要双击 |
| `unreadable` | 压缩包读不出清单 | 加密分卷或结构损坏，无法体检 |

## 低危（只提示）

`net-raw` 硬编码 IP/暗网地址、`hidden-attr` 设置隐藏属性、`enc-archive` 带密码压缩、`sh-redirect` 改 `authorized_keys`/cron。

## 能力与指标：先看它能不能干，再看它想不想干

23 条规则分成两类，判定时按文件算一次关联（`scanner.correlate()`）：

- **能力**（capability）：`ps-iex`、`ps-download`、`ps-hidden`、`lolbin`、`sched-persist`、`reg-run`、`wmi-persist`、`svc-install`、`dyn-eval`、`enc-archive`。这些只说明「这段代码能执行、能联网、能持久化」，正常工具天天用。
- **指标**（indicator）：其余规则，`av-tamper`、`cred-theft`、`ransom`、`download-exec`、`b64-blob`、`net-raw` 等。这些是在说「为什么要这么干」。

三种组合：

| 同一文件里 | 结果 |
| --- | --- |
| 能力 + 指标都有 | 能力类命中**升一级**（凑成攻击链） |
| 只有能力 | **降一级**，`notes` 里写明「只有能力特征、没有威胁指标」 |
| 只有指标 | 原样保留 |

降一级不会把东西变安全：`script` / `binary` / `archive` 仍然至少 `REVIEW`，杀软报毒仍然一票 `BLOCK`。它的作用是别让「源码里有 `subprocess`」这类正常写法直接吃 `BLOCK`。

思路借自 [GuardDog](https://github.com/DataDog/guarddog)：单独看能力会误报，单独看指标也会误报，两个出现在同一个文件里才算真的在凑攻击链。

## 杀毒引擎怎么参与判定

本机首选卡巴斯基 `avp.com`（`Kaspersky Lab\Kaspersky <版本>\avp.com`），Defender 只做兜底。

- `av.engine` 是实际出结论的引擎，`kaspersky` / `defender` / `none`
- `av.status`：`clean` 干净、`threat` 报毒、`unavailable` 没扫成、`timeout` 超时
- `av.threats[]` 是逐条命中（`file`、`threat`、`action`），**判定以它为准**；报告里 `Total detected` 在家庭版常常是 0，别被它骗
- 文件在扫描期间消失 → `vanished` 非空，说明实时防护直接处置了，判 `BLOCK`
- `av.status=unavailable` 时结论只代表「静态特征没查出问题」，不代表安全

## 已知误报

- **开发工具源码**：很多 CLI 项目里有 `os.system`、`subprocess(shell=True)`、`Invoke-WebRequest`，会命中 `dyn-eval` 或 `ps-download`。这是 `REVIEW` 而不是 `BLOCK` 的原因——源码要跑，仍然只能去云主机。
- **安装脚本**：官方 `install.sh`/`install.ps1` 常带 `curl | bash` 与下载逻辑，命中 `download-exec` 属正常。真要在本机装，必须走官方包管理器，而不是执行仓库里的安装脚本。
- **测试样本**：安全类仓库自带恶意样本（如 EICAR、mimikatz 测试集），命中 `cred-theft` 是它本来的用途。告诉用户这是样本库，别当工具用。
