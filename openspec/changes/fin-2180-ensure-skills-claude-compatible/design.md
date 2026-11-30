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

## Open Questions

- Does Claude Code accept the full ID `claude-haiku-5-5` in agent `model`? (task 1.1)
- What are the exact `claude plugin marketplace add` / `claude plugin install` commands and scope flags, and how is an existing install detected for `-Force`? (task 1.1)
- Does the `claude` CLI support registering a local folder as a user-scope marketplace and installing from it non-interactively? What is the exact folder path for the generated plugin root? (task 1.1) If not supported, Decision 5 needs revisiting.
- With the generated plugin copy, the projected `.mcp.json` replaces the shared one inside that copy only. Does Claude Code ignore unknown keys if a plugin is ever installed straight from the repo? (task 1.1, `claude plugin validate`; informational)
- Does Copilot read `tools` and `model` in `*.agent.md`? Not needed for this design because shared files are untouched, but it should be recorded. (task 1.2)
