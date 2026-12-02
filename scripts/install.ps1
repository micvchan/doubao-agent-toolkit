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

# Merge instead of delete-then-copy: some hosts (including Doubao's own AppData
# tree) block deletions, and a failed delete should not abort the install.
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item -LiteralPath $source -Destination $target -Recurse -Force

Write-Host "Installed: $target"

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
