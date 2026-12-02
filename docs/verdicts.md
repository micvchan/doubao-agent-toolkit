---
layout: default
title: Verdicts
---

# Verdicts

[中文](verdicts-zh.md)

Every download, every `inspect`, and every `diff` ends in one of three words. They answer "what did I see", not "is this safe".

| Verdict | Triggered when | What you may do |
| --- | --- | --- |
| `PASS` | inert data (text / image / media / document), no critical or high finding, AV clean or unavailable-but-reported | read it, export it |
| `REVIEW` | executable, script, archive, or unknown binary; medium findings; a `diff` that touched a script or executable; a file whose patch could not be fetched | explain the risk to the user, let them decide, run only inside a disposable VM |
| `BLOCK` | critical or high findings (download-and-execute, AV tampering, persistence, credential theft, ransomware markers, zip-slip), or AV detected something, or the file vanished during the scan | stop, report the rule and the line |

## The two mistakes people make with `PASS`

**`PASS` is not "trusted".** It means the static rules found nothing and the engine said nothing. A signed, clean, and still malicious binary passes. A novel unpacker described in prose passes. A `PASS` is evidence, and its strength is "nothing known fired".

**`PASS` on a `diff` is even narrower.** `diff` scans only added lines, and only the patch it managed to fetch. It says: *this change did not add code matching the download-and-execute / AV-tampering / persistence / credential-theft patterns*. It does not say the repository is clean — the backdoor may have been committed last year. That distinction is written into the response's `notes`, not just the docs.

## Why removed lines are ignored

A deletion cannot execute. Judging removed lines would produce false alarms on every cleanup commit — a security PR that removes `curl … | bash` would be flagged for removing it. The numbered lines in a finding are therefore added-line numbers in the new file, so you can open the file and land on the line.

## When `patch_missing` appears

Binary files, generated files, and diffs beyond the character budget have no patch to scan. The response lists them under `patch_missing` and the overall verdict drops to `REVIEW` — "I could not look" must never read like "I looked and it was fine".

## Two results that are not verdicts

A **digest mismatch** is the one case where the file is destroyed before any scan runs. `fetch --sha256 …` (or a release asset with a GitHub-reported digest) states what the bytes *should* be; if the download is not that, it is deleted, `verdict` is `BLOCK`, and `risk_kinds` carries `digest-mismatch`. Scanning would be theatre: the findings would describe some file you never asked for.

An **expired quarantine item** is refused at `export` with an error code, not a verdict. A verdict from an hour ago describes evidence that has since aged out; the honest move is to fetch again. `scan` still works on expired items — reading a stale local file changes nothing outside the sandbox.

## A dependency swap is not a finding

`diff` reports manifest changes as data rather than as a rule hit: a package that appeared, a pinned version that was loosened into a range, a name that sits one edit away from the name it replaced. None of it moves the verdict unless `--strict-deps` is passed — a genuine refactor and a typosquat are the same two lines of text to a parser.

What the list buys you is the sentence that would otherwise never be written: *this update also adds two packages nobody has heard of.* A `PASS` produced without reading `dependencies` is a verdict about code that runs, not about code that gets pulled in.

## A third-party opinion is not a verdict

A VirusTotal lookup (`--vt`) is attached to the report and never folded into the verdict. If a networked third party could move the verdict up or down, then whoever controls that third party controls the verdict.

Two failure modes matter more than the hits. `found: false` means VirusTotal has never seen the hash — nobody reported it, which is not the same as clean, and new or private builds are missing by default. `detected: 0` means the engines holding the file had nothing to say, which is also not "safe". Neither sentence may be shortened into "it's clean". See [VirusTotal](virustotal.md).
