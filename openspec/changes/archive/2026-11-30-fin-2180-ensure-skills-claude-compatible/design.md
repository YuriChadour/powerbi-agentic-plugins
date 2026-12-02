## Context

Plugins here target three harnesses (Claude Code, Copilot, Codex). Agents ship as `*.agent.md` (Copilot format) plus a `.toml` sibling (Codex). Claude Code reads `agents/*.md` with `name`, `description`, optional `tools` (Claude tool names) and `model` (an alias such as `sonnet`, `opus`, `haiku`, a full Claude model ID, or `inherit`). MCP definitions live in `.mcp.json` per plugin. Exact accepted values are to be confirmed against current Claude Code docs in task 1.1.

How the installer uses the shared files today (read from `setup-team-plugins.ps1`):
- **Codex:** `Get-ProjectedMcpDefinitions` reads each plugin's `.mcp.json` and `Register-CodexMcp` writes `[mcp_servers.*]` blocks into `~/.codex/config.toml`. It reads `http_headers`. Agents use the committed `.toml` files, validated against the source `.md`; the adapter generator copies only `name`, `description`, and the body, and hard-codes the Codex model.
- **Copilot:** plugins are copied, and `Set-CopilotMcpDefinitions` rewrites the copied `.mcp.json` through `Get-McpHostDefinition` (`npx` to `npx.cmd` on Windows, Node launcher for the Power BI server). Whether Copilot reads `tools` and `model` in `*.agent.md` is not verified yet.
- **Claude:** no target exists. `-Target` is `Codex | Copilot | All`, and the `All` failure check counts two results.

## Architecture Diagram

```mermaid
flowchart LR
    A[plugins/*] --> S[skills/*/SKILL.md]
    A --> G[agents/*.agent.md + .toml]
    A --> M[.mcp.json]
    G --> I{setup-team-plugins.ps1 -Target Claude}
    M --> I
    I --> CA[Claude agent copies: name, model, no tools]
    I --> CM[Claude MCP definitions: stdio, headers, Windows launch]
    S --> C{test-claude-compatibility.ps1}
    CA --> C
    CM --> C
    C --> R[Per-plugin report: PASS / FAIL / NOT VERIFIED]
    R --> V[claude plugin validate + local marketplace install]
    V --> E[Evidence recorded in tasks.md]
```

## Decisions

1. **Check first, then fix.** The script is written before any edit so each fix is demonstrated as a FAIL-to-PASS change. It is read-only and runs offline; live checks (`claude plugin validate`, install) are separate manual steps.
2. **Claude agents are generated copies, not edits to shared files.** The Claude target writes a Claude copy of each agent: add `name` (from the file name when missing), drop `tools` so the agent inherits the session's tools (avoids mapping `atlassian-rovo-mcp/*` to `mcp__<server>__*`), and set `model`. The shared `*.agent.md` and `.toml` files are not modified, so Copilot and Codex are unaffected.
3. **Model policy.** Agents in the `powerbi` and `fabric` plugins are pinned to the full ID `claude-haiku-5-5` (not the `haiku` alias, which can move). The `devops` agent gets `inherit`. The ID is one constant in the installer. Fabric agents currently have no `model`, so the pin is a behavior change for them.
4. **MCP is projected at install time; shared `.mcp.json` is not edited.** Claude gets `type: local` to `stdio`, `http_headers` to `headers`, `http_headers_helper` to `headersHelper`, and a Windows-safe launcher, following the existing `Get-McpHostDefinition` pattern. Renaming keys in the shared file would drop the FabricIQ header for Codex, which reads `http_headers`.
5. **Claude install uses a generated, user-level plugin root, following the Copilot pattern.** Like Codex (`~/.codex`) and Copilot (`~/.copilot`), Claude is installed globally at user level. The installer copies the selected plugins to an installer-owned folder under the user profile, rewrites the agents and `.mcp.json` in that copy (Decisions 2 and 4), registers the copy as a user-scope local marketplace with the `claude` CLI, and installs each selected plugin from it. The repo's shared files stay untouched, and there are no duplicate agents: installing the repo plugins directly would ship the shared `*.agent.md` files with `model: gpt-5.6-luna`, and copies in `~/.claude/agents` would appear next to them. Backups, `-Force`, and an ownership manifest follow the Copilot and Codex targets. Exact commands, flags, and the folder path are confirmed in task 1.1 and recorded here.
6. **`All` means three targets.** The `All` failure rule becomes: fail if fewer than three target results.
7. **No new servers, packages or endpoints.** Package versions stay as they are. The `@latest` pin question stays an open follow-up.
8. **Evidence over assertion.** A plugin is reported PASS only with a recorded command and output; anything not run is NOT VERIFIED.

## Risks / Trade-offs

- Adding a third target could break the existing stubbed setup tests. Mitigation: re-run them and extend them for Claude.
- Claude copies can drift from sources. Mitigation: generate on every install, like the Codex adapters, and have the check compare names and bodies.
- Haiku 5.5 may be weaker on the architect and developer agents. Mitigation: human quality check before merge; the constant makes it a one-line change.
- Claude Code's accepted keys may differ from this audit. Mitigation: confirm against `claude plugin validate` output and current docs, not memory.
- The FabricIQ header helper runs `az account get-access-token`; changes must keep the token out of logs and files.

## Findings (tasks 1.1 to 1.3, recorded 2026-11-30)

Source: Claude Code 2.1.332 CLI (`claude plugin --help`, `marketplace add --help`, `install --help`, `validate --help`) and `claude plugin validate` runs. No web documentation was consulted, so items marked "not enforced" are unconfirmed beyond what the validator reports.

- **Plugin CLI:** `claude plugin marketplace add <path> --scope user|project|local` accepts a local path; `claude plugin install <plugin>@<marketplace> --scope user` (default `user`); `claude plugin marketplace remove|list|update`; `claude plugin uninstall`; `claude plugin list --json`.
- **MCP keys:** `claude plugin validate` on the unmodified plugins fails `powerbi` (`type: "local"`, "expected stdio") and `fabric` (`mcpServers.FabricIQ.tools.0: expected object`). The Copilot-style `tools: ["*"]` key is therefore invalid for Claude Code and is removed by the Claude projection. This was not in the original audit. `headers` and `headersHelper` are accepted by the validator on the projected files.
- **Agents:** `claude-haiku-5-5` and `inherit` pass `claude plugin validate` on the projected plugins. The validator also passed the unprojected `devops` agent (model `gpt-5.6-luna`), so it does not enforce `model` or `tools`; the check script's agent rules are the project's own, not the validator's. Whether a Claude Code session accepts the pinned ID at run time is not confirmed by the validator (see task 4.2/4.4).
- **Agent `tools` rule (refinement of Decision 2):** the Claude copy keeps `tools` only when every entry is a Claude built-in or `mcp__*` name (`pbip-validator` uses `Read, Grep, Glob, Bash, Edit`, so it keeps its restriction instead of silently gaining all tools). Any other entry drops the whole line.
- **Windows launcher:** Claude copies wrap `npx` as `cmd /c npx ...`. The Power BI server keeps the Node launcher from `Get-McpHostDefinition`.
- **Config location:** the installer honors `CLAUDE_CONFIG_DIR` when set, else `%USERPROFILE%\.claude`, so live and test installs can be isolated.
- **Copilot `tools`/`model` in `*.agent.md` (task 1.2):** NOT VERIFIED. Nothing in the repo documents it, and no Copilot documentation was consulted. Not needed for this design, since shared files are untouched.
- **Shared code:** projection helpers live in `scripts/claude-projection.ps1`, dot-sourced by the installer and the check script so both apply the same rules.
- **Baseline (task 1.3):** `scripts/test-claude-compatibility.ps1 -Mode Source` reported 26 FAIL findings on the committed files: `powerbi` Agents+MCP, `fabric` Agents+MCP, `devops` Agents; `spec-lifecycle` clean; all skills PASS. `-Mode Projected -Live` reports PASS offline and from `claude plugin validate` for all four plugins.

### Live verification (tasks 4.1 to 4.3, 2026-11-30, Claude Code 2.1.332)

Run in a disposable profile (`USERPROFILE`, `HOME`, and `CLAUDE_CONFIG_DIR` pointed at a temp folder); the user's real Claude configuration was not touched.

- **4.1 `claude plugin validate`:** unmodified plugins: `powerbi` FAIL, `fabric` FAIL, `devops` and `spec-lifecycle` pass with warnings. Projected plugins (`test-claude-compatibility.ps1 -Live`, and again on the installed tree with `-ProjectionRoot`): all four pass. Remaining warnings (missing `author`, missing icon, README install line) are pre-existing manifest advice and do not change the verdict.
- **4.2 local marketplace install:** `claude plugin marketplace add <generated root> --scope user` and `claude plugin install <plugin>@powerbi-agentic-plugins-claude --scope user` succeeded for all four plugins. `claude plugin details` listed: powerbi 15 skills, 4 agents, 1 MCP server; fabric 14 skills, 2 agents, 2 MCP servers; devops 4 skills, 1 agent; spec-lifecycle 1 skill. This is inventory from the CLI, not an interactive session; whether a session can invoke an agent with the pinned model is not verified.
- **4.3 `setup-team-plugins.ps1 -Target Claude`:** real `claude` CLI, MCP probes stubbed with `-McpLauncher`: `-PluginName fabric`, then `devops -Force`, then `spec-lifecycle -Force` all exited 0 and ended with all three installed. NOT VERIFIED: the installer with `-PluginName powerbi` against the real CLI, because that path also installs global npm CLIs on the machine; `powerbi` was installed through the same projection function plus the `claude` CLI instead. NOT VERIFIED: real MCP initialize for the Claude target (stubbed).
- **Changes made after the live run:** (a) `claude plugin marketplace remove` uninstalls the marketplace's plugins and deletes their saved data, so `-Force` now runs `plugin uninstall --keep-data`, then `marketplace update`, then reinstalls (falls back to `marketplace add` if the update fails). (b) `claude plugin details` listed agents by file name (`powerbi-architect.agent`), so Claude copies are written as `<name>.md` and the Codex `.toml` files are left out of the copy.
- **Install state is per user, not per plugin:** like the Codex manifest, a second `-Target Claude -PluginName <other>` run needs `-Force`; the plugins already in the generated marketplace stay listed and are reinstalled.

## Open Questions

- Does Claude Code accept the full ID `claude-haiku-5-5` in agent `model`? (task 1.1)
- What are the exact `claude plugin marketplace add` / `claude plugin install` commands and scope flags, and how is an existing install detected for `-Force`? (task 1.1)
- Does the `claude` CLI support registering a local folder as a user-scope marketplace and installing from it non-interactively? What is the exact folder path for the generated plugin root? (task 1.1) If not supported, Decision 5 needs revisiting.
- With the generated plugin copy, the projected `.mcp.json` replaces the shared one inside that copy only. Does Claude Code ignore unknown keys if a plugin is ever installed straight from the repo? (task 1.1, `claude plugin validate`; informational)
- Does Copilot read `tools` and `model` in `*.agent.md`? Not needed for this design because shared files are untouched, but it should be recorded. (task 1.2)

## Scope addition (user-directed, 2026-11-30)

The `devops` agent's install guidance (`devops.agent.md` and its Codex `devops.toml`, kept in parity) named only Codex and Copilot. At the user's request both now offer Claude Code and `-Target Codex|Copilot|Claude|All`. This is the only edit to a shared agent file; it is a text change, not a compatibility change, and the `devops` plugin version is bumped to 0.2.2 in `plugin.json` and `marketplace.json`. Checked: `validate-codex-catalog.ps1` OK, static setup contract OK, `test-claude-compatibility.ps1 -Live` PASS for all four plugins.
