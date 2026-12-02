# Pull request

**English** · [简体中文](#简体中文)

## What this changes / 改了什么

<!-- one paragraph; link the issue if there is one / 一段话，有 issue 就带上链接 -->

## Why / 为什么

<!-- the problem behind the change; "refactor" is not a reason / 说清问题本身，「重构一下」不算理由 -->

## Safety impact / 安全影响

Tick what applies. If the change touches the sandbox, the scanner rules, the domain whitelist or the host adapters, say so here — this is the only part of the template that is not optional.

- [ ] 不碰 `skills/github-safe-fetch/scripts/`（No change to the safety boundary）
- [ ] 碰了，并且说明理由 / Touches it, reason above
- [ ] 新增或修改了检测规则（规则要在 `references/rules.md` 里写清误报边界 / new or changed rule, with false-positive notes）
- [ ] 新增了「能执行下载内容」的代码路径（这种 PR 一律不合并 / a path that can execute downloaded content — never merged）

## Checks / 检查

- [ ] `python tests/offline.py` 通过 / passes
- [ ] `python tests/smoke.py` 通过（本机联网跑过；CI 只跑 offline / ran locally with network）
- [ ] 中英文文档都改了 / both language versions updated
- [ ] CHANGELOG 有对应条目 / CHANGELOG entry added

## Notes for the reviewer / 给审查者的说明

<!-- anything you are unsure about; "I did not test host X" is a useful sentence, not a weakness -->
