# Build release notes for one version out of CHANGELOG.md.
#
#   .\make-release-notes.ps1 -Version 0.4.0            # print to stdout
#   .\make-release-notes.ps1 -Version 0.4.0 -OutFile notes.md
#
# Publishing is a separate, deliberate act: this script only produces the text.
# A release page, once published, is never edited — corrections go into the
# Archive note of the CHANGELOG entry.

param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$OutFile,
    [string]$Root = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'

$changelog = Join-Path $Root 'CHANGELOG.md'
if (-not (Test-Path $changelog)) { throw "找不到 CHANGELOG.md：$changelog" }

$lines = Get-Content $changelog -Encoding UTF8
$start = -1
for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match ('^##\s*\[' + [regex]::Escape($Version) + '\]')) { $start = $i; break }
}
if ($start -lt 0) { throw "CHANGELOG.md 里没有 [$Version] 这一节" }

$end = $lines.Count
for ($i = $start + 1; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^##\s') { $end = $i; break }
}

$body = ($lines[($start + 1)..($end - 1)] -join "`n").Trim()
$repo = 'micvchan/doubao-agent-toolkit'

$nl = "`n"
$text = @(
    "## $Version"
    ''
    $body
    ''
    '---'
    ''
    "Install: [README](https://github.com/$repo/blob/main/README.md) · "
    "Details: [CHANGELOG](https://github.com/$repo/blob/main/CHANGELOG.md)"
    ''
    'Doubao is the only host tested on this machine; the other ten adapters are docs-only.'
) -join $nl

if ($OutFile) {
    Set-Content -LiteralPath $OutFile -Value $text -Encoding UTF8
    "已写入 $OutFile（$($body.Length) 字符）"
} else {
    $text
}
