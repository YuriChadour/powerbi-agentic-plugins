# TROUBLESHOOTING.md

Living log of investigated issues in this repo, written so an agent can resume
or reproduce an investigation without repeating discovery work from scratch.

## How to use this file

- One `##` section per Jira ticket or issue.
- Keep entries factual: symptom, data flow traced, root-cause candidates with
  file/line evidence, environment notes, and current status.
- Update the entry in place as new evidence is gathered instead of duplicating it.

## Standard troubleshooting environment

- Platform: Windows x64.
- MCP validation: `scripts\test-powerbi-modeling-mcp-smoke.ps1`.
- Live-query connection: not applicable; this incident concerns local MCP process
  startup and MCP `initialize`, not a data query.

## Reusable guidance

Keep only confirmed, reusable facts here. Ticket-specific symptoms, branches,
status, evidence, and next steps belong in the matching ticket section below.

### Environment and diagnostic patterns

- Record a known-good environment, connection, diagnostic shortcut, limitation,
  prevention rule, or remediation pattern only after it is supported by an
  investigation.
- Write entries so a cold-start agent can apply them without relying on a
  ticket, branch, or conversation transcript.

---

## FIN-1909

**Status:** Fixed in the active Copilot projection; restart Copilot CLI to reload
the MCP server definition.
**Branch:** `feature/FIN-1909-ai-skills-jira-workflow-skill-update`
**Jira:** https://bayviewassetmanagement.atlassian.net/browse/FIN-1909

### Symptom

Copilot failed to start `powerbi-modeling-mcp` with:
`failed to spawn MCP server process: failed to inspect suspended MCP server
36936: Access is denied. (os error 5)`.

### Data flow traced

`plugins\powerbi\.mcp.json` -> `setup-team-plugins.ps1` Windows projection ->
`%USERPROFILE%\.copilot\installed-plugins\powerbi-agentic-plugins\powerbi\.mcp.json`
-> Copilot local MCP process -> MCP `initialize`.

### Root-cause candidates

1. **Windows host process inspection does not reliably handle the `npx.cmd`
   batch shim.** The checked-in source is portable, while the prior Windows
   projection generated `npx.cmd` and the platform package. The package itself
   starts successfully outside Copilot, but the host reported access denied while
   inspecting its suspended launch process.
   Evidence: `setup-team-plugins.ps1` previously generated `npx.cmd`; direct
   `node.exe` invocation with npm `npx-cli.js` completed `initialize`.

2. **MCP package or network provisioning failure.** Ruled out: the pinned
   `@microsoft/powerbi-modeling-mcp-win32-x64@1.0.0` package is available and the
   standalone smoke test completed the MCP `initialize` exchange.

### Live-query evidence

- `scripts\test-powerbi-modeling-mcp-smoke.ps1` passed using direct
  `node.exe` + npm `npx-cli.js`.
- Setup completed with `MCP=ready: powerbi-modeling-mcp` after projecting the
  direct Node launcher.

### Current status

Root cause confirmed as the Windows `npx.cmd` launch path interacting badly with
the host's suspended-process inspection. The Windows projection now invokes
`node.exe` directly with npm's `npx-cli.js`; the source declaration remains
portable for non-Windows hosts.

### Actions taken this session

- Confirmed the stale failing definition was the manually added
  `powerbi-authoring-local` entry in `%USERPROFILE%\.copilot\mcp-config.json`.
- Removed that duplicate `npx`-based entry so only the repository-managed
  `powerbi-modeling-mcp` projection remains.
- Re-ran `setup-team-plugins.ps1 -Target Copilot -PluginName powerbi -Force`;
  the projection now uses `node.exe` and
  `@microsoft/powerbi-modeling-mcp-win32-x64@1.0.0`.
- Re-ran `scripts\test-powerbi-modeling-mcp-smoke.ps1`; MCP `initialize`
  succeeded.
- Updated Windows MCP projection and provisioning to use direct Node execution.
- Updated setup regression and smoke coverage.
- Reinstalled the active Copilot Power BI plugin projection.
- Restart Copilot CLI is required for the running session to discover the new
  process definition.

### Follow-up: legacy Codex registration and Windows TOML escaping

**Symptom:** `setup-team-plugins.ps1 -Target Codex -PluginName powerbi -Force`
reported that `powerbi-modeling-mcp` was not installer-owned, and a manually
repaired direct-Node registration required doubled backslashes in Windows paths.

**Root cause:** the existing Codex block was created by an older installer
version without ownership markers, and the generated TOML serializer emitted
single backslashes in `command` and `args` paths.

**Fix:** exact pinned legacy `npx` signatures are now migrated only by `-Force`
and receive ownership markers; unrelated user-owned collisions remain blocked.
Windows command and argument paths are escaped for TOML. The real Codex force
setup completed and MCP `initialize` passed.

### Claude Code target

**Symptom:** `setup-team-plugins.ps1 -Target Claude` fails, or Claude Code reports an MCP server dropped at load.

- `Claude Code CLI ('claude') was not found on PATH`: install Claude Code, then rerun. Under `-Target All` the run reports failure, but Codex and Copilot still complete.
- `Claude installation already exists`: rerun with `-Force`; the previous manifest and generated marketplace are backed up under `.claude\backups`.
- A plugin is also installed from another marketplace (for example the repo added directly): that copy uses the shared agent files and duplicates agents. Remove it with `claude plugin uninstall <plugin>@<marketplace>`.
- Run `scripts\test-claude-compatibility.ps1 -Live` to see per-plugin PASS/FAIL, and `claude plugin validate <plugin folder>` for the loader's own errors. Use `CLAUDE_CONFIG_DIR` to test in a disposable profile.
## FIN-2225

**Status:** Fixed and verified. The Claude duplicate-agent issue was resolved on the validation machine (see Validation).

**Symptom:** Codex setup reported a user-owned powerbi-modeling-mcp conflict; setup also performed repeated plugin backups and copies.

**Evidence:** install_log.log records the Codex ownership failure. The subsequently inspected Codex configuration contained a nonfunctional command consisting of one backtick, no arguments, and a displaced end marker; its exact state at the time of the log is not proven. The installer compared TOML-escaped Windows command paths without unescaping them and its legacy-block removal could consume unrelated later tables. Copilot setup backed up both installed and discovery directories using full copies before deleting them; Codex did the same for existing skills. The Power BI source contained 1,544 files in two local `.venv` directories, which Copilot copied into both projections even though Codex and Claude already exclude them.

**Changes:** Back up existing Copilot plugin directories and Codex skills by same-volume move, retaining copy-and-delete fallback across volumes. Decode Windows TOML command paths, preserve subsequent TOML tables when replacing legacy entries, and reject malformed ownership markers before modifying the Codex projection. Exclude local virtual environments, Git metadata, Python caches and bytecode from both Copilot projections, as the other harness projections already do. Preserve unrelated user-owned MCP entries.

**Validation:** Repaired the malformed local Codex MCP entry after backing up config.toml to `.codex/backups/fin-2225-20261202-230824`. Re-ran Codex setup with npm offline; it completed, retained the user-owned FabricIQ configuration, and passed MCP initialization. `scripts/validate-codex-projection.ps1` passed for 5 plugins, 35 skills, and 7 agents. The standalone Power BI Modeling MCP initialization smoke test passed. The optimized isolated installer regression suite passed. The final isolated installer regression suite passed, including runtime-exclusion, backup, ownership, migration, and harness cases. Copilot setup was refreshed successfully and both installed Power BI plugin paths contain no `.venv` directories. All five existing Claude projections passed live compatibility checks. Claude had both the original repo-direct registrations (`<plugin>@powerbi-agentic-plugins`) and the generated ones enabled, which duplicated agents. The repo-direct plugins were uninstalled with `--keep-data` and the `powerbi-agentic-plugins` marketplace was removed. Only the generated `powerbi-agentic-plugins-claude` registration remains. The installer registers only that marketplace. Not yet verified: a run without `-Force` when the manifest is missing but the Claude marketplace is still registered, and removal of a plugin dropped from the selection.

**Branch:** `bugfix/FIN-2225-installer-reliability`.
