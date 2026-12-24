# Grounding delivery helpers. Dot-sourced by setup-team-plugins.ps1 and the test scripts.
# Defines functions only; it has no side effects. PowerShell 5.1 compatible.
#
# Source of truth: plugins/agent-grounding/assets/grounding-rules.md (+ shared-lessons.md when it
# has entries). Claude Code receives it through the plugin's SessionStart hook; Codex and Copilot
# receive it as an installer-owned marker block in the user-level instruction file.

$Script:GroundingBeginMarker = '<!-- BEGIN powerbi-agentic-plugins: grounding -->'
$Script:GroundingEndMarker = '<!-- END powerbi-agentic-plugins: grounding -->'
$Script:LegacyStartMarker = '<!-- powerbi-agentic-plugins:start -->'
$Script:LegacyEndMarker = '<!-- powerbi-agentic-plugins:end -->'

function ConvertTo-GroundingNormalizedText {
    param([AllowNull()][string]$Text)
    if ($null -eq $Text) { return '' }
    $lf = $Text -replace "`r`n", "`n" -replace "`r", "`n"
    return (($lf -replace '(?m)[ \t]+$', '')).Trim()
}

function Get-GroundingTextHash {
    param([Parameter(Mandatory)][string]$NormalizedText)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return (($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($NormalizedText)) | ForEach-Object { $_.ToString('x2') }) -join '') }
    finally { $sha.Dispose() }
}

# Normalized rules, followed by shared lessons when that file has at least one entry. Mirrors
# hooks/grounding-context.cjs, which prints the same text plus a trailing newline.
function Get-GroundingSourceText {
    param([Parameter(Mandatory)][string]$RepositoryPath)
    $assets = Join-Path $RepositoryPath 'plugins\agent-grounding\assets'
    $rulesPath = Join-Path $assets 'grounding-rules.md'
    if (-not (Test-Path -LiteralPath $rulesPath -PathType Leaf)) { throw "Grounding rules source not found: $rulesPath" }
    $text = ConvertTo-GroundingNormalizedText ([IO.File]::ReadAllText($rulesPath))
    if (-not $text) { throw "Grounding rules source is empty: $rulesPath" }
    $sharedPath = Join-Path $assets 'shared-lessons.md'
    if (Test-Path -LiteralPath $sharedPath -PathType Leaf) {
        $shared = ConvertTo-GroundingNormalizedText ([IO.File]::ReadAllText($sharedPath))
        if ($shared -match '(?m)^- \[\d{4}-\d{2}-\d{2}\]') { $text = $text + "`n`n" + $shared }
    }
    return $text
}

# Locates the managed block. State: None | Found | Malformed.
function Find-GroundingBlock {
    param([AllowNull()][string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return [PSCustomObject]@{ State = 'None' } }
    $begins = @([regex]::Matches($Text, [regex]::Escape($Script:GroundingBeginMarker)))
    $ends = @([regex]::Matches($Text, [regex]::Escape($Script:GroundingEndMarker)))
    if ($begins.Count -eq 0 -and $ends.Count -eq 0) { return [PSCustomObject]@{ State = 'None' } }
    if ($begins.Count -ne 1 -or $ends.Count -ne 1) {
        return [PSCustomObject]@{ State = 'Malformed'; Reason = "found $($begins.Count) BEGIN and $($ends.Count) END grounding marker(s); exactly one of each is required" }
    }
    if ($ends[0].Index -lt $begins[0].Index) { return [PSCustomObject]@{ State = 'Malformed'; Reason = 'END grounding marker comes before BEGIN' } }
    $contentStart = $begins[0].Index + $begins[0].Length
    return [PSCustomObject]@{
        State = 'Found'; Start = $begins[0].Index; End = $ends[0].Index + $ends[0].Length
        Content = (ConvertTo-GroundingNormalizedText $Text.Substring($contentStart, $ends[0].Index - $contentStart))
    }
}

function Read-GroundingManifest {
    param([string]$ManifestPath)
    if ($ManifestPath -and (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) {
        try { return (Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json) } catch { throw "Cannot parse manifest ${ManifestPath}: $_" }
    }
    return $null
}

# Adds or replaces one property on the harness manifest (creating the manifest when it does not exist).
function Set-GroundingManifestEntry {
    param([Parameter(Mandatory)][string]$ManifestPath, [Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)]$Value)
    $existing = Read-GroundingManifest -ManifestPath $ManifestPath
    $ordered = [ordered]@{}
    if ($existing) { foreach ($p in $existing.PSObject.Properties) { if ($p.Name -ne $Name) { $ordered[$p.Name] = $p.Value } } }
    else { $ordered['schema'] = 1; $ordered['owner'] = 'powerbi-agentic-plugins' }
    $ordered[$Name] = $Value
    $parent = Split-Path $ManifestPath -Parent
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    [IO.File]::WriteAllText($ManifestPath, (([PSCustomObject]$ordered) | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))
}

# Builds the `grounding` manifest object, keeping entries recorded for other harnesses.
function Get-GroundingManifestValue {
    param($Manifest, [string]$Harness, [string]$File, [string]$Backup, [string]$Hash)
    $key = $Harness.ToLowerInvariant()
    $entries = [ordered]@{}
    if ($Manifest -and $Manifest.PSObject.Properties['grounding']) {
        foreach ($p in $Manifest.grounding.PSObject.Properties) { $entries[$p.Name] = $p.Value }
    }
    $previousBackup = $null
    if ($entries.Contains($key)) { $previousBackup = $entries[$key].backup }
    $entries[$key] = [ordered]@{
        file = $File; backup = $(if ($Backup) { $Backup } else { $previousBackup }); sha256 = $Hash
        written_at = (Get-Date).ToUniversalTime().ToString('o')
    }
    return [PSCustomObject]$entries
}

# Writes or updates the grounding block in a user-level instruction file. Never touches content
# outside the markers. Throws before writing when markers are malformed. Returns a result object:
#   Status: Created | Updated | Unchanged | Conflict
function Install-GroundingBlock {
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [Parameter(Mandatory)][string]$Content,
        [Parameter(Mandatory)][string]$ManifestPath,
        [Parameter(Mandatory)][string]$BackupRoot,
        [Parameter(Mandatory)][string]$Harness,
        [switch]$Force
    )

    $normalized = ConvertTo-GroundingNormalizedText $Content
    $hash = Get-GroundingTextHash -NormalizedText $normalized
    $exists = Test-Path -LiteralPath $FilePath -PathType Leaf
    $text = if ($exists) { [IO.File]::ReadAllText($FilePath) } else { '' }
    $block = Find-GroundingBlock -Text $text
    if ($block.State -eq 'Malformed') { throw "$Harness instruction file has malformed grounding markers ($($block.Reason)); fix or remove them in $FilePath, then re-run. The file was not changed." }

    $manifest = Read-GroundingManifest -ManifestPath $ManifestPath
    $key = $Harness.ToLowerInvariant()
    $storedHash = $null
    if ($manifest -and $manifest.PSObject.Properties['grounding'] -and $manifest.grounding.PSObject.Properties[$key]) {
        $storedHash = [string]$manifest.grounding.$key.sha256
    }
    $result = [ordered]@{ Harness = $Harness; File = $FilePath; Backup = $null; Hash = $hash; Status = $null; Detail = $null }

    if ($block.State -eq 'Found') {
        $currentHash = Get-GroundingTextHash -NormalizedText $block.Content
        if ($currentHash -eq $hash) {
            $result.Status = 'Unchanged'
            if ($storedHash -ne $hash) {
                Set-GroundingManifestEntry -ManifestPath $ManifestPath -Name 'grounding' -Value (Get-GroundingManifestValue -Manifest $manifest -Harness $Harness -File $FilePath -Backup $null -Hash $hash)
            }
            return [PSCustomObject]$result
        }
        $ownedUnedited = ($storedHash -and $currentHash -eq $storedHash)
        if (-not $ownedUnedited -and -not $Force) {
            $result.Status = 'Conflict'
            $result.Detail = "The grounding block in $FilePath differs from what setup last wrote (edited by hand). The file was left unchanged; re-run with -Force to replace the block."
            return [PSCustomObject]$result
        }
    }

    # From here the file will change: back it up first (only when it exists).
    $eol = if ($text -match "`r`n") { "`r`n" } else { "`n" }
    if ($exists) {
        $dir = Join-Path $BackupRoot (Get-Date -Format 'yyyyMMdd-HHmmss')
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $result.Backup = Join-Path $dir ((Split-Path $FilePath -Leaf) + '.bak')
        Copy-Item -LiteralPath $FilePath -Destination $result.Backup -Force
    }
    $blockText = ($Script:GroundingBeginMarker + "`n" + $normalized + "`n" + $Script:GroundingEndMarker) -replace "`n", $eol
    if ($block.State -eq 'Found') {
        $newText = $text.Substring(0, $block.Start) + $blockText + $text.Substring($block.End)
        $result.Status = 'Updated'
    } else {
        if (-not $exists -or $text.Length -eq 0) { $newText = $blockText + $eol }
        else {
            $sep = if ($text.EndsWith("`n")) { $eol } else { $eol + $eol }
            $newText = $text + $sep + $blockText + $eol
        }
        $result.Status = 'Created'
    }
    $parent = Split-Path $FilePath -Parent
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    [IO.File]::WriteAllText($FilePath, $newText, (New-Object System.Text.UTF8Encoding($false)))
    Set-GroundingManifestEntry -ManifestPath $ManifestPath -Name 'grounding' -Value (Get-GroundingManifestValue -Manifest $manifest -Harness $Harness -File $FilePath -Backup $result.Backup -Hash $hash)
    return [PSCustomObject]$result
}

# Read-only parity check for a delivered block. Returns Status PASS | FAIL plus detail.
function Test-GroundingBlockParity {
    param([Parameter(Mandatory)][string]$FilePath, [Parameter(Mandatory)][string]$Content)
    if (-not (Test-Path -LiteralPath $FilePath -PathType Leaf)) { return [PSCustomObject]@{ Status = 'FAIL'; Detail = "instruction file not found: $FilePath" } }
    $block = Find-GroundingBlock -Text ([IO.File]::ReadAllText($FilePath))
    if ($block.State -eq 'None') { return [PSCustomObject]@{ Status = 'FAIL'; Detail = "grounding block missing in $FilePath" } }
    if ($block.State -eq 'Malformed') { return [PSCustomObject]@{ Status = 'FAIL'; Detail = "malformed grounding markers in ${FilePath}: $($block.Reason)" } }
    if ($block.Content -ne (ConvertTo-GroundingNormalizedText $Content)) { return [PSCustomObject]@{ Status = 'FAIL'; Detail = "grounding block differs from source in $FilePath" } }
    return [PSCustomObject]@{ Status = 'PASS'; Detail = $FilePath }
}

# Removes the legacy hand-copied `powerbi-agentic-plugins:start` ... `:end` block from a user
# CLAUDE.md. Removes only the text from the start marker through the end marker, after a backup
# stored next to the file. Returns Status: None | Removed | Malformed (file unchanged).
function Remove-LegacyClaudeMdBlock {
    param([Parameter(Mandatory)][string]$ClaudeMdPath)
    if (-not (Test-Path -LiteralPath $ClaudeMdPath -PathType Leaf)) { return [PSCustomObject]@{ Status = 'None'; File = $ClaudeMdPath } }
    $text = [IO.File]::ReadAllText($ClaudeMdPath)
    $starts = @([regex]::Matches($text, [regex]::Escape($Script:LegacyStartMarker)))
    $ends = @([regex]::Matches($text, [regex]::Escape($Script:LegacyEndMarker)))
    if ($starts.Count -eq 0 -and $ends.Count -eq 0) { return [PSCustomObject]@{ Status = 'None'; File = $ClaudeMdPath } }
    if ($starts.Count -ne 1 -or $ends.Count -ne 1 -or $ends[0].Index -lt $starts[0].Index) {
        return [PSCustomObject]@{
            Status = 'Malformed'; File = $ClaudeMdPath
            Detail = "found $($starts.Count) start and $($ends.Count) end legacy marker(s) in the wrong shape; left $ClaudeMdPath unchanged. Remove the powerbi-agentic-plugins:start/end block by hand if you no longer want it."
        }
    }
    $backup = "$ClaudeMdPath.before-legacy-block-removal-$(Get-Date -Format 'yyyyMMdd-HHmmss').bak"
    Copy-Item -LiteralPath $ClaudeMdPath -Destination $backup -Force
    $newText = $text.Substring(0, $starts[0].Index) + $text.Substring($ends[0].Index + $ends[0].Length)
    [IO.File]::WriteAllText($ClaudeMdPath, $newText, (New-Object System.Text.UTF8Encoding($false)))
    return [PSCustomObject]@{ Status = 'Removed'; File = $ClaudeMdPath; Backup = $backup }
}

function Get-CodexInstructionPath {
    $root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
    return (Join-Path $root 'AGENTS.md')
}

function Get-CopilotHomePath {
    if ($env:COPILOT_HOME) { return $env:COPILOT_HOME }
    return (Join-Path $env:USERPROFILE '.copilot')
}

function Get-CopilotInstructionPath {
    return (Join-Path (Get-CopilotHomePath) 'copilot-instructions.md')
}
