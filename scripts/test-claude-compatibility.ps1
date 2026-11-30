# Read-only Claude Code compatibility check for the plugins in this repository (FIN-2180).
#
#   -Mode Projected (default)  Check skills in the repo and the agents / MCP definitions as the
#                              Claude install would write them (generated in a temp folder).
#   -Mode Source               Check the shared files exactly as committed. Used for the baseline;
#                              expected to report FAIL until projected.
#   -ProjectionRoot <path>     Check an installer-made Claude marketplace tree instead.
#   -Live                      Also run `claude plugin validate` against each checked plugin.
#                              Without it the live status is NOT VERIFIED.
#
# Nothing in the working tree is modified. Exit code is non-zero when any FAIL is reported.
[CmdletBinding()]
param(
    [string]$RepositoryPath = (Split-Path $PSScriptRoot -Parent),
    [ValidateSet('Projected', 'Source')][string]$Mode = 'Projected',
    [string]$ProjectionRoot,
    [switch]$Live,
    [string[]]$Plugins = @('powerbi', 'fabric', 'devops', 'spec-lifecycle')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'claude-projection.ps1')

$results = [ordered]@{}
foreach ($plugin in $Plugins) {
    $results[$plugin] = [PSCustomObject]@{ Plugin = $plugin; Skills = 'PASS'; Agents = 'PASS'; Mcp = 'PASS'; Live = 'NOT VERIFIED'; Findings = (New-Object System.Collections.ArrayList) }
}
function Add-Finding {
    param($Plugin, [ValidateSet('Skills', 'Agents', 'Mcp', 'Live')][string]$Area, [string]$Message)
    $results[$Plugin].$Area = 'FAIL'
    [void]$results[$Plugin].Findings.Add("[$Area] $Message")
}

# --- Where the files under test live -------------------------------------------------------
$tempRoot = $null
$pluginRoot = Join-Path $RepositoryPath 'plugins'
$agentRoot = $pluginRoot
try {
    if ($ProjectionRoot) {
        $agentRoot = Join-Path $ProjectionRoot 'plugins'
    } elseif ($Mode -eq 'Projected') {
        $tempRoot = Join-Path ([IO.Path]::GetTempPath()) ('claude-compat-' + [guid]::NewGuid().ToString('N'))
        New-ClaudeProjection -RepositoryPath $RepositoryPath -Plugins $Plugins -Destination $tempRoot -MarketplaceName 'claude-compat-check' | Out-Null
        $agentRoot = Join-Path $tempRoot 'plugins'
    }

    foreach ($plugin in $Plugins) {
        # --- Skills (always read from the repository) --------------------------------------
        $skillsDir = Join-Path $pluginRoot "$plugin\skills"
        foreach ($dir in @(Get-ChildItem $skillsDir -Directory -ErrorAction SilentlyContinue)) {
            $file = Join-Path $dir.FullName 'SKILL.md'
            if (-not (Test-Path -LiteralPath $file)) { Add-Finding $plugin Skills "$($dir.Name): SKILL.md is missing"; continue }
            $raw = [IO.File]::ReadAllText($file)
            $fm = [regex]::Match($raw, '(?s)\A---\r?\n(?<fm>.*?)\r?\n---')
            if (-not $fm.Success) { Add-Finding $plugin Skills "$($dir.Name): no YAML frontmatter"; continue }
            $name = [regex]::Match($fm.Groups['fm'].Value, '(?m)^name:\s*(?<v>.+?)\s*$')
            $desc = [regex]::Match($fm.Groups['fm'].Value, '(?m)^description:\s*(?<v>.*)$')
            if (-not $name.Success) { Add-Finding $plugin Skills "$($dir.Name): missing name" }
            elseif ($name.Groups['v'].Value.Trim('"', "'") -ne $dir.Name) { Add-Finding $plugin Skills "$($dir.Name): name '$($name.Groups['v'].Value)' does not match directory" }
            if (-not $desc.Success) { Add-Finding $plugin Skills "$($dir.Name): missing description" }
            elseif ([string]::IsNullOrWhiteSpace($desc.Groups['v'].Value.Trim('>', '|', '-', '+', ' ')) -and $fm.Groups['fm'].Value -notmatch '(?m)^description:\s*[>|][+-]?\s*\r?\n\s+\S') { Add-Finding $plugin Skills "$($dir.Name): empty description" }
        }

        # --- Agents ------------------------------------------------------------------------
        $agentsDir = Join-Path $agentRoot "$plugin\agents"
        foreach ($file in @(Get-ChildItem $agentsDir -File -Filter '*.md' -ErrorAction SilentlyContinue)) {
            $agent = Read-ClaudeAgentFile -Path $file.FullName
            $label = $file.Name
            $block = @{}; foreach ($b in $agent.Blocks) { $block[$b.Key] = $b }
            if (-not $block.ContainsKey('name') -or [string]::IsNullOrWhiteSpace(($block['name'].Rest))) { Add-Finding $plugin Agents "${label}: missing name" }
            if (-not $block.ContainsKey('description')) { Add-Finding $plugin Agents "${label}: missing description" }
            $model = if ($block.ContainsKey('model')) { $block['model'].Rest.Trim().Trim('"', "'") } else { '' }
            if ($model -and -not (Test-ClaudeModelValue $model)) { Add-Finding $plugin Agents "${label}: model '$model' is not a Claude model value" }
            if ($Script:ClaudePinnedModelPlugins -contains $plugin -and $model -ne $Script:ClaudeAgentModel) { Add-Finding $plugin Agents "${label}: model is '$model', expected '$($Script:ClaudeAgentModel)'" }
            if ($block.ContainsKey('tools')) {
                $bad = @(Get-ClaudeAgentToolList -Block $block['tools'] | Where-Object { -not (Test-ClaudeToolName $_) })
                if ($bad.Count) { Add-Finding $plugin Agents "${label}: tools not resolvable in Claude Code: $($bad -join ', ')" }
            }
        }

        # --- MCP ---------------------------------------------------------------------------
        $mcpFile = Join-Path $agentRoot "$plugin\.mcp.json"
        if (Test-Path -LiteralPath $mcpFile) {
            $servers = (Get-Content $mcpFile -Raw | ConvertFrom-Json).mcpServers
            foreach ($server in $servers.PSObject.Properties) {
                $def = $server.Value; $label = $server.Name
                if ([string]$def.type -eq 'local') { Add-Finding $plugin Mcp "${label}: type 'local' is not valid (use stdio)" }
                foreach ($key in @('http_headers', 'http_headers_helper', 'tools')) {
                    if ($def.PSObject.Properties[$key]) { Add-Finding $plugin Mcp "${label}: key '$key' is not valid in Claude Code" }
                }
                if ([string]$def.command -match '^(?i)npx(\.cmd)?$') { Add-Finding $plugin Mcp "${label}: bare '$($def.command)' does not start reliably on native Windows (wrap with cmd /c)" }
                $secretKeys = @('headers', 'env') | Where-Object { $def.PSObject.Properties[$_] }
                foreach ($group in $secretKeys) {
                    foreach ($entry in $def.$group.PSObject.Properties) {
                        $value = [string]$entry.Value
                        if (($entry.Name -match '(?i)authorization|token|secret|password|api.?key' -and $value -and $value -notmatch '^\$\{') -or $value -match '(?i)bearer\s+[A-Za-z0-9._\-]{20,}') {
                            Add-Finding $plugin Mcp "${label}: $group '$($entry.Name)' contains a literal credential"
                        }
                    }
                }
            }
        }

        # --- Live (opt-in) -----------------------------------------------------------------
        if ($Live) {
            $liveTarget = Join-Path $agentRoot $plugin
            $output = & claude plugin validate $liveTarget 2>&1 | Out-String
            if ($LASTEXITCODE -eq 0) { $results[$plugin].Live = 'PASS' }
            else { Add-Finding $plugin Live (($output -split "`r?`n" | Where-Object { $_ -match '✘|❯' } | Select-Object -First 4) -join ' | ') }
        }
    }
} finally {
    if ($tempRoot -and (Test-Path -LiteralPath $tempRoot)) { Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue }
}

Write-Output "Claude compatibility check (mode: $(if ($ProjectionRoot) { "ProjectionRoot $ProjectionRoot" } else { $Mode }); live: $(if ($Live) { 'run' } else { 'not run' }))"
$results.Values | Select-Object Plugin, Skills, Agents, Mcp, Live | Format-Table -AutoSize | Out-String | Write-Output
$failed = $false
foreach ($r in $results.Values) {
    foreach ($finding in $r.Findings) { Write-Output "FAIL $($r.Plugin) $finding"; $failed = $true }
}
if ($failed) { exit 1 }
Write-Output 'No FAIL findings.'
exit 0
