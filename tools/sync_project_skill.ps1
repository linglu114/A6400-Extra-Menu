[CmdletBinding()]
param(
    [string]$CodexHome,

    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'

if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw 'PowerShell 7 or newer is required.'
}

$root = Split-Path -Parent $PSScriptRoot
$source = [System.IO.Path]::GetFullPath(
    (Join-Path $root '.agents\skills\a6400-project-ops'))

if (-not (Test-Path -LiteralPath $source -PathType Container)) {
    throw "Project skill source not found: $source"
}
if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf)) {
    throw "Project skill is missing SKILL.md: $source"
}

if (-not $CodexHome) {
    if ($env:CODEX_HOME) {
        $CodexHome = $env:CODEX_HOME
    } else {
        $CodexHome = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex'
    }
}

$CodexHome = [System.IO.Path]::GetFullPath($CodexHome)
$skillsRoot = [System.IO.Path]::GetFullPath((Join-Path $CodexHome 'skills'))
$target = [System.IO.Path]::GetFullPath((Join-Path $skillsRoot 'a6400-project-ops'))

if (-not $target.StartsWith($skillsRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Resolved skill target escaped the Codex skills directory: $target"
}

function Get-TreeDigest {
    param([Parameter(Mandatory = $true)][string]$Path)

    $base = [System.IO.Path]::GetFullPath($Path)
    $entries = Get-ChildItem -LiteralPath $base -Recurse -File |
        Sort-Object FullName |
        ForEach-Object {
            $relative = $_.FullName.Substring($base.Length + 1).Replace('\', '/')
            $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLowerInvariant()
            "$relative`t$hash"
        }
    $text = $entries -join "`n"
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($text)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return [Convert]::ToHexString($sha.ComputeHash($bytes)).ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

$sourceDigest = Get-TreeDigest -Path $source
if (-not (Test-Path -LiteralPath $target -PathType Container)) {
    if ($CheckOnly) {
        Write-Output "SKILL_STATUS=not_installed"
        Write-Output "SOURCE=$source"
        Write-Output "TARGET=$target"
        Write-Output "SOURCE_DIGEST=$sourceDigest"
        exit 2
    }

    New-Item -ItemType Directory -Path $skillsRoot -Force | Out-Null
    Copy-Item -LiteralPath $source -Destination $target -Recurse
    $targetDigest = Get-TreeDigest -Path $target
    Write-Output 'SKILL_STATUS=installed'
    Write-Output "SOURCE=$source"
    Write-Output "TARGET=$target"
    Write-Output "DIGEST=$targetDigest"
    exit 0
}

if (-not (Test-Path -LiteralPath (Join-Path $target 'SKILL.md') -PathType Leaf)) {
    throw "Existing target does not look like a skill and will not be replaced: $target"
}

$targetDigest = Get-TreeDigest -Path $target
if ($targetDigest -eq $sourceDigest) {
    Write-Output 'SKILL_STATUS=current'
    Write-Output "SOURCE=$source"
    Write-Output "TARGET=$target"
    Write-Output "DIGEST=$targetDigest"
    exit 0
}

if ($CheckOnly) {
    Write-Output 'SKILL_STATUS=outdated'
    Write-Output "SOURCE=$source"
    Write-Output "TARGET=$target"
    Write-Output "SOURCE_DIGEST=$sourceDigest"
    Write-Output "TARGET_DIGEST=$targetDigest"
    exit 3
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $skillsRoot "a6400-project-ops.backup-$stamp"
$backup = [System.IO.Path]::GetFullPath($backup)
if (-not $backup.StartsWith($skillsRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Resolved backup target escaped the Codex skills directory: $backup"
}

Move-Item -LiteralPath $target -Destination $backup
Copy-Item -LiteralPath $source -Destination $target -Recurse
$installedDigest = Get-TreeDigest -Path $target

if ($installedDigest -ne $sourceDigest) {
    throw "Installed skill digest mismatch. Previous copy is preserved at $backup"
}

Write-Output 'SKILL_STATUS=updated'
Write-Output "SOURCE=$source"
Write-Output "TARGET=$target"
Write-Output "BACKUP=$backup"
Write-Output "DIGEST=$installedDigest"

