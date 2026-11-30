## 1. Baseline

- [ ] 1.1 Confirm against current docs and `claude plugin validate`: Claude Code's accepted agent frontmatter and `model` values (including the full ID `claude-haiku-5-5`), `.mcp.json` keys, and the `claude plugin marketplace add` / `install` commands and scope flags; record sources and answers in design.md
- [ ] 1.2 Record whether Copilot reads `tools` and `model` in `*.agent.md` (repo evidence so far: Codex ignores both; MCP is projected per harness by the installer); update design.md
- [ ] 1.3 Write `scripts/test-claude-compatibility.ps1` (read-only); run it and record the baseline FAIL list per plugin

## 2. Fixes

- [ ] 2.1 Agents: generate Claude copies in the installer with `name`, no `tools`, `model: claude-haiku-5-5` for `powerbi` and `fabric` agents and `inherit` for `devops`; model ID is one constant; verify the check passes and the shared `*.agent.md` and `.toml` files are byte-identical
- [ ] 2.2 MCP: project definitions for Claude at install time (`stdio`, `headers`, `headersHelper`, Windows launcher) following `Get-McpHostDefinition`; verify with the check, that the shared `.mcp.json` files are unchanged, and that no credential is added
- [ ] 2.3 Bump `metadata.version` on changed skills (if any) and plugin versions in `plugin.json` and `marketplace.json` for each touched plugin; verify with `scripts/list-skill-versions.ps1`

## 3. Installer: Claude target

- [ ] 3.1 Add `Claude` to the `-Target` ValidateSet in `setup-team-plugins.ps1` and implement the Claude install (prerequisite check for the `claude` CLI, backup and `-Force` handling, plugin install, agent and MCP projection); update the help text and summary
- [ ] 3.2 Update `All` to include Claude and change the failure rule to require three target results
- [ ] 3.3 Extend `scripts/test-setup-team-plugins.ps1` with stubbed Claude cases (successful install, missing CLI, existing install without `-Force`, installed agents all have the expected `model`, Codex and Copilot results unchanged); verified when the whole suite passes

## 4. Live verification

- [ ] 4.1 Run `claude plugin validate` for each of `powerbi`, `fabric`, `devops`, `spec-lifecycle`; record output or mark NOT VERIFIED
- [ ] 4.2 Install each plugin from the local marketplace in Claude Code and confirm skills and agents appear; record per plugin
- [ ] 4.3 Run `setup-team-plugins.ps1 -Target Claude` on a clean profile, or record what could not be verified; also re-run the existing stubbed setup tests
- [ ] 4.4 Human check of Haiku 5.5 output quality on the `powerbi-architect` and `powerbi-developer` agents; record the outcome

## 5. Documentation

- [ ] 5.1 Update repo docs for the Claude target and Claude compatibility: `README.md`, `DEVELOPER_SETUP.md`, `TEAM_DEPLOYMENT_GUIDE.md`, `TROUBLESHOOTING.md`, `COMPATIBILITY.md`, `CONTRIBUTING_TEAM.md`, and `AGENTS.md` where they describe `-Target`, install locations, or per-harness behavior; also the `setup-team-plugins.ps1` help text if not done in 3.1
- [ ] 5.2 Document the Claude agent model pin (`claude-haiku-5-5` for `powerbi` and `fabric`, `inherit` for `devops`), where to change it, and how to run `scripts/test-claude-compatibility.ps1`; verified when no doc still says the installer supports only Codex and Copilot (search for `-Target`, `Codex`, `Copilot` in the files above)

## 6. Validation and handoff

- [ ] 6.1 Run `openspec validate fin-2180-ensure-skills-claude-compatible --strict`; verified when it reports valid
- [ ] 6.2 Commit after user approval; push, PR to `DEV`, and Jira update each need separate approval
