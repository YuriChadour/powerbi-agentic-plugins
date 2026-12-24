## MODIFIED Requirements

### Requirement: Setup script installs for Claude Code
`setup-team-plugins.ps1` SHALL accept `-Target Claude`, and `-Target All` SHALL include Claude. The Claude target SHALL install the selected plugins for Claude Code, SHALL NOT overwrite an existing installation without `-Force`, and SHALL NOT write credentials. The catalog SHALL include the `agent-grounding` plugin with its `SessionStart` hooks. The Claude target SHALL NOT add content to the user `~/.claude/CLAUDE.md`; its only change to that file is removing the legacy `powerbi-agentic-plugins:start` block with a backup and a summary notice, as defined by `repository/agent-grounding`.

#### Scenario: Claude target installs
- **WHEN** the script runs with `-Target Claude` and the `claude` CLI is available
- **THEN** the selected plugins are installed for Claude Code and the summary lists a Claude result

#### Scenario: Claude CLI missing
- **WHEN** the script runs with `-Target Claude` and the `claude` CLI cannot be found
- **THEN** the script fails with a clear message, and under `-Target All` the run does not report overall success

#### Scenario: Existing install without Force
- **WHEN** a Claude installation of a selected plugin already exists and `-Force` is not given
- **THEN** the script fails without changing it

#### Scenario: Other targets unchanged
- **WHEN** the script runs with `-Target Codex` or `-Target Copilot`
- **THEN** behavior and results match those before this change, apart from the managed grounding block

#### Scenario: Grounding plugin hooks
- **WHEN** the Claude target installs `agent-grounding`
- **THEN** the summary lists its hooks, states that they guarantee delivery but not compliance, and says how to disable the plugin

#### Scenario: User CLAUDE.md untouched except legacy block
- **WHEN** the Claude target runs
- **THEN** no text is added to `~/.claude/CLAUDE.md`, and the only possible change is removal of the legacy block
