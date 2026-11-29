[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Task,

    [string[]]$Topics = @('current'),

    [string]$SessionName = 'session',

    [string]$OutputRoot
)

$ErrorActionPreference = 'Stop'

if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw 'PowerShell 7 or newer is required.'
}

$root = Split-Path -Parent $PSScriptRoot
$handoff = Join-Path $root 'docs\handoff'
$readme = Join-Path $handoff 'README.md'
$current = Join-Path $handoff 'CURRENT.md'
$promptTemplatePath = Join-Path $handoff 'NEW-SESSION-PROMPT.md'
$allowedTopics = @('current', 'firmware', 'qemu', 'issues', 'build', 'history', 'evidence')
$normalizedTopics = foreach ($entry in $Topics) {
    foreach ($part in ($entry -split ',')) {
        $topic = $part.Trim().ToLowerInvariant()
        if (-not $topic) {
            continue
        }
        if ($topic -notin $allowedTopics) {
            throw "Unknown topic '$topic'. Allowed: $($allowedTopics -join ', ')"
        }
        $topic
    }
}
$Topics = @($normalizedTopics | Select-Object -Unique)

foreach ($required in @($readme, $current, $promptTemplatePath)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "Missing handoff document: $required"
    }
}

$topicDocs = @{
    current  = 'CURRENT.md'
    firmware = 'FIRMWARE.md'
    qemu     = 'RUNTIME-QEMU.md'
    issues   = 'KNOWN-ISSUES.md'
    build    = 'BUILD-DEPLOY.md'
    history  = 'HISTORY.md'
    evidence = 'EVIDENCE.md'
}

$selectedTopics = @('current') + @($Topics | Where-Object { $_ -ne 'current' } | Select-Object -Unique)
$selectedDocs = foreach ($topic in $selectedTopics) {
    $relative = Join-Path 'docs\handoff' $topicDocs[$topic]
    $full = Join-Path $root $relative
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
        throw "Missing topic document for '$topic': $full"
    }
    $relative.Replace('\', '/')
}

$safeName = ($SessionName.ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim('-')
if (-not $safeName) {
    $safeName = 'session'
}

if (-not $OutputRoot) {
    $OutputRoot = Join-Path $root 'artifacts\handoff-sessions'
}
$OutputRoot = [System.IO.Path]::GetFullPath($OutputRoot)
$artifactRoot = [System.IO.Path]::GetFullPath((Join-Path $root 'artifacts'))
if (-not $OutputRoot.StartsWith($artifactRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "OutputRoot must stay under $artifactRoot"
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$sessionDir = Join-Path $OutputRoot "$stamp-$safeName"
New-Item -ItemType Directory -Path $sessionDir -Force | Out-Null

$branch = 'unknown'
$head = 'unknown'
try {
    $branch = (& git -C $root rev-parse --abbrev-ref HEAD 2>$null).Trim()
    $head = (& git -C $root rev-parse --short=12 HEAD 2>$null).Trim()
} catch {
    # The generated context remains useful in a non-git copy.
}

$docLines = ($selectedDocs | ForEach-Object { "- ``$_``" }) -join "`n"
$currentText = Get-Content -Raw -LiteralPath $current
$baselineMatch = [regex]::Match($currentText, '当前基线：([^\r\n]+)')
$baseline = if ($baselineMatch.Success) { $baselineMatch.Groups[1].Value.Trim() } else { 'unknown' }

$templateText = Get-Content -Raw -LiteralPath $promptTemplatePath
$templateMatch = [regex]::Match($templateText, '(?s)```text\r?\n(.*?)\r?\n```')
if (-not $templateMatch.Success) {
    throw "Could not find the fenced text prompt in $promptTemplatePath"
}

$generatedAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss K'
$prompt = $templateMatch.Groups[1].Value.
    Replace('{{GENERATED_AT}}', $generatedAt).
    Replace('{{BRANCH}}', $branch).
    Replace('{{HEAD}}', $head).
    Replace('{{BASELINE}}', $baseline).
    Replace('{{TASK}}', $Task).
    Replace('{{DOC_LIST}}', $docLines)

$contextPath = Join-Path $sessionDir 'CONTEXT.md'
Set-Content -LiteralPath $contextPath -Value $prompt -Encoding utf8

Write-Output "CONTEXT_PATH=$contextPath"
Write-Output ''
Write-Output $prompt

