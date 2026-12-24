# Read-only check that the grounding rules reached each harness and match the source.
#
#   Codex    $CODEX_HOME\AGENTS.md (default ~\.codex)           managed block equals the source
#   Copilot  $COPILOT_HOME\copilot-instructions.md (~\.copilot) managed block equals the source
#   Claude   installed agent-grounding plugin                   grounding-context hook output equals the source
#
# Each harness reports PASS, FAIL or NOT VERIFIED (a check that could not run is never PASS and is
# never skipped silently). Nothing is modified. Exit code is non-zero when any harness is FAIL.
# Pass the root parameters to check a disposable profile instead of the real one.
[CmdletBinding()]
param(
    [string]$RepositoryPath = (Split-Path $PSScriptRoot -Parent),
    [string]$CodexRoot,
    [string]$CopilotRoot,
    [string]$ClaudeRoot,
    [string[]]$Harness = @('Codex', 'Copilot', 'Claude')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'grounding-delivery.ps1')

if (-not $CodexRoot) { $CodexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' } }
if (-not $CopilotRoot) { $CopilotRoot = Get-CopilotHomePath }
if (-not $ClaudeRoot) { $ClaudeRoot = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $env:USERPROFILE '.claude' } }

$source = Get-GroundingSourceText -RepositoryPath $RepositoryPath
$results = New-Object System.Collections.ArrayList
function Add-Result { param($Name, $Status, $Detail) [void]$results.Add([PSCustomObject]@{ Harness = $Name; Status = $Status; Detail = $Detail }) }

foreach ($name in $Harness) {
    switch ($name) {
        { $_ -in 'Codex', 'Copilot' } {
            $root = if ($name -eq 'Codex') { $CodexRoot } else { $CopilotRoot }
            $file = Join-Path $root $(if ($name -eq 'Codex') { 'AGENTS.md' } else { 'copilot-instructions.md' })
            if (-not (Test-Path -LiteralPath $root -PathType Container)) { Add-Result $name 'NOT VERIFIED' "$name profile folder not found: $root"; break }
            $check = Test-GroundingBlockParity -FilePath $file -Content $source
            Add-Result $name $check.Status $check.Detail
        }
        'Claude' {
            $plugin = Join-Path $ClaudeRoot 'powerbi-agentic-plugins\marketplace\plugins\agent-grounding'
            if (-not (Test-Path -LiteralPath $plugin -PathType Container)) { Add-Result $name 'NOT VERIFIED' "agent-grounding is not installed under $ClaudeRoot"; break }
            $node = Get-Command node -ErrorAction SilentlyContinue
            if (-not $node) { Add-Result $name 'NOT VERIFIED' 'node was not found, so the hook could not be run'; break }
            $hookOutput = & $node.Source (Join-Path $plugin 'hooks\grounding-context.cjs') 2>&1 | Out-String
            if ((ConvertTo-GroundingNormalizedText $hookOutput) -eq $source) { Add-Result $name 'PASS' "hook output matches source ($plugin)" }
            else { Add-Result $name 'FAIL' "grounding-context hook output differs from the source ($plugin)" }
        }
        default { Add-Result $name 'NOT VERIFIED' "unknown harness '$name'" }
    }
}

$results | Format-Table -AutoSize | Out-String | Write-Output
foreach ($r in $results) { Write-Output "$($r.Status) $($r.Harness): $($r.Detail)" }
Write-Output 'Live harness checks (sessions that load the rules) are not run by this script: NOT VERIFIED.'
if (@($results | Where-Object { $_.Status -eq 'FAIL' }).Count) { exit 1 }
exit 0
