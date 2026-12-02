# Continue

> 状态：**docs-only** — 按官方文档编写，本机没有这个客户端，未实测。用前请对照你安装的版本核对字段。

Continue 的配置是 YAML，`mcpServers` 是**列表**不是字典（照抄别家的 JSON 会报 schema 错），项目级服务器还要各自独立成文件、且必须带 `name` / `version` / `schema` 三个字段。这些都不是"随便写写"能过校验的。

## 装

```bash
python integrations/install.py --target continue                 # 全局 ~/.continue
python integrations/install.py --target continue --scope project # 项目 .continue/
```

| 文件 | 落点 |
| --- | --- |
| `config.yaml` | `~/.continue/config.yaml`（安装器只补 `mcpServers` 这一项） |
| `rules/github-safe-fetch.md` | `.continue/rules/` |

项目级想更省事：把 `config.yaml` 里 `mcpServers` 那一项单独存成 `.continue/mcpServers/github-safe-fetch.yaml`，文件里补上 `name` / `version` / `schema`，就会被自动合并进去。

## token 不用配

Continue 对子进程环境变量的处理各版本不一样，但这里不依赖它：`gh_safe.py` 的令牌链是 `GH_TOKEN` → `GITHUB_TOKEN` → `gh auth token` → 匿名。你本机 `gh` 登录过，走第三条就有 5000 次/小时，配置里一个 token 字都不用写。

## 规则

`.continue/rules/*.md` 会自动加载，frontmatter 支持 `name` / `globs` / `alwaysApply` / `description`，按文件名**字典序**加载。多个规则之间有冲突时，改文件名前缀（`00-`、`10-`）比改内容快。

## 验

Continue 面板里 MCP 服务器列表能看到 `github-safe-fetch` 且连接成功即可。YAML 缩进错一格整份配置都会失效，报错很含糊——先跑 `python -c "import yaml,sys; yaml.safe_load(open('config.yaml'))"` 定位。
