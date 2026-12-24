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
    [string[]]$Plugins = @('powerbi', 'fabric', 'devops', 'spec-lifecycle', 'agent-grounding')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'claude-projection.ps1')
. (Join-Path $PSScriptRoot 'grounding-delivery.ps1')

$results = [ordered]@{}
foreach ($plugin in $Plugins) {
    $results[$plugin] = [PSCustomObject]@{ Plugin = $plugin; Skills = 'PASS'; Agents = 'PASS'; Mcp = 'PASS'; Grounding = $(if ($plugin -eq 'agent-grounding') { 'PASS' } else { 'n/a' }); Live = 'NOT VERIFIED'; Findings = (New-Object System.Collections.ArrayList) }
}
function Add-Finding {
    param($Plugin, [ValidateSet('Skills', 'Agents', 'Mcp', 'Grounding', 'Live')][string]$Area, [string]$Message)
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

        # --- Grounding delivery (agent-grounding only) -------------------------------------
        if ($plugin -eq 'agent-grounding') {
            $groundingRoot = Join-Path $agentRoot $plugin
            $hooksDir = Join-Path $groundingRoot 'hooks'

            # Hooks parse, and exactly the two documented SessionStart hooks exist.
            $hooksFile = Join-Path $hooksDir 'hooks.json'
            $hookScripts = @()
            if (-not (Test-Path -LiteralPath $hooksFile)) { Add-Finding $plugin Grounding 'hooks/hooks.json is missing' }
            else {
                try {
                    $hooksJson = Get-Content $hooksFile -Raw | ConvertFrom-Json
                    $events = @($hooksJson.hooks.PSObject.Properties.Name)
                    if (@($events | Where-Object { $_ -ne 'SessionStart' }).Count) { Add-Finding $plugin Grounding "hooks.json declares events other than SessionStart: $($events -join ', ')" }
                    $commands = @($hooksJson.hooks.SessionStart | ForEach-Object { $_.hooks } | ForEach-Object { $_ })
                    if ($commands.Count -ne 2) { Add-Finding $plugin Grounding "hooks.json must declare exactly two SessionStart hooks (found $($commands.Count))" }
                    foreach ($expectedScript in @('grounding-context.cjs', 'lessons-check.cjs')) {
                        if (-not @($commands | Where-Object { [string]$_.command -like "*$expectedScript*" }).Count) { Add-Finding $plugin Grounding "hooks.json has no hook running $expectedScript" }
                        if (-not (Test-Path -LiteralPath (Join-Path $hooksDir $expectedScript))) { Add-Finding $plugin Grounding "hook script missing: hooks/$expectedScript" }
                    }
                    foreach ($command in $commands) {
                        if (-not $command.timeout) { Add-Finding $plugin Grounding "hook has no timeout: $($command.command)" }
                    }
                } catch { Add-Finding $plugin Grounding "hooks/hooks.json does not parse: $_" }
            }

            # Hooks stay offline and non-blocking: no network API calls (comments are ignored).
            foreach ($finding in @(Get-HookNetworkFindings -HooksDirectory $hooksDir)) { Add-Finding $plugin Grounding "hook safety: $finding" }
            foreach ($script in @(Get-ChildItem -LiteralPath $hooksDir -File -Filter '*.cjs' -ErrorAction SilentlyContinue)) {
                if ([IO.File]::ReadAllText($script.FullName) -notmatch 'process\.exit\(0\)') { Add-Finding $plugin Grounding "hook safety: $($script.Name) does not exit 0 on every path" }
            }

            # Excluded third-party or network pieces must not be bundled.
            foreach ($forbidden in @(Get-ChildItem -LiteralPath $groundingRoot -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '(?i)changelog|^es\.exe$|claude-hud' })) {
                Add-Finding $plugin Grounding "excluded component present: $($forbidden.FullName.Substring($groundingRoot.Length + 1))"
            }

            # Delivery parity: the grounding hook prints the source (rules, then shared lessons when present).
            $expectedText = $null
            try { $expectedText = Get-GroundingSourceText -RepositoryPath $RepositoryPath } catch { Add-Finding $plugin Grounding "$_" }
            $node = Get-Command node -ErrorAction SilentlyContinue
            if ($expectedText -and -not $node) { $results[$plugin].Grounding = 'NOT VERIFIED' }
            elseif ($expectedText) {
                $hookOutput = (& $node.Source (Join-Path $hooksDir 'grounding-context.cjs') 2>&1 | Out-String)
                if ((ConvertTo-GroundingNormalizedText $hookOutput) -ne $expectedText) { Add-Finding $plugin Grounding 'grounding-context hook output differs from assets/grounding-rules.md (+ shared-lessons.md)' }
            }

            # Content: length cap, scope, lesson line format, no secret-like text.
            $rulesFile = Join-Path $RepositoryPath 'plugins\agent-grounding\assets\grounding-rules.md'
            if (Test-Path -LiteralPath $rulesFile) {
                $rulesText = [IO.File]::ReadAllText($rulesFile)
                $lineCount = @($rulesText -split "`r?`n" | Where-Object { $_ -ne '' }).Count
                if ($lineCount -gt 40) { Add-Finding $plugin Grounding "grounding-rules.md has $lineCount lines (cap 40)" }
                if ($rulesText -match '(?im)^#+\s.*\b(firm|organi[sz]ation)\b.*\bpolic') { Add-Finding $plugin Grounding 'grounding-rules.md contains a firm or organization policy section' }
                foreach ($tool in @('powerbi-modeling-mcp', 'fabriciq', 'powerbi-report-author', 'powerbi-desktop', 'dax-test-framework')) {
                    if ($rulesText -notmatch [regex]::Escape($tool)) { Add-Finding $plugin Grounding "grounding-rules.md does not name $tool" }
                }
                if ($rulesText -notmatch '(?i)claude-5min-workout' -or -not (Test-Path -LiteralPath (Join-Path $RepositoryPath 'plugins\agent-grounding\NOTICE'))) { Add-Finding $plugin Grounding 'attribution or MIT NOTICE is missing' }
            } else { Add-Finding $plugin Grounding 'assets/grounding-rules.md is missing' }

            $lessonFiles = @(
                (Join-Path $RepositoryPath 'plugins\agent-grounding\assets\shared-lessons.md'),
                (Join-Path $RepositoryPath 'plugins\agent-grounding\assets\memory-lessons.template.md'),
                (Join-Path $RepositoryPath 'MEMORY.md')
            )
            $lessonPattern = '^- \[\d{4}-\d{2}-\d{2}\] \[(dev|model|dax|pbir|report|fabric|devops|other)\] \S.*?( \(promoted \d{4}-\d{2}-\d{2}\))?$'
            $secretPatterns = @(
                '(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?key|token|bearer|connection[_-]?string)\b\s*[:=]\s*\S+',
                'AKIA[0-9A-Z]{16}', '-----BEGIN [A-Z ]*PRIVATE KEY-----', 'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.',
                '(?i)https?://\S*[?&](sig|token|key|code)=', '(?i)\b(client|tenant)[_ -]?secret\b'
            )
            $contentFiles = @($lessonFiles) + @(Join-Path $RepositoryPath 'plugins\agent-grounding\skills\prune-lessons\SKILL.md')
            foreach ($file in $contentFiles) {
                if (-not (Test-Path -LiteralPath $file)) { if ($file -notlike '*MEMORY.md') { Add-Finding $plugin Grounding "missing: $file" }; continue }
                $name = $file.Substring($RepositoryPath.Length).TrimStart('\')
                $text = [IO.File]::ReadAllText($file)
                if ($file -like '*MEMORY.md') {
                    $section = [regex]::Match($text, '(?ims)(^##[ \t]+Lessons[ \t]*\r?\n.*?)(?=^#{1,6}[ \t]|\z)')
                    $text = $section.Value
                }
                foreach ($pattern in $secretPatterns) {
                    if ($text -match $pattern) { Add-Finding $plugin Grounding "secret-like content in $name (pattern $pattern)" }
                }
                if ($lessonFiles -contains $file) {
                    $inLessons = ($file -like '*shared-lessons.md')
                    foreach ($line in ($text -split "`r?`n")) {
                        if ($line -match '^##\s+Lessons\s*$') { $inLessons = $true; continue }
                        if ($line -match '^#{1,6}\s' -and $line -notmatch '^##\s+Lessons\s*$') { if ($file -notlike '*shared-lessons.md') { $inLessons = $false }; continue }
                        if ($inLessons -and $line -match '^\s*[-*]\s' -and $line -notmatch $lessonPattern) { Add-Finding $plugin Grounding "malformed lesson line in $name`: $line" }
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
$results.Values | Select-Object Plugin, Skills, Agents, Mcp, Grounding, Live | Format-Table -AutoSize | Out-String | Write-Output
$failed = $false
foreach ($r in $results.Values) {
    foreach ($finding in $r.Findings) { Write-Output "FAIL $($r.Plugin) $finding"; $failed = $true }
}
if ($failed) { exit 1 }
Write-Output 'No FAIL findings.'
exit 0
