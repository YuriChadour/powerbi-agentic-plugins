# Claude Code projection helpers. Dot-sourced by setup-team-plugins.ps1 (-Target Claude)
# and scripts/test-claude-compatibility.ps1. Defines functions only; it has no side effects
# and never writes into the repository. PowerShell 5.1 compatible.
#
# The shared plugin files (*.agent.md, *.toml, .mcp.json) are authored for Copilot and Codex
# and are never edited for Claude. These helpers derive Claude-loadable copies from them.

# Agent model policy (FIN-2180): the full model ID is pinned in one place. Change it here.
$Script:ClaudeAgentModel = 'claude-haiku-5-5'
# Plugins whose Claude agent copies are pinned to $Script:ClaudeAgentModel. Any other plugin uses 'inherit'.
$Script:ClaudePinnedModelPlugins = @('powerbi', 'fabric')
$Script:ClaudeInheritModel = 'inherit'

# Claude Code built-in tool names that an agent `tools` list may reference. Entries that start
# with `mcp__` are also accepted. Anything else (for example the Copilot names `vscode`,
# `execute`, `browser`, `atlassian-rovo-mcp/*`) cannot be resolved by Claude Code.
$Script:ClaudeBuiltinTools = @(
    'Agent', 'AskUserQuestion', 'Bash', 'Edit', 'Glob', 'Grep', 'NotebookEdit', 'PowerShell',
    'Read', 'Skill', 'Task', 'TodoWrite', 'ToolSearch', 'WebFetch', 'WebSearch', 'Write'
)

function Get-ClaudeAgentModel {
    param([Parameter(Mandatory)][string]$Plugin)
    if ($Script:ClaudePinnedModelPlugins -contains $Plugin) { return $Script:ClaudeAgentModel }
    return $Script:ClaudeInheritModel
}

function Test-ClaudeModelValue {
    param([string]$Model)
    return ($Model -match '^(inherit|sonnet|opus|haiku|claude-[a-z0-9][a-z0-9.\-]*)$')
}

function Test-ClaudeToolName {
    param([string]$Tool)
    return (($Script:ClaudeBuiltinTools -contains $Tool) -or $Tool.StartsWith('mcp__'))
}

# Parses `---` frontmatter into ordered top-level blocks. Continuation lines (block scalars,
# YAML lists) stay attached to the key that owns them so they can be re-emitted untouched.
function Read-ClaudeAgentFile {
    param([Parameter(Mandatory)][string]$Path)

    $raw = [IO.File]::ReadAllText($Path)
    $match = [regex]::Match($raw, '(?s)\A---\r?\n(?<fm>.*?)\r?\n---[ \t]*(?:\r?\n(?<body>.*))?\z')
    if (-not $match.Success) { throw "Agent file has no YAML frontmatter: $Path" }
    $blocks = New-Object System.Collections.ArrayList
    foreach ($line in ($match.Groups['fm'].Value -split "\r?\n")) {
        $key = [regex]::Match($line, '^(?<key>[A-Za-z_][\w\-]*)\s*:(?<rest>.*)$')
        if ($key.Success) {
            [void]$blocks.Add([PSCustomObject]@{ Key = $key.Groups['key'].Value; Rest = $key.Groups['rest'].Value; Lines = (New-Object System.Collections.ArrayList) })
            [void]$blocks[$blocks.Count - 1].Lines.Add($line)
        } elseif ($blocks.Count -gt 0) {
            [void]$blocks[$blocks.Count - 1].Lines.Add($line)
        }
    }
    return [PSCustomObject]@{ Blocks = @($blocks); Body = [string]$match.Groups['body'].Value }
}

function Get-ClaudeAgentToolList {
    param([Parameter(Mandatory)]$Block)
    $text = (@($Block.Lines) -join "`n") -replace '^\s*tools\s*:', ''
    $tokens = @($text -split '[\[\],\r\n]' | ForEach-Object { ($_.Trim() -replace '^-\s*', '').Trim().Trim('"', "'") } | Where-Object { $_ })
    return $tokens
}

function Get-ClaudeAgentDefaultName {
    param([Parameter(Mandatory)][string]$Path)
    return ([IO.Path]::GetFileName($Path) -replace '\.agent\.md$', '' -replace '\.md$', '')
}

# Returns the Claude copy of an agent as text: `name` present, `model` set per policy, and the
# `tools` entry kept only when every tool resolves in Claude Code (otherwise dropped so the
# agent inherits the session's tools).
function ConvertTo-ClaudeAgentMarkdown {
    param([Parameter(Mandatory)][string]$SourcePath, [Parameter(Mandatory)][string]$Plugin)

    $agent = Read-ClaudeAgentFile -Path $SourcePath
    $out = New-Object System.Collections.ArrayList
    if (-not ($agent.Blocks | Where-Object Key -eq 'name')) {
        [void]$out.Add("name: $(Get-ClaudeAgentDefaultName -Path $SourcePath)")
    }
    foreach ($block in $agent.Blocks) {
        if ($block.Key -eq 'model') { continue }
        if ($block.Key -eq 'tools') {
            $tools = @(Get-ClaudeAgentToolList -Block $block)
            if ($tools.Count -eq 0 -or @($tools | Where-Object { -not (Test-ClaudeToolName $_) }).Count -gt 0) { continue }
        }
        foreach ($line in $block.Lines) { [void]$out.Add($line) }
    }
    [void]$out.Add("model: $(Get-ClaudeAgentModel -Plugin $Plugin)")
    return "---`n" + ($out -join "`n") + "`n---`n" + $agent.Body.TrimStart("`r", "`n")
}

# Converts one MCP server definition to Claude Code key names. Pass a definition already
# adjusted for the host (for example the output of Get-McpHostDefinition) to keep its launcher.
function ConvertTo-ClaudeMcpDefinition {
    param([Parameter(Mandatory)]$Definition, [bool]$WrapNpxForWindows = $true)

    $out = [ordered]@{}
    foreach ($property in $Definition.PSObject.Properties) {
        $name = $property.Name
        $value = $property.Value
        if ($name -eq 'tools') { continue }                      # Copilot-only allow list; invalid in Claude Code
        elseif ($name -eq 'type' -and [string]$value -eq 'local') { $out['type'] = 'stdio' }
        elseif ($name -eq 'http_headers') { $out['headers'] = $value }
        elseif ($name -eq 'http_headers_helper') { $out['headersHelper'] = $value }
        else { $out[$name] = $value }
    }
    $command = [string]$out['command']
    if ($WrapNpxForWindows -and $command -match '^(?i)npx(\.cmd)?$') {
        $out['command'] = 'cmd'
        $out['args'] = @('/c', 'npx') + @($out['args'] | ForEach-Object { [string]$_ })
    }
    return [PSCustomObject]$out
}

function Write-ClaudeFile {
    param([string]$Path, [string]$Content)
    $parent = Split-Path $Path -Parent
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    [IO.File]::WriteAllText($Path, $Content, (New-Object System.Text.UTF8Encoding($false)))
}

# Builds a Claude marketplace tree at $Destination holding Claude copies of the selected plugins.
# Plugins already present in $Destination but not selected are kept and stay listed.
# $McpProjector (optional) maps a source definition to a host definition before the Claude
# conversion: { param($Name, $Definition) ... returns a definition }.
function New-ClaudeProjection {
    param(
        [Parameter(Mandatory)][string]$RepositoryPath,
        [Parameter(Mandatory)][string[]]$Plugins,
        [Parameter(Mandatory)][string]$Destination,
        [Parameter(Mandatory)][string]$MarketplaceName,
        [scriptblock]$McpProjector
    )

    $sourceMarketplace = Get-Content (Join-Path $RepositoryPath '.claude-plugin\marketplace.json') -Raw | ConvertFrom-Json
    $existingNames = @()
    $existingPath = Join-Path $Destination '.claude-plugin\marketplace.json'
    if (Test-Path -LiteralPath $existingPath) {
        $existingNames = @((Get-Content $existingPath -Raw | ConvertFrom-Json).plugins | ForEach-Object { $_.name })
    }
    $listed = @($existingNames + $Plugins | Select-Object -Unique)

    $agents = @(); $mcp = @()
    foreach ($plugin in $Plugins) {
        $sourcePlugin = Join-Path $RepositoryPath "plugins\$plugin"
        $target = Join-Path $Destination "plugins\$plugin"
        if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
        New-Item -ItemType Directory -Path $target -Force | Out-Null
        & robocopy $sourcePlugin $target /E /NFL /NDL /NJH /NJS /NP /XD '.venv' '.git' '__pycache__' /XF '*.pyc' '*.pyo' | Out-Null
        if ($LASTEXITCODE -gt 7) { throw "Failed to project plugin: $sourcePlugin" }

        $agentDir = Join-Path $target 'agents'
        if (Test-Path -LiteralPath $agentDir) {
            foreach ($file in Get-ChildItem $agentDir -File -Filter '*.md') {
                # Claude lists agents by file name, so drop the Copilot-style `.agent` infix.
                $claudeName = "$(Get-ClaudeAgentDefaultName -Path $file.Name).md"
                $content = ConvertTo-ClaudeAgentMarkdown -SourcePath (Join-Path $sourcePlugin "agents\$($file.Name)") -Plugin $plugin
                if ($claudeName -ne $file.Name) { Remove-Item -LiteralPath $file.FullName -Force }
                Write-ClaudeFile -Path (Join-Path $agentDir $claudeName) -Content $content
                $agents += "$plugin/$claudeName"
            }
            # Codex adapters are not used by Claude Code.
            Get-ChildItem $agentDir -File -Filter '*.toml' | Remove-Item -Force
        }
        $mcpPath = Join-Path $target '.mcp.json'
        if (Test-Path -LiteralPath $mcpPath) {
            $json = Get-Content $mcpPath -Raw | ConvertFrom-Json
            $servers = [ordered]@{}
            foreach ($property in $json.mcpServers.PSObject.Properties) {
                $definition = $property.Value
                if ($McpProjector) { $definition = (& $McpProjector $property.Name $definition) }
                $servers[$property.Name] = ConvertTo-ClaudeMcpDefinition -Definition $definition
                $mcp += "$plugin/$($property.Name)"
            }
            $json.mcpServers = [PSCustomObject]$servers
            Write-ClaudeFile -Path $mcpPath -Content ($json | ConvertTo-Json -Depth 20)
        }
    }

    $entries = @($sourceMarketplace.plugins | Where-Object { $listed -contains $_.name })
    $marketplace = [ordered]@{
        name = $MarketplaceName
        owner = $sourceMarketplace.owner
        metadata = $sourceMarketplace.metadata
        plugins = $entries
    }
    Write-ClaudeFile -Path $existingPath -Content ($marketplace | ConvertTo-Json -Depth 20)
    return [PSCustomObject]@{ Root = $Destination; Plugins = $listed; Agents = $agents; Mcp = $mcp }
}

# --- agent-grounding hook safety (offline, non-blocking hooks) ---------------------------------
# Returns one finding string per network API call found in the hook scripts of a plugin. Comments
# are stripped first, so a URL that only appears in a comment does not fail the check.
function Get-HookNetworkFindings {
    param([Parameter(Mandatory)][string]$HooksDirectory)

    $patterns = @(
        @{ Name = 'fetch(';              Regex = '\bfetch\s*\(' },
        @{ Name = 'XMLHttpRequest';      Regex = '\bXMLHttpRequest\b' },
        @{ Name = 'WebSocket';           Regex = '\bWebSocket\b' },
        @{ Name = "require('http')";     Regex = '(?:require\s*\(|from\s+|import\s*\()\s*[''"](?:node:)?(?:http|https|http2)[''"]' },
        @{ Name = 'socket module';       Regex = '(?:require\s*\(|from\s+|import\s*\()\s*[''"](?:node:)?(?:net|tls|dgram|dns)[''"]' },
        @{ Name = 'curl/wget';           Regex = '\b(?:curl|wget)(?:\.exe)?\b' },
        @{ Name = 'Invoke-WebRequest';   Regex = 'Invoke-WebRequest|\biwr\b' },
        @{ Name = 'Invoke-RestMethod';   Regex = 'Invoke-RestMethod|\birm\b' }
    )
    $findings = New-Object System.Collections.ArrayList
    foreach ($file in @(Get-ChildItem -LiteralPath $HooksDirectory -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in '.cjs', '.js', '.mjs', '.ps1', '.sh' })) {
        $code = [IO.File]::ReadAllText($file.FullName)
        if ($file.Extension -eq '.ps1') {
            $code = [regex]::Replace($code, '(?s)<#.*?#>', '')
            $code = [regex]::Replace($code, '(?m)(?<![''"\w])#.*$', '')
        } elseif ($file.Extension -eq '.sh') {
            $code = [regex]::Replace($code, '(?m)(?<![''"\w$])#.*$', '')
        } else {
            $code = [regex]::Replace($code, '(?s)/\*.*?\*/', '')
            $code = [regex]::Replace($code, '(?m)(?<![:''"\w])//.*$', '')
        }
        foreach ($p in $patterns) {
            if ([regex]::IsMatch($code, $p.Regex)) { [void]$findings.Add("$($file.Name): network API '$($p.Name)'") }
        }
    }
    return @($findings)
}
