#Requires -Version 5.1
<##
.SYNOPSIS
    List skill versions in this repository and in each local install target.

.DESCRIPTION
    Reads metadata.version from every plugins/<plugin>/skills/<skill>/SKILL.md and
    compares it with the copies installed for:
      - Codex     : %USERPROFILE%\.codex\skills\<skill>\SKILL.md
      - Copilot   : %USERPROFILE%\.copilot\installed-plugins\powerbi-agentic-plugins\<plugin>\skills\<skill>\SKILL.md
      - Claude    : the installPath recorded in %USERPROFILE%\.claude\plugins\installed_plugins.json
    Also reports the plugin-level version and git commit recorded by Claude Code.

    Read-only: never modifies the repository or any install location.

    Status values:
      OK            every installed copy matches the repository version
      STALE         at least one installed copy differs or has no version
      NOT INSTALLED skill is in the repository but no install target has it
      UNVERSIONED   skill in the repository has no metadata.version

.EXAMPLE
    .\scripts\list-skill-versions.ps1
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$repoRoot    = Split-Path -Parent $PSScriptRoot
$marketplace = 'powerbi-agentic-plugins'

function Get-SkillVersion {
    param([string]$SkillFile)
    if (-not (Test-Path -LiteralPath $SkillFile -PathType Leaf)) { return $null }
    $lines = Get-Content -LiteralPath $SkillFile
    if ($lines.Count -lt 1 -or $lines[0].Trim() -ne '---') { return $null }
    for ($i = 1; $i -lt $lines.Count; $i++) {
        if ($lines[$i].Trim() -eq '---') { break }
        # metadata.version (indented) or a top-level version: (used by some upstream copies)
        if ($lines[$i] -match '^\s*version:\s*[''"]?([^''"\s#]+)') { return $Matches[1] }
    }
    return $null
}

function Get-InstalledSkillVersion {
    # '-' = not installed here; '(none)' = installed but unversioned; otherwise the version.
    param([string]$SkillDir)
    if (-not (Test-Path -LiteralPath $SkillDir -PathType Container)) { return '-' }
    $v = Get-SkillVersion (Join-Path $SkillDir 'SKILL.md')
    if ($null -eq $v) { return '(none)' }
    return $v
}

# --- Repository skills -------------------------------------------------------
$repoSkills = @()
foreach ($pluginDir in Get-ChildItem -LiteralPath (Join-Path $repoRoot 'plugins') -Directory) {
    $skillsRoot = Join-Path $pluginDir.FullName 'skills'
    if (-not (Test-Path -LiteralPath $skillsRoot -PathType Container)) { continue }
    foreach ($skillDir in Get-ChildItem -LiteralPath $skillsRoot -Directory) {
        $repoSkills += [pscustomobject]@{
            Plugin  = $pluginDir.Name
            Skill   = $skillDir.Name
            Version = Get-SkillVersion (Join-Path $skillDir.FullName 'SKILL.md')
        }
    }
}

# --- Install targets ---------------------------------------------------------
$codexRoot   = Join-Path $env:USERPROFILE '.codex\skills'
$copilotRoot = Join-Path $env:USERPROFILE ".copilot\installed-plugins\$marketplace"
$claudeReg   = Join-Path $env:USERPROFILE '.claude\plugins\installed_plugins.json'

$claudeEntries = @{}
if (Test-Path -LiteralPath $claudeReg -PathType Leaf) {
    $reg = Get-Content -LiteralPath $claudeReg -Raw | ConvertFrom-Json
    foreach ($prop in $reg.plugins.PSObject.Properties) {
        if ($prop.Name -like "*@$marketplace") {
            $pluginName = $prop.Name.Split('@')[0]
            $entry = @($prop.Value)[0]
            $claudeEntries[$pluginName] = $entry
        }
    }
}

$skillRows = foreach ($s in $repoSkills) {
    $codex   = Get-InstalledSkillVersion (Join-Path $codexRoot "$($s.Skill)")
    $copilot = Get-InstalledSkillVersion (Join-Path $copilotRoot "$($s.Plugin)\skills\$($s.Skill)")
    $claude  = '-'
    if ($claudeEntries.ContainsKey($s.Plugin)) {
        $claude = Get-InstalledSkillVersion (Join-Path $claudeEntries[$s.Plugin].installPath "skills\$($s.Skill)")
    }

    $installed = @(@($codex, $copilot, $claude) | Where-Object { $_ -ne '-' })
    if ($null -eq $s.Version) {
        $status = 'UNVERSIONED'
    } elseif ($installed.Count -eq 0) {
        $status = 'NOT INSTALLED'
    } elseif (@($installed | Where-Object { $_ -ne $s.Version }).Count -gt 0) {
        $status = 'STALE'
    } else {
        $status = 'OK'
    }

    [pscustomobject]@{
        Plugin  = $s.Plugin
        Skill   = $s.Skill
        Repo    = if ($null -eq $s.Version) { '(none)' } else { $s.Version }
        Codex   = $codex
        Copilot = $copilot
        Claude  = $claude
        Status  = $status
    }
}

Write-Host ''
Write-Host 'Skill versions (repository vs installed)' -ForegroundColor Cyan
$skillRows | Format-Table Plugin, Skill, Repo, Codex, Copilot, Claude, Status -AutoSize

# Installed Codex skills that no longer exist in the repository.
$repoNames = @($repoSkills | ForEach-Object { $_.Skill })
$orphans = @()
if (Test-Path -LiteralPath $codexRoot -PathType Container) {
    foreach ($d in Get-ChildItem -LiteralPath $codexRoot -Directory) {
        if ($d.Name.StartsWith('.')) { continue }   # Codex system folders, not skills
        if ($repoNames -notcontains $d.Name) {
            # Kept on purpose: legacy powerbi copies installed for Codex from the upstream
            # skills-for-fabric source. Not part of the active repository workflow.
            $orphans += [pscustomobject]@{
                Plugin  = 'powerbi (legacy)'
                Skill   = $d.Name
                Codex   = Get-InstalledSkillVersion $d.FullName
            }
        }
    }
}
if ($orphans.Count -gt 0) {
    Write-Host 'Codex-only copies not in this repository (legacy powerbi, kept)' -ForegroundColor Yellow
    $orphans | Format-Table Plugin, Skill, Codex -AutoSize
}

# Plugin-level versions (what Claude Code uses to decide an update is needed).
$pluginRows = foreach ($pluginDir in Get-ChildItem -LiteralPath (Join-Path $repoRoot 'plugins') -Directory) {
    if (-not (Test-Path -LiteralPath (Join-Path $pluginDir.FullName '.claude-plugin') -PathType Container)) { continue }
    $manifest = Join-Path $pluginDir.FullName '.claude-plugin\plugin.json'
    $repoVer = '(no manifest)'
    if (Test-Path -LiteralPath $manifest -PathType Leaf) {
        $m = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
        if ($m.PSObject.Properties['version']) { $repoVer = $m.version } else { $repoVer = '(none)' }
    }
    $claudeVer = '-'
    $claudeSha = '-'
    if ($claudeEntries.ContainsKey($pluginDir.Name)) {
        $e = $claudeEntries[$pluginDir.Name]
        $claudeVer = $e.version
        if ($e.PSObject.Properties['gitCommitSha']) { $claudeSha = $e.gitCommitSha.Substring(0, [Math]::Min(7, $e.gitCommitSha.Length)) }
    }
    [pscustomobject]@{
        Plugin     = $pluginDir.Name
        RepoPlugin = $repoVer
        Claude     = $claudeVer
        ClaudeSha  = $claudeSha
    }
}
Write-Host 'Plugin versions (Claude Code registry)' -ForegroundColor Cyan
$pluginRows | Format-Table Plugin, RepoPlugin, Claude, ClaudeSha -AutoSize

$counts = $skillRows | Group-Object Status | ForEach-Object { "$($_.Name)=$($_.Count)" }
Write-Host ("Summary: {0} skills; {1}" -f $skillRows.Count, ($counts -join ', '))
