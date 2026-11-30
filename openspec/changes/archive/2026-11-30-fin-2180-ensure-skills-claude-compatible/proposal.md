## Why

FIN-2180 asks that all skills in this repository are supported by Claude. The plugins were authored for Copilot and Codex first, and a read-only audit of the working tree on 2026-11-30 found content Claude Code will not load as written:

- `setup-team-plugins.ps1` has no Claude target; `-Target` accepts `Codex`, `Copilot`, and `All` only.
- 3 of 7 agents under `plugins/powerbi/agents/` (`powerbi-architect`, `powerbi-developer`, `pql-tester`) have no `name` in their frontmatter.
- 5 agents (4 in `powerbi`, 1 in `devops`) set `model: gpt-5.6-luna`, which is not a Claude model value, and carry Copilot-style `tools:` lists (`vscode`, `execute`, `browser`, `atlassian-rovo-mcp/*`) that do not map to Claude Code tool names.
- `plugins/powerbi/.mcp.json` uses `"type": "local"` (Claude Code uses `stdio`). `plugins/fabric/.mcp.json` uses `http_headers` and `http_headers_helper`, where Claude Code uses `headers` and `headersHelper`. Both use bare `npx`, which commonly fails to spawn on native Windows without a wrapper.
- `plugins/fabric/.mcp.json` pins `@microsoft/fabric-mcp@latest`, while the powerbi server is pinned to `1.0.0`.

The installer already projects MCP definitions per harness: Codex gets TOML blocks in `~/.codex/config.toml`, and Copilot gets a rewritten copy of `.mcp.json` (with `npx` changed to `npx.cmd` on Windows). The Codex writer reads `http_headers`, so the shared files cannot be renamed to Claude's key names without breaking Codex.

The 35 `SKILL.md` files checked have frontmatter with `name` and `description`; this change confirms that with a repeatable check instead of a one-off script. The audit has not been verified against a live Claude Code install. That check is part of the work below.

## What Changes

- Add a repeatable, read-only compatibility check, `scripts/test-claude-compatibility.ps1`, covering skills, agents, and MCP definitions per plugin (`powerbi`, `fabric`, `devops`, `spec-lifecycle`).
- Add `Claude` as an installation target in `setup-team-plugins.ps1` (`-Target Claude`, and included in `All`), so one run installs the plugins for Claude Code alongside Codex and Copilot.
- Generate Claude copies of the agents at install time instead of editing the shared files (Copilot reads `*.agent.md`; Codex uses the `.toml` siblings). Each Claude copy has a `name` and no Copilot-only `tools` entries. Agents in the `powerbi` and `fabric` plugins are pinned to `model: claude-haiku-5-5`. The `devops` agent is not pinned and uses `model: inherit`.
- Project MCP definitions into Claude Code format at install time (`type: local` to `stdio`, `http_headers` to `headers`, `http_headers_helper` to `headersHelper`, Windows-safe `npx` launch), as the script already does for Copilot and Codex. The shared `.mcp.json` files keep their current format. Package versions and the server set stay as they are.
- Verify each plugin loads in Claude Code with `claude plugin validate` and by installing from the local marketplace; record the result per plugin.
- Verify `setup-team-plugins.ps1 -Target Claude` completes on a clean profile, or record exactly what could not be verified.
- Bump `metadata.version` on every changed skill, and the plugin version in `plugin.json` and `marketplace.json` for every touched plugin, per the repository versioning rule.

**Out of scope:**
- Rewriting skill bodies, triggers, or behavior. Only compatibility defects are fixed.
- Changing how the Codex and Copilot targets install.
- Editing the shared `*.agent.md`, `.toml`, or `.mcp.json` files for Claude's benefit.
- The vendored `skill-creator` plugin (read and reported, not modified).
- Replacing `@latest` with a pin for npm CLIs installed by the setup script (existing open follow-up).
- Drift triage against `skills-for-fabric` (existing open follow-up).
- The firm software-approval review of the npm CLIs and MCP packages; the policy name or number is unknown and must be confirmed with the authoritative source.

## Capabilities

### New Capabilities
- `repository/claude-compatibility`: requirements that skills, agents, and MCP definitions in each plugin load and resolve in Claude Code, that the setup script can install for Claude Code, and the read-only check that proves it.

### Modified Capabilities
<!-- None. -->

## Impact

- Installer: `setup-team-plugins.ps1` (new `Claude` target, agent and MCP projection, help text) and its tests in `scripts/test-setup-team-plugins.ps1`.
- Agents: source files under `plugins/*/agents/` are read, not changed. The Fabric agents already have `name` but no `model` or `tools`; their Claude copies gain the Haiku 5.5 pin, which is a behavior change rather than a compatibility fix.
- Quality note: Haiku 5.5 is a smaller model than the session default. Output quality of the architect and developer agents needs a human check.
- New script: `scripts/test-claude-compatibility.ps1`.
- Plugin manifests and versions for each touched plugin.
- Security note: the projected MCP definitions alter which executables Claude Code spawns on a user's machine, and the `FabricIQ` entry sends an Azure access token to a Microsoft endpoint. The Claude target also runs the `claude` CLI and writes to the user's Claude configuration. No new servers, packages, or endpoints are added, but the changes need human review before merge.
