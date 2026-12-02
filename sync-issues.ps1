# Pull GitHub issues into a local workspace, and reply from here.
#
# The workflow is: work locally, edit the code here, push from here, answer the
# issue from here. This script is the "from here" part.
#
#   .\sync-issues.ps1                          # pull all open issues + comments
#   .\sync-issues.ps1 -All                     # include closed ones
#   .\sync-issues.ps1 -Reply 12 -Body "..." -AiDrafted
#   .\sync-issues.ps1 -Reply 12 -BodyFile .\reply.md
#   .\sync-issues.ps1 -Close 12 -AiDrafted
#
# Output goes under %LOCALAPPDATA%\doubao-agent-toolkit\_State\issues\ , outside
# the repository: issue bodies are other people's words, not project source, and
# must not be committed.

param(
    [switch]$All,
    [string]$OutDir,

    [int]$Reply = 0,
    [string]$Body,
    [string]$BodyFile,
    [int]$Close = 0,
    [switch]$AiDrafted,

    [string]$Repo = 'micvchan/doubao-agent-toolkit',
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'

$gh = 'C:\Program Files\GitHub CLI\gh.exe'
if (-not (Test-Path $gh)) {
    $cmd = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $cmd) { throw '找不到 gh.exe。安装 GitHub CLI 或把路径填进 $gh。' }
    $gh = $cmd.Source
}

function Get-Body([string]$Inline, [string]$File) {
    $text = $Inline
    if (-not $text -and $File) {
        if (-not (Test-Path $File)) { throw "找不到正文文件：$File" }
        $text = Get-Content $File -Raw -Encoding UTF8
    }
    if (-not $text) { throw '回复要有内容：-Body "..." 或 -BodyFile path' }
    if ($AiDrafted) { $text = "> AI 助手起草，维护者已确认。`n`n" + $text.Trim() }
    return $text
}

# ---------- triage ledger ----------
# Created once, appended to afterwards. Never rewritten: the columns that matter
# (type / what it blocks / our answer / state) are filled in by hand, and an
# overwrite would silently erase those decisions.

function Update-Triage([string]$Path, $OpenIssues, [string[]]$Header) {
    $rowOf = { param($i) "| #$($i.number) | | $($i.title) | | 待分诊 | - |" }

    if (-not (Test-Path -LiteralPath $Path)) {
        $rows = @($OpenIssues | ForEach-Object { & $rowOf $_ })
        $text = (@($Header) + $rows) -join "`n"
        [IO.File]::WriteAllText($Path, $text + "`n", [Text.UTF8Encoding]::new($false))
        return "已创建分诊台账：$Path（$($rows.Count) 条）"
    }

    $lines = Get-Content -LiteralPath $Path -Encoding UTF8
    $known = New-Object System.Collections.Generic.HashSet[int]
    foreach ($l in $lines) {
        $m = [regex]::Match($l, '^\|\s*#(\d+)\s*\|')
        if ($m.Success) { [void]$known.Add([int]$m.Groups[1].Value) }
    }

    # Only the unknown ones get a row — appending every open issue would
    # duplicate rows on every run and turn the table into noise.
    $new = @($OpenIssues | Where-Object { -not $known.Contains([int]$_.number) })
    if (-not $new) { return '台账无新增条目' }
    $rows = @($new | ForEach-Object { & $rowOf $_ })

    # Insert after the last table row, so the markdown table stays contiguous
    # and existing rows — including the hand-filled ones — keep their position.
    $lastRow = -1
    for ($k = 0; $k -lt $lines.Count; $k++) { if ($lines[$k] -match '^\|') { $lastRow = $k } }

    $out = [System.Collections.Generic.List[string]]::new()
    if ($lastRow -lt 0) {
        foreach ($l in $lines) { $out.Add($l) }
        $rows | ForEach-Object { $out.Add($_) }
    } else {
        for ($k = 0; $k -le $lastRow; $k++) { $out.Add($lines[$k]) }
        $rows | ForEach-Object { $out.Add($_) }
        for ($k = $lastRow + 1; $k -lt $lines.Count; $k++) { $out.Add($lines[$k]) }
    }
    [IO.File]::WriteAllText($Path, ($out -join "`n") + "`n", [Text.UTF8Encoding]::new($false))
    return "台账追加 $($new.Count) 条：$((($new | ForEach-Object { "#$($_.number)" }) -join ', '))"
}

# ---------- self test ----------
# The append path is the one that can destroy hand-written triage decisions, so
# it gets a test that does not need the network: build a ledger, append, then
# re-run and confirm nothing was rewritten.

if ($SelfTest) {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("triage-selftest-" + [guid]::NewGuid().ToString('N').Substring(0, 8) + ".md")
    $h = @('# Issue 分诊台账', '', '| # | 类型 | 阻塞或影响 | 我们的方案 | 状态 | 回复 |', '| --- | --- | --- | --- | --- | --- |')
    $mk = { param($n, $t) [pscustomobject]@{ number = $n; title = $t } }
    $fail = 0

    Update-Triage -Path $tmp -OpenIssues @((& $mk 1 'first'), (& $mk 2 'second')) -Header $h | Out-Null
    $after = Get-Content -LiteralPath $tmp -Encoding UTF8
    if (($after | Where-Object { $_ -match '^\| #\d' }).Count -ne 2) { 'FAIL 初次写入条数不对'; $fail++ }

    # Simulate a maintainer filling a row in by hand.
    $edited = $after -replace '^\| #1 \| \| first \| \| 待分诊 \| - \|$', '| #1 | bug | blocks diff on binaries | documented patch_missing | 已修 | 是 |'
    [IO.File]::WriteAllText($tmp, ($edited -join "`n") + "`n", [Text.UTF8Encoding]::new($false))

    Update-Triage -Path $tmp -OpenIssues @((& $mk 1 'first'), (& $mk 2 'second'), (& $mk 3 'third')) -Header $h | Out-Null
    $after = Get-Content -LiteralPath $tmp -Encoding UTF8

    if (-not ($after | Where-Object { $_ -eq '| #1 | bug | blocks diff on binaries | documented patch_missing | 已修 | 是 |' })) {
        'FAIL 手工填写的行被改掉了'; $fail++
    }
    $rows = @($after | Where-Object { $_ -match '^\| #\d' })
    if ($rows.Count -ne 3) { "FAIL 追加后条数不对：$($rows.Count)"; $fail++ }
    if (-not ($rows[2] -match '^\| #3 \|')) { 'FAIL 新行没有接在表格末尾'; $fail++ }

    # Re-running with no new issue must not touch the file at all.
    $mtime = (Get-Item $tmp).LastWriteTimeUtc
    Start-Sleep -Milliseconds 30
    $msg = Update-Triage -Path $tmp -OpenIssues @((& $mk 1 'first'), (& $mk 2 'second'), (& $mk 3 'third')) -Header $h
    if ($msg -ne '台账无新增条目') { "FAIL 无新增时返回：$msg"; $fail++ }
    if ((Get-Item $tmp).LastWriteTimeUtc -ne $mtime) { 'FAIL 无新增时仍然写了文件'; $fail++ }

    Remove-Item -LiteralPath $tmp -Force
    if ($fail -eq 0) { 'selftest ok: 追加、保留手工行、无新增不写盘' } else { "selftest failed: $fail" }
    if ($fail -gt 0) { exit 1 }
    return
}

# ---------- reply / close mode ----------

if ($Reply -gt 0 -or $Close -gt 0) {
    if ($Reply -gt 0) {
        $text = Get-Body $Body $BodyFile
        $tmp = [IO.Path]::GetTempFileName()
        try {
            Set-Content -LiteralPath $tmp -Value $text -Encoding UTF8 -NoNewline
            & $gh issue comment $Reply --repo $Repo --body-file $tmp
            if ($LASTEXITCODE -ne 0) { throw "回复 #$Reply 失败" }
            "已回复 #$Reply"
        } finally { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
    }

    if ($Close -gt 0) {
        $ghArgs = @('issue', 'close', "$Close", '--repo', $Repo)
        if ($Body -or $BodyFile) {
            $text = Get-Body $Body $BodyFile
            $tmp = [IO.Path]::GetTempFileName()
            Set-Content -LiteralPath $tmp -Value $text -Encoding UTF8 -NoNewline
            $ghArgs += @('--comment-file', $tmp)
        }
        & $gh @ghArgs
        "已关闭 #$Close"
    }
    return
}

# ---------- sync mode ----------

if (-not $OutDir) {
    $root = if ($env:DOUBAO_TOOLKIT_ROOT) { $env:DOUBAO_TOOLKIT_ROOT } else { Join-Path $env:LOCALAPPDATA 'doubao-agent-toolkit' }
    $OutDir = Join-Path $root '_State\issues'
}
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

$state = if ($All) { 'all' } else { 'open' }
$json = & $gh issue list --repo $Repo --state $state --limit 200 `
    --json number,title,state,author,createdAt,updatedAt,labels,body,comments,url
if ($LASTEXITCODE -ne 0) { throw '拉取 issue 失败（检查 gh auth status）' }

$issues = $json | ConvertFrom-Json

$triagePath = Join-Path $OutDir 'TRIAGE.md'
$header = @(
    '# Issue 分诊台账'
    ''
    "规则见 https://github.com/$Repo/wiki/Issue-Triage-zh"
    ''
    '状态：`待分诊` → `已定位` → `已修待验证` → `已修` / `不修`'
    ''
    '| # | 类型 | 阻塞或影响 | 我们的方案 | 状态 | 回复 |'
    '| --- | --- | --- | --- | --- | --- |'
)

if (-not $issues) {
    Set-Content -LiteralPath (Join-Path $OutDir 'INDEX.md') -Value "无 issue（state=$state）。仓库当前没有待处理条目。`n" -Encoding UTF8
    Update-Triage -Path $triagePath -OpenIssues @() -Header $header
    "无 issue。输出目录：$OutDir"
    return
}

$idx = New-Object System.Text.StringBuilder
[void]$idx.AppendLine("# Issue 同步（state=$state）")
[void]$idx.AppendLine('')
[void]$idx.AppendLine("生成时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')　仓库：$Repo")
[void]$idx.AppendLine('')
[void]$idx.AppendLine('| # | 状态 | 标题 | 作者 | 最后更新 | 评论 |')
[void]$idx.AppendLine('| --- | --- | --- | --- | --- | --- |')

foreach ($i in ($issues | Sort-Object number)) {
    $labels = if ($i.labels) { ($i.labels | ForEach-Object { $_.name }) -join ', ' } else { '' }
    $nComments = if ($i.comments) { $i.comments.Count } else { 0 }
    [void]$idx.AppendLine("| #$($i.number) | $($i.state) | $($i.title) | $($i.author.login) | $($i.updatedAt.Substring(0,10)) | $nComments |")

    $md = New-Object System.Text.StringBuilder
    [void]$md.AppendLine("# #$($i.number) — $($i.title)")
    [void]$md.AppendLine('')
    [void]$md.AppendLine("- 状态：$($i.state)")
    [void]$md.AppendLine("- 作者：@$($i.author.login)")
    [void]$md.AppendLine("- 创建：$($i.createdAt)")
    [void]$md.AppendLine("- 更新：$($i.updatedAt)")
    [void]$md.AppendLine("- 标签：$(if ($labels) { $labels } else { '（无）' })")
    [void]$md.AppendLine("- 链接：$($i.url)")
    [void]$md.AppendLine('')
    [void]$md.AppendLine('## 正文')
    [void]$md.AppendLine('')
    [void]$md.AppendLine($i.body)
    if ($i.comments) {
        [void]$md.AppendLine('')
        [void]$md.AppendLine("## 评论（$($i.comments.Count)）")
        foreach ($c in ($i.comments | Sort-Object createdAt)) {
            [void]$md.AppendLine('')
            [void]$md.AppendLine("### @$($c.author.login) — $($c.createdAt)")
            [void]$md.AppendLine('')
            [void]$md.AppendLine($c.body)
        }
    }
    Set-Content -LiteralPath (Join-Path $OutDir "issue-$($i.number).md") -Value $md.ToString() -Encoding UTF8
}

Set-Content -LiteralPath (Join-Path $OutDir 'INDEX.md') -Value $idx.ToString() -Encoding UTF8

# ---------- triage ledger ----------
# Created once, appended to afterwards. Never rewritten: the columns that matter
# (type / what it blocks / our answer / state) are filled in by hand, and an
# overwrite would silently erase the decisions.

$open = $issues | Where-Object { $_.state -eq 'OPEN' } | Sort-Object number
Update-Triage -Path $triagePath -OpenIssues $open -Header $header

"同步 $($issues.Count) 条 issue → $OutDir"
$issues | Sort-Object number | ForEach-Object {
    $nC = if ($_.comments) { $_.comments.Count } else { 0 }
    "  #$($_.number) [$($_.state)] $($_.title)  (评论 $nC)"
}
