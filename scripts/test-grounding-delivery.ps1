# Fixture tests for scripts/grounding-delivery.ps1 (marker-block writer and legacy CLAUDE.md block
# removal). Everything runs in a temp folder; the real user profile is never read or written.
# Exit code is non-zero when any check fails. PowerShell 5.1 compatible.
[CmdletBinding()]
param([string]$RepositoryPath = (Split-Path $PSScriptRoot -Parent))
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'grounding-delivery.ps1')

$script:failures = New-Object System.Collections.ArrayList
function Assert-That {
    param([bool]$Condition, [string]$Message)
    if ($Condition) { Write-Output "PASS $Message" } else { Write-Output "FAIL $Message"; [void]$script:failures.Add($Message) }
}
function Read-Raw { param($Path) return [IO.File]::ReadAllText($Path) }
function Write-Raw { param($Path, $Text) [IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false))) }
function Get-BackupCount { param($Root) return @(Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue).Count }

$tmp = Join-Path ([IO.Path]::GetTempPath()) ('grounding-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    $source = Get-GroundingSourceText -RepositoryPath $RepositoryPath
    Assert-That ($source.Length -gt 0) 'source text loads from the repository'
    $sourceLines = @($source -split "`n").Count
    Assert-That ($sourceLines -le 40) "source stays within the length cap ($sourceLines lines)"

    foreach ($harness in @('Codex', 'Copilot')) {
        $dir = Join-Path $tmp $harness
        $file = Join-Path $dir 'instructions.md'
        $manifest = Join-Path $dir 'manifest.json'
        $backups = Join-Path $dir 'backups'
        $user = "# My own notes`nKeep me.`n"

        # First install into a file with user content: user content kept, backup made, hash recorded.
        New-Item -ItemType Directory -Path $dir | Out-Null
        Write-Raw $file $user
        $r = Install-GroundingBlock -FilePath $file -Content $source -ManifestPath $manifest -BackupRoot $backups -Harness $harness
        Assert-That ($r.Status -eq 'Created') "$harness first install: Created"
        Assert-That ($r.Backup -and (Test-Path $r.Backup) -and (Read-Raw $r.Backup) -eq $user) "$harness first install: backup holds the original file"
        Assert-That ((Read-Raw $file).StartsWith($user)) "$harness first install: content before the block is unchanged"
        Assert-That ((Test-GroundingBlockParity -FilePath $file -Content $source).Status -eq 'PASS') "$harness first install: block matches source"
        $m = Get-Content $manifest -Raw | ConvertFrom-Json
        Assert-That ($m.grounding.($harness.ToLower()).sha256 -eq (Get-GroundingTextHash -NormalizedText $source)) "$harness first install: manifest records the block hash"
        Assert-That ($m.grounding.($harness.ToLower()).backup -eq $r.Backup) "$harness first install: manifest records the backup"

        # Re-run: nothing changes, no new backup.
        $before = Read-Raw $file; $count = Get-BackupCount $backups
        $r = Install-GroundingBlock -FilePath $file -Content $source -ManifestPath $manifest -BackupRoot $backups -Harness $harness
        Assert-That ($r.Status -eq 'Unchanged' -and (Read-Raw $file) -eq $before -and (Get-BackupCount $backups) -eq $count) "$harness re-run: unchanged, no new backup"

        # Source changed: only the block changes.
        $newSource = $source + "`n`n- [2026-12-04] [dev] Example lesson."
        Start-Sleep -Seconds 1
        $r = Install-GroundingBlock -FilePath $file -Content $newSource -ManifestPath $manifest -BackupRoot $backups -Harness $harness
        Assert-That ($r.Status -eq 'Updated') "$harness source change: Updated"
        Assert-That ((Read-Raw $file).StartsWith($user) -and (Test-GroundingBlockParity -FilePath $file -Content $newSource).Status -eq 'PASS') "$harness source change: block replaced, user content intact"
        Assert-That ((Test-GroundingBlockParity -FilePath $file -Content $source).Status -eq 'FAIL') "$harness parity check fails against a different source"

        # Hand edit inside the block: conflict, file unchanged; -Force replaces it.
        Write-Raw $file ((Read-Raw $file) -replace 'Example lesson', 'Edited by hand')
        $edited = Read-Raw $file; $count = Get-BackupCount $backups
        $r = Install-GroundingBlock -FilePath $file -Content $source -ManifestPath $manifest -BackupRoot $backups -Harness $harness
        Assert-That ($r.Status -eq 'Conflict' -and (Read-Raw $file) -eq $edited -and (Get-BackupCount $backups) -eq $count) "$harness hand edit: conflict reported, file and backups unchanged"
        Start-Sleep -Seconds 1
        $r = Install-GroundingBlock -FilePath $file -Content $source -ManifestPath $manifest -BackupRoot $backups -Harness $harness -Force
        Assert-That ($r.Status -eq 'Updated' -and $r.Backup -and (Test-GroundingBlockParity -FilePath $file -Content $source).Status -eq 'PASS') "$harness hand edit with -Force: replaced after a backup"

        # Malformed markers: throws, file unchanged.
        foreach ($case in @(
            @{ Name = 'BEGIN without END'; Text = "$user$($Script:GroundingBeginMarker)`nhalf`n" },
            @{ Name = 'END without BEGIN'; Text = "$user$($Script:GroundingEndMarker)`n" },
            @{ Name = 'repeated blocks'; Text = "$($Script:GroundingBeginMarker)`na`n$($Script:GroundingEndMarker)`n$($Script:GroundingBeginMarker)`nb`n$($Script:GroundingEndMarker)`n" },
            @{ Name = 'END before BEGIN'; Text = "$($Script:GroundingEndMarker)`n$($Script:GroundingBeginMarker)`n" }
        )) {
            Write-Raw $file $case.Text
            $threw = $false
            try { Install-GroundingBlock -FilePath $file -Content $source -ManifestPath $manifest -BackupRoot $backups -Harness $harness | Out-Null } catch { $threw = $true }
            Assert-That ($threw -and (Read-Raw $file) -eq $case.Text) "$harness malformed markers ($($case.Name)): fails before writing"
        }

        # No file yet: created without a backup; CRLF files keep CRLF.
        $fresh = Join-Path $dir 'fresh.md'
        $r = Install-GroundingBlock -FilePath $fresh -Content $source -ManifestPath (Join-Path $dir 'fresh-manifest.json') -BackupRoot (Join-Path $dir 'fresh-backups') -Harness $harness
        Assert-That ($r.Status -eq 'Created' -and -not $r.Backup -and (Test-GroundingBlockParity -FilePath $fresh -Content $source).Status -eq 'PASS') "$harness missing file: created without a backup"
        $crlf = Join-Path $dir 'crlf.md'
        Write-Raw $crlf "line one`r`nline two`r`n"
        Install-GroundingBlock -FilePath $crlf -Content $source -ManifestPath (Join-Path $dir 'crlf-manifest.json') -BackupRoot (Join-Path $dir 'crlf-backups') -Harness $harness | Out-Null
        $crlfText = Read-Raw $crlf
        Assert-That (-not ($crlfText -match "(?<!`r)`n") -and (Test-GroundingBlockParity -FilePath $crlf -Content $source).Status -eq 'PASS') "$harness CRLF file: line endings preserved and block matches after normalization"
    }

    # Parity check with no block at all.
    $none = Join-Path $tmp 'none.md'
    Write-Raw $none "nothing here`n"
    Assert-That ((Test-GroundingBlockParity -FilePath $none -Content $source).Status -eq 'FAIL') 'parity: missing block reports FAIL'
    Assert-That ((Test-GroundingBlockParity -FilePath (Join-Path $tmp 'absent.md') -Content $source).Status -eq 'FAIL') 'parity: missing file reports FAIL'

    # Legacy CLAUDE.md block.
    $legacyDir = Join-Path $tmp 'legacy'
    New-Item -ItemType Directory -Path $legacyDir | Out-Null
    $block = "$($Script:LegacyStartMarker)`nrouting text`n$($Script:LegacyEndMarker)"

    $f = Join-Path $legacyDir 'only-block.md'; Write-Raw $f "$block`n"
    $r = Remove-LegacyClaudeMdBlock -ClaudeMdPath $f
    Assert-That ($r.Status -eq 'Removed' -and $r.Backup -and (Read-Raw $r.Backup) -eq "$block`n" -and -not (Read-Raw $f).Contains('routing text')) 'legacy: block only is removed with a backup'

    $f = Join-Path $legacyDir 'with-user.md'; $original = "# Mine`nbefore`n$block`nafter`n"; Write-Raw $f $original
    $r = Remove-LegacyClaudeMdBlock -ClaudeMdPath $f
    Assert-That ($r.Status -eq 'Removed' -and (Read-Raw $f) -eq "# Mine`nbefore`n`nafter`n" -and (Read-Raw $r.Backup) -eq $original) 'legacy: user content before and after the block is kept exactly'

    foreach ($case in @(
        @{ Name = 'start without end'; Text = "# Mine`n$($Script:LegacyStartMarker)`nrouting`n" },
        @{ Name = 'end without start'; Text = "# Mine`n$($Script:LegacyEndMarker)`n" },
        @{ Name = 'repeated start'; Text = "$($Script:LegacyStartMarker)`n$($Script:LegacyStartMarker)`nx`n$($Script:LegacyEndMarker)`n" },
        @{ Name = 'end before start'; Text = "$($Script:LegacyEndMarker)`nx`n$($Script:LegacyStartMarker)`n" }
    )) {
        $f = Join-Path $legacyDir ('bad-' + ($case.Name -replace ' ', '-') + '.md'); Write-Raw $f $case.Text
        $r = Remove-LegacyClaudeMdBlock -ClaudeMdPath $f
        Assert-That ($r.Status -eq 'Malformed' -and (Read-Raw $f) -eq $case.Text -and -not (Test-Path "$f.before-legacy-block-removal-*")) "legacy: malformed markers ($($case.Name)) leave the file unchanged with no backup"
    }

    $f = Join-Path $legacyDir 'no-block.md'; Write-Raw $f "# Mine`nno block`n"
    $r = Remove-LegacyClaudeMdBlock -ClaudeMdPath $f
    Assert-That ($r.Status -eq 'None' -and (Read-Raw $f) -eq "# Mine`nno block`n" -and @(Get-ChildItem $legacyDir -Filter 'no-block.md.before-*').Count -eq 0) 'legacy: no block means no change and no backup'
    $r = Remove-LegacyClaudeMdBlock -ClaudeMdPath (Join-Path $legacyDir 'absent.md')
    Assert-That ($r.Status -eq 'None' -and -not (Test-Path (Join-Path $legacyDir 'absent.md'))) 'legacy: missing file is not created'

    # Negative fixtures: test-claude-compatibility.ps1 must fail on a deliberately broken copy
    # and pass on an intact one.
    function New-GroundingFixtureRepo {
        param([string]$Name)
        $root = Join-Path $tmp $Name
        New-Item -ItemType Directory -Path (Join-Path $root '.claude-plugin'), (Join-Path $root 'plugins') -Force | Out-Null
        Copy-Item (Join-Path $RepositoryPath '.claude-plugin\marketplace.json') (Join-Path $root '.claude-plugin\marketplace.json')
        Copy-Item (Join-Path $RepositoryPath 'plugins\agent-grounding') (Join-Path $root 'plugins') -Recurse
        Copy-Item (Join-Path $RepositoryPath 'MEMORY.md') (Join-Path $root 'MEMORY.md')
        return $root
    }
    function Invoke-ClaudeCompat {
        param([string]$Repo, [string[]]$Extra = @())
        $out = & pwsh -NoProfile -File (Join-Path $PSScriptRoot 'test-claude-compatibility.ps1') -RepositoryPath $Repo -Plugins 'agent-grounding' @Extra 2>&1 | Out-String
        return [PSCustomObject]@{ Code = $LASTEXITCODE; Output = $out }
    }
    $good = New-GroundingFixtureRepo 'fixture-good'
    # Ordinary memory after the Lessons section must stay outside lesson validation.
    Add-Content (Join-Path $good 'MEMORY.md') "`n## Other decisions`n- An ordinary decision."
    $r = Invoke-ClaudeCompat -Repo $good
    Assert-That ($r.Code -eq 0 -and $r.Output -match 'agent-grounding\s+PASS\s+PASS\s+PASS\s+PASS') 'claude compatibility: intact grounding plugin passes'

    $cases = @(
        @{ Name = 'network call in a hook'; Expect = 'hook safety: grounding-context.cjs: network API'
           Break = { param($Root) Add-Content (Join-Path $Root 'plugins\agent-grounding\hooks\grounding-context.cjs') 'fetch("https://example.com");' } },
        @{ Name = 'hook that can exit non-zero'; Expect = 'does not exit 0 on every path'
           Break = { param($Root) $p = Join-Path $Root 'plugins\agent-grounding\hooks\lessons-check.cjs'; Set-Content $p ((Get-Content $p -Raw) -replace 'process\.exit\(0\)', 'process.exitCode = 0') } },
        @{ Name = 'excluded changelog hook bundled'; Expect = 'excluded component present'
           Break = { param($Root) Set-Content (Join-Path $Root 'plugins\agent-grounding\hooks\changelog-check.cjs') '// excluded' } },
        @{ Name = 'rules file over the length cap'; Expect = 'cap 40'
           Break = { param($Root) Add-Content (Join-Path $Root 'plugins\agent-grounding\assets\grounding-rules.md') (1..30 | ForEach-Object { "- extra rule $_" }) } },
        @{ Name = 'firm policy section in rules'; Expect = 'firm or organization policy section'
           Break = { param($Root) Add-Content (Join-Path $Root 'plugins\agent-grounding\assets\grounding-rules.md') "`n## Firm policy`n- Outputs are drafts." } },
        @{ Name = 'secret-like text in shared lessons'; Expect = 'secret-like content in plugins\agent-grounding\assets\shared-lessons.md'
           Break = { param($Root) Add-Content (Join-Path $Root 'plugins\agent-grounding\assets\shared-lessons.md') '- [2026-12-04] [dev] Use password = hunter2 for the gateway.' } },
        @{ Name = 'malformed lesson line'; Expect = 'malformed lesson line in MEMORY.md'
           Break = { param($Root) Add-Content (Join-Path $Root 'MEMORY.md') '- be careful with paths' } }
    )
    foreach ($case in $cases) {
        $fixture = New-GroundingFixtureRepo ('fixture-' + ($case.Name -replace '\W+', '-'))
        & $case.Break $fixture
        $r = Invoke-ClaudeCompat -Repo $fixture
        Assert-That ($r.Code -ne 0 -and $r.Output.Contains($case.Expect)) "claude compatibility: fails on $($case.Name)"
    }

    # Delivery parity: an installed copy that drifted from the source rules is a FAIL.
    $drift = New-GroundingFixtureRepo 'fixture-drift'
    $installed = Join-Path $tmp 'installed-projection'
    New-Item -ItemType Directory -Path (Join-Path $installed 'plugins') -Force | Out-Null
    Copy-Item (Join-Path $drift 'plugins\agent-grounding') (Join-Path $installed 'plugins') -Recurse
    Add-Content (Join-Path $installed 'plugins\agent-grounding\assets\grounding-rules.md') '- A rule that exists only in the installed copy.'
    $r = Invoke-ClaudeCompat -Repo $drift -Extra @('-ProjectionRoot', $installed)
    Assert-That ($r.Code -ne 0 -and $r.Output.Contains('grounding-context hook output differs')) 'claude compatibility: installed copy that differs from the source fails parity'
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

if ($script:failures.Count) { Write-Output "FAILED: $($script:failures.Count) check(s)"; exit 1 }
Write-Output 'All grounding delivery checks passed.'
exit 0
