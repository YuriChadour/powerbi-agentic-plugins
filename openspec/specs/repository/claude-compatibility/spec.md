# repository/claude-compatibility Specification

## Purpose
Defines what it means for the skills, agents, and MCP definitions in this repository's plugins to be supported by Claude Code, how the setup script installs them for Claude Code, and the read-only check that demonstrates it.

## Requirements

### Requirement: Skill frontmatter is valid for Claude
Every `plugins/<plugin>/skills/<skill>/SKILL.md` SHALL have YAML frontmatter with a `name` equal to its directory name and a non-empty `description`.

#### Scenario: Skill passes the check
- **WHEN** the compatibility check reads a skill's `SKILL.md`
- **THEN** `name` matches the directory name and `description` is present

#### Scenario: Skill missing a field
- **WHEN** a skill lacks `name` or `description`
- **THEN** the check reports FAIL for that skill and names the missing field

### Requirement: Setup script installs for Claude Code
`setup-team-plugins.ps1` SHALL accept `-Target Claude`, and `-Target All` SHALL include Claude. The Claude target SHALL install the selected plugins for Claude Code, SHALL NOT overwrite an existing installation without `-Force`, and SHALL NOT write credentials.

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
- **THEN** behavior and results match those before this change

### Requirement: Agents are loadable by Claude Code
Every Claude copy of an agent SHALL declare `name` and `description`, SHALL NOT list tool names that Claude Code cannot resolve, and SHALL set `model` as follows: `claude-haiku-5-5` for agents in the `powerbi` and `fabric` plugins, and `inherit` or another Claude-valid value for agents in other plugins. The shared `*.agent.md` and `.toml` source files SHALL NOT be modified for Claude.

#### Scenario: Agent without a name
- **WHEN** a Claude agent copy has no `name` in its frontmatter
- **THEN** the check reports FAIL for that agent

#### Scenario: Non-Claude model value
- **WHEN** a Claude agent copy sets `model` to a value that is not valid for Claude Code
- **THEN** the check reports FAIL for that agent

#### Scenario: Wrong pin for powerbi or fabric
- **WHEN** a Claude copy of a `powerbi` or `fabric` agent sets `model` to anything other than `claude-haiku-5-5`
- **THEN** the check reports FAIL for that agent

#### Scenario: Sources untouched
- **WHEN** the Claude target runs
- **THEN** the shared `*.agent.md` and `.toml` files are byte-identical to before

### Requirement: MCP definitions resolve on Windows
Every server definition installed for Claude Code SHALL use Claude Code's key names and a launch command that starts on native Windows, and SHALL NOT embed credentials. The projection SHALL be applied at install time; the shared `.mcp.json` files keep their current format.

#### Scenario: Unsupported key
- **WHEN** a server definition installed for Claude uses `type: local`, `http_headers`, or `http_headers_helper`
- **THEN** the check reports FAIL for that server

#### Scenario: Bare npx on Windows
- **WHEN** a stdio server installed for Claude uses `npx` directly as its command
- **THEN** the check reports FAIL unless it is wrapped for Windows

#### Scenario: Credential in file
- **WHEN** a server definition contains a literal token or secret
- **THEN** the check reports FAIL

### Requirement: Compatibility is reported per plugin with evidence
The check SHALL report PASS, FAIL, or NOT VERIFIED for each of `powerbi`, `fabric`, `devops`, and `spec-lifecycle`, and SHALL NOT modify any file. Live Claude Code checks that were not run SHALL be reported as NOT VERIFIED.

#### Scenario: Read-only run
- **WHEN** the check runs
- **THEN** no file in the working tree changes and the exit code is non-zero if any FAIL exists

#### Scenario: Live check not run
- **WHEN** `claude plugin validate` or a local install was not executed for a plugin
- **THEN** that plugin's live status is NOT VERIFIED, not PASS
