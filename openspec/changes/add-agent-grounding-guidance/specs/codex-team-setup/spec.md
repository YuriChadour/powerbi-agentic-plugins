## MODIFIED Requirements

### Requirement: Setup supports repeatable target-scoped updates and recovery
The setup workflow SHALL support explicit force/reinstall behavior, preserve recoverable backups of replaced target-owned files, and avoid deleting unrelated user configuration. It SHALL define and report its behavior when target-owned assets already exist without force. For Codex and Copilot it SHALL also own one marker-delimited grounding block in the harness's user-level instruction file (`$CODEX_HOME/AGENTS.md`, `$COPILOT_HOME/copilot-instructions.md`), with backup before first change, a manifest-recorded hash, idempotent re-run, and conflict reporting when the block was edited by hand, as defined by `repository/agent-grounding`.

#### Scenario: Updating an existing target installation
- **WHEN** a user reruns setup with force enabled for a target
- **THEN** only that target's installer-owned assets are replaced with the repository version, while unrelated assets and the other target's configuration remain unchanged

#### Scenario: One target fails during an All installation
- **WHEN** a Codex or Copilot operation fails during `-Target All`
- **THEN** setup identifies the failed target and location, provides its recovery path, and preserves the independently successful target's installation and backup

#### Scenario: Managed grounding block in a user instruction file
- **WHEN** setup runs for Codex or Copilot
- **THEN** only the content between the `powerbi-agentic-plugins: grounding` markers is created or replaced, content outside the markers is unchanged, and a hand-edited block is reported as a conflict unless `-Force` is given
