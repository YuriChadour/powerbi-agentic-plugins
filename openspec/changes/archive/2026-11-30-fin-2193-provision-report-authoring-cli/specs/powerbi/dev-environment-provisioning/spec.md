## ADDED Requirements

### Requirement: Power BI CLI Provisioning
When the `powerbi` plugin is among the setup script's target plugins, the script SHALL ensure both
`powerbi-report-author` (from `@microsoft/powerbi-report-authoring-cli`) and `powerbi-desktop` (from
`@microsoft/powerbi-desktop-bridge-cli`) are resolvable on the current user's `PATH`. For each CLI that
is not already resolvable, the script SHALL install it globally with `npm`, SHALL NOT request
administrator elevation, and SHALL verify the command resolves afterward. The script SHALL NOT fail the
overall setup run if either install fails or `npm` is unavailable; it SHALL report a warning with the
manual `npm install -g` command and continue.

#### Scenario: Both CLIs already installed
- **WHEN** the setup script targets the `powerbi` plugin and both `powerbi-report-author` and `powerbi-desktop` are resolvable on `PATH`
- **THEN** the script SHALL skip both installs and report that each CLI is present

#### Scenario: Report authoring CLI missing
- **WHEN** the setup script targets the `powerbi` plugin, `npm` is available, and `powerbi-report-author` is not resolvable
- **THEN** the script SHALL run a global npm install of `@microsoft/powerbi-report-authoring-cli` and SHALL report success once `powerbi-report-author` is resolvable

#### Scenario: Install succeeds but command not on PATH
- **WHEN** a CLI install completes but its command is not resolvable in the current shell
- **THEN** the script SHALL report a warning advising the user to restart the shell, and SHALL continue

#### Scenario: npm unavailable or install fails without breaking setup
- **WHEN** `npm` is not found or a CLI install fails
- **THEN** the script SHALL report a warning naming the failure and the manual `npm install -g` command for that package, and SHALL continue with the remaining setup steps rather than aborting

#### Scenario: Plugin not targeted skips CLI provisioning
- **WHEN** the setup script's target plugins do not include `powerbi`
- **THEN** the script SHALL skip Power BI CLI provisioning entirely

### Requirement: Report Authoring Skill CLI Setup Guidance
The `powerbi-report-authoring` skill's CLI setup instructions SHALL install both Power BI CLIs from
their `@latest` npm releases and SHALL include a check that `powerbi-report-author --version` and
`powerbi-desktop --version` both succeed before the CLIs are used.

#### Scenario: Skill setup section is complete
- **WHEN** a user follows the skill's CLI Setup section on a machine without the CLIs
- **THEN** both CLIs SHALL be installed and both version checks SHALL be present in the documented steps
