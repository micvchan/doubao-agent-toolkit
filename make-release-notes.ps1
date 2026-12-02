# Build release notes for one version out of the CHANGELOG.
#
#   .\make-release-notes.ps1 -Version 0.5.0            # English, to stdout
#   .\make-release-notes.ps1 -Version 0.5.0 -Lang zh   # Chinese
#   .\make-release-notes.ps1 -Version 0.5.0 -OutFile notes.md
#
# Publishing is a separate, deliberate act: this script only produces the text.
# A release page, once published, is never edited — corrections go into the
# Archive note of the CHANGELOG entry.

param(
    [Parameter(Mandatory = $true)][string]$Version,
    [ValidateSet('en', 'zh')][string]$Lang = 'en',
    [string]$OutFile,
    [string]$Root = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'

$name = if ($Lang -eq 'zh') { 'CHANGELOG.zh-CN.md' } else { 'CHANGELOG.md' }
$changelog = Join-Path $Root $name
if (-not (Test-Path $changelog)) { throw "找不到 $name：$changelog" }

$lines = Get-Content $changelog -Encoding UTF8
$start = -1
for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match ('^##\s*\[' + [regex]::Escape($Version) + '\]')) { $start = $i; break }
}
if ($start -lt 0) { throw "$name 里没有 [$Version] 这一节" }

$end = $lines.Count
for ($i = $start + 1; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^##\s') { $end = $i; break }
}

$body = ($lines[($start + 1)..($end - 1)] -join "`n").Trim()
$repo = 'micvchan/doubao-agent-toolkit'

# The heading in the file may carry a suffix (e.g. "0.5.0 (not tagged yet)" /
# "0.5.0（尚未打 tag）"); keep it, minus the link syntax Keep a Changelog uses.
$heading = $lines[$start] -replace '^##\s+', ''

$nl = "`n"
$footer = if ($Lang -eq 'zh') {
    @(
        '安装：[README](https://github.com/' + $repo + '/blob/main/README.zh-CN.md) · '
        '细节：[CHANGELOG](https://github.com/' + $repo + '/blob/main/CHANGELOG.zh-CN.md)'
        ''
        '豆包是唯一在本机实测过的宿主；其余十家适配件是 docs-only，没有跑过。'
    )
} else {
    @(
        'Install: [README](https://github.com/' + $repo + '/blob/main/README.md) · '
        'Details: [CHANGELOG](https://github.com/' + $repo + '/blob/main/CHANGELOG.md)'
        ''
        'Doubao is the only host tested on this machine; the other ten adapters are docs-only.'
    )
}

$text = (@(
    "## $heading"
    ''
    $body
    ''
    '---'
    ''
) + $footer) -join $nl

if ($OutFile) {
    Set-Content -LiteralPath $OutFile -Value $text -Encoding UTF8
    "已写入 $OutFile（$($body.Length) 字符）"
} else {
    $text
}
