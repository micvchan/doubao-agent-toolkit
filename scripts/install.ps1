<#
.SYNOPSIS
    Install the github-safe-fetch skill into a Doubao (or compatible) skill directory.

.EXAMPLE
    .\scripts\install.ps1

.EXAMPLE
    .\scripts\install.ps1 -Dest "D:\my-skills" -Force
#>
[CmdletBinding()]
param(
    [string]$Dest = (Join-Path $env:LOCALAPPDATA "Doubao\User Data\Profile 1\.doubao\agent_mode\workspace\.user_skills"),
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$source = Join-Path $repoRoot "skills\github-safe-fetch"
if (-not (Test-Path -LiteralPath $source)) {
    throw "Skill folder not found: $source (run this from a clone of doubao-agent-toolkit)"
}

$target = Join-Path $Dest "github-safe-fetch"
if ((Test-Path -LiteralPath $target) -and -not $Force) {
    Write-Host "Already installed at $target"
    Write-Host "Re-run with -Force to overwrite in place."
    exit 1
}

# 逐文件覆盖，而不是整目录复制。两个原因：
#   1. 目标已存在时 Copy-Item -Recurse 会嵌套成 github-safe-fetch\github-safe-fetch
#   2. 豆包的 AppData 树会拦截删除（删除返回成功但文件还在），所以「先删后拷」在这棵树里必然失效
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
New-Item -ItemType Directory -Force -Path $target | Out-Null

$files = @(Get-ChildItem -LiteralPath $source -Recurse -File)
foreach ($f in $files) {
    $rel = $f.FullName.Substring($source.Length).TrimStart("\")
    $dst = Join-Path $target $rel
    $dir = Split-Path -Parent $dst
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    [IO.File]::Copy($f.FullName, $dst, $true)
}

# 写完必须逐个核对：这棵树被系统策略保护，写入失败有时不报错
$bad = @()
foreach ($f in $files) {
    $rel = $f.FullName.Substring($source.Length).TrimStart("\")
    $dst = Join-Path $target $rel
    if (-not (Test-Path -LiteralPath $dst)) { $bad += $rel; continue }
    if ((Get-FileHash -LiteralPath $dst).Hash -ne (Get-FileHash -LiteralPath $f.FullName).Hash) { $bad += $rel }
}
if ($bad.Count -gt 0) {
    Write-Warning "以下 $($bad.Count) 个文件没写进去（被本机策略拦截，脚本不会假装成功）："
    $bad | ForEach-Object { Write-Host "  - $_" }
    exit 1
}

$nested = Join-Path $target "github-safe-fetch"
if (Test-Path -LiteralPath $nested) {
    Write-Warning "发现 0.1.0 安装脚本留下的嵌套副本：$nested"
    Write-Warning "该目录拦截删除，请手动删除（不影响新版本使用）"
}

Write-Host "Installed: $target ($($files.Count) files verified)"

$cli = Join-Path $target "scripts\gh_safe.py"
if (Get-Command python -ErrorAction SilentlyContinue) {
    Write-Host "`nEnvironment check (python $cli doctor):"
    & python $cli doctor
} else {
    Write-Warning "python not found on PATH; install Python 3.10+ and run: python `"$cli`" doctor"
}

Write-Host "`nMCP server (works with any MCP client, not just Doubao):"
Write-Host "  python `"$target\scripts\mcp_server.py`" --selftest"
Write-Host "  setup examples: $target\references\mcp.md"
