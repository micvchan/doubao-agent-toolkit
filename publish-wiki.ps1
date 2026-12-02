# Publish the docs/ pages into the GitHub Wiki.
#
# Prerequisite, once only: open https://github.com/micvchan/doubao-agent-toolkit/wiki
# while signed in and create the first page (title "Home", any body).
# GitHub does not create the wiki git repository until a page exists, so there
# is no way to do this from the command line.
#
#   .\publish-wiki.ps1                    # docs/ -> wiki (clone, commit, push)
#   .\publish-wiki.ps1 -DryRun            # show the mapping, touch nothing
#   .\publish-wiki.ps1 -OutDir .\out      # render the wiki tree locally, no git
#
# -OutDir exists so the transformation can be inspected and tested without a
# wiki repository, and so the same tree could be served by Pages if wanted.

param(
    [string]$Root = $PSScriptRoot,
    [string]$OutDir,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

$repo = 'micvchan/doubao-agent-toolkit'
$wikiUrl = "https://github.com/$repo.wiki.git"

# docs/ file -> wiki page name. Order here is the order of the sidebar.
$map = [ordered]@{
    'index.md'              = 'Home.md'
    'index-zh.md'           = 'Home-zh.md'
    'install.md'            = 'Install.md'
    'install-zh.md'         = 'Install-zh.md'
    'safety-model.md'       = 'Safety-Model.md'
    'safety-model-zh.md'    = 'Safety-Model-zh.md'
    'verdicts.md'           = 'Verdicts.md'
    'verdicts-zh.md'        = 'Verdicts-zh.md'
    'virustotal.md'         = 'VirusTotal.md'
    'virustotal-zh.md'      = 'VirusTotal-zh.md'
    'detection-rules.md'    = 'Detection-Rules.md'
    'detection-rules-zh.md' = 'Detection-Rules-zh.md'
    'mcp-tools.md'          = 'MCP-Tools.md'
    'mcp-tools-zh.md'       = 'MCP-Tools-zh.md'
    'hosts.md'              = 'Hosts.md'
    'hosts-zh.md'           = 'Hosts-zh.md'
    'issue-triage.md'       = 'Issue-Triage.md'
    'issue-triage-zh.md'    = 'Issue-Triage-zh.md'
}

# A sidebar entry names a docs/ source; an unnamed one is a bug, not a typo to
# be tolerated — a missing page in the sidebar is a dead wiki link forever.
function WikiPage([string]$src) {
    if (-not $map.Contains($src)) { throw "侧边栏引用了未映射的页面: $src" }
    return [IO.Path]::GetFileNameWithoutExtension($map[$src])
}

function ConvertTo-WikiText([string]$path) {
    $lines = Get-Content -LiteralPath $path -Encoding UTF8

    # Jekyll front matter has no meaning on a wiki page; GitHub would render
    # the --- block as body text.
    if ($lines.Count -gt 0 -and $lines[0].Trim() -eq '---') {
        $end = 1
        while ($end -lt $lines.Count -and $lines[$end].Trim() -ne '---') { $end++ }
        if ($end -lt $lines.Count) {
            $rest = if ($end + 1 -lt $lines.Count) { $lines[($end + 1)..($lines.Count - 1)] } else { @() }
            $lines = $rest
        }
    }

    $text = ($lines -join "`n")
    # The blank line that separated front matter from the title would otherwise
    # become a leading blank line on the wiki page.
    $text = $text.TrimStart("`n", "`r")


    # [x](hosts.md) -> [x](Hosts). Wiki links are page names, and the file
    # extension would point at a nonexistent page.
    foreach ($src in $map.Keys) {
        $target = [IO.Path]::GetFileNameWithoutExtension($map[$src])
        $text = $text -replace ('\]\(' + [regex]::Escape($src) + '\)'), ("](" + $target + ")")
    }
    return $text
}

function New-Sidebar {
    $en = @(
        @('index.md',           'Overview'),
        @('install.md',         'Install')
        @('safety-model.md',    'Safety model'),
        @('verdicts.md',        'Verdicts'),
        @('virustotal.md',      'VirusTotal (optional)'),
        @('detection-rules.md', 'Detection rules'),
        @('mcp-tools.md',       'MCP tools'),
        @('hosts.md',           'Hosts'),
        @('issue-triage.md',    'Issue triage')
    )
    $zh = @(
        @('index-zh.md',           '总览'),
        @('install-zh.md',         '安装')
        @('safety-model-zh.md',    '安全模型'),
        @('verdicts-zh.md',        '判定口径'),
        @('virustotal-zh.md',      'VirusTotal（可选）'),
        @('detection-rules-zh.md', '检测规则'),
        @('mcp-tools-zh.md',       'MCP 工具'),
        @('hosts-zh.md',           '宿主接入'),
        @('issue-triage-zh.md',    'Issue 处理规范')
    )

    $sb = [System.Collections.Generic.List[string]]::new()
    $sb.Add('**doubao-agent-toolkit**')
    $sb.Add('')
    $sb.Add('[Home](' + (WikiPage 'index.md') + ') · [中文首页](' + (WikiPage 'index-zh.md') + ')')
    $sb.Add('')
    $sb.Add("[$repo](https://github.com/$repo) · [Issues](https://github.com/$repo/issues) · [Releases](https://github.com/$repo/releases)")
    $sb.Add('')
    $sb.Add('**English**')
    foreach ($e in $en) { $sb.Add('- [' + $e[1] + '](' + (WikiPage $e[0]) + ')') }
    $sb.Add('')
    $sb.Add('**中文**')
    foreach ($e in $zh) { $sb.Add('- [' + $e[1] + '](' + (WikiPage $e[0]) + ')') }
    $sb.Add('')
    $sb.Add('Every page exists in both languages; the `-zh` suffix is the Chinese one.')
    return $sb -join "`n"
}

function New-Footer {
    $parts = @(
        'AI-assisted project · MIT · Maintainer [micvchan](https://github.com/micvchan)'
        ('— before filing an issue, read [Issue triage](' + (WikiPage 'issue-triage.md') + ') / [Issue 处理规范](' + (WikiPage 'issue-triage-zh.md') + ').')
        'Doubao is the only tested host; the other ten adapters are docs-only.'
    )
    return $parts -join ' '
}

function Write-WikiTree([string]$Dest) {
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
    $n = 0
    foreach ($src in $map.Keys) {
        $path = Join-Path $Root "docs/$src"
        if (-not (Test-Path -LiteralPath $path)) {
            throw "docs/$src 不存在，但映射表里有它。补文件或删映射。"
        }
        $text = ConvertTo-WikiText $path
        [IO.File]::WriteAllText((Join-Path $Dest $map[$src]), $text, [Text.UTF8Encoding]::new($false))
        $n++
    }
    [IO.File]::WriteAllText((Join-Path $Dest '_Sidebar.md'), (New-Sidebar), [Text.UTF8Encoding]::new($false))
    [IO.File]::WriteAllText((Join-Path $Dest '_Footer.md'), (New-Footer), [Text.UTF8Encoding]::new($false))
    return $n
}

if ($DryRun) {
    foreach ($src in $map.Keys) {
        $exists = Test-Path -LiteralPath (Join-Path $Root "docs/$src")
        "{0,-22} -> {1,-22} {2}" -f $src, $map[$src], $(if ($exists) { 'ok' } else { 'MISSING' })
    }
    return
}

if ($OutDir) {
    $dest = if ([IO.Path]::IsPathRooted($OutDir)) { $OutDir } else { Join-Path $Root $OutDir }
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
    $n = Write-WikiTree $dest
    "已渲染 $n 个页面 + _Sidebar.md + _Footer.md → $dest"
    return
}

$wiki = Join-Path $env:TEMP 'dat-wiki'
if (Test-Path -LiteralPath $wiki) { Remove-Item -LiteralPath $wiki -Recurse -Force }

git clone $wikiUrl $wiki 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error "wiki 仓库还不存在。先在浏览器登录 GitHub，打开 https://github.com/$repo/wiki 创建第一页（标题 Home），再回来跑这个脚本。"
    exit 1
}

$written = Write-WikiTree $wiki

Push-Location $wiki
try {
    # A fresh clone into %TEMP% inherits no identity; set it locally so this
    # works on a machine where git has never been configured.
    git config user.name  "micvchan"
    git config user.email "micvchan@users.noreply.github.com"
    git add -A
    if (git status --porcelain) {
        git commit -m "docs: sync wiki pages from docs/" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "commit 失败" }
        git push
        if ($LASTEXITCODE -ne 0) { throw "推送失败" }
        "已同步 $written 个页面 + 侧边栏 + 页脚到 wiki"
    } else {
        "wiki 已是最新，无需更新"
    }
} finally {
    Pop-Location
}

