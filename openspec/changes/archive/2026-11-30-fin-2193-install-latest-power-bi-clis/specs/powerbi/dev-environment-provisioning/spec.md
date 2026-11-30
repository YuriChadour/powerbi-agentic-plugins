## MODIFIED Requirements

### Requirement: Power BI CLI Provisioning
When the `powerbi` plugin is among the setup script's target plugins, the script SHALL ensure both
`powerbi-report-author` (from `@microsoft/powerbi-report-authoring-cli`) and `powerbi-desktop` (from
`@microsoft/powerbi-desktop-bridge-cli`) are installed at the latest published release. On every run, for
each CLI, the script SHALL install it globally with `npm` using the `@latest` tag, whether or not the
command is already resolvable on the current user's `PATH`, SHALL NOT request administrator elevation, and
SHALL verify the command resolves afterward and report its version. The script SHALL NOT fail the overall
setup run if either install fails or `npm` is unavailable; it SHALL report a warning with the manual
`npm install -g <package>@latest` command and continue.

#### Scenario: Both CLIs already installed
- **WHEN** the setup script targets the `powerbi` plugin and both `powerbi-report-author` and `powerbi-desktop` are resolvable and already at the latest published release
- **THEN** the script SHALL still run the `@latest` install for each (a no-op for npm), SHALL leave the installed versions unchanged, and SHALL report each CLI's version

#### Scenario: Report authoring CLI missing
- **WHEN** the setup script targets the `powerbi` plugin, `npm` is available, and `powerbi-report-author` is not resolvable
- **THEN** the script SHALL run a global npm install of `@microsoft/powerbi-report-authoring-cli@latest` and SHALL report success and the installed version once `powerbi-report-author` is resolvable

#### Scenario: CLI installed but outdated
- **WHEN** the setup script targets the `powerbi` plugin and a CLI's command is resolvable at a version older than the latest published release
- **THEN** the script SHALL upgrade it to the latest release and SHALL report the previous and resulting versions

#### Scenario: Install succeeds but command not on PATH
- **WHEN** a CLI install completes but its command is not resolvable in the current shell
- **THEN** the script SHALL report a warning advising the user to restart the shell, and SHALL continue

#### Scenario: Upgrade fails but an older install exists
- **WHEN** the npm install fails (for example, no network access) but the CLI's command is still resolvable
- **THEN** the script SHALL report a warning that the installed version may be out of date, with the manual `npm install -g <package>@latest` command, and SHALL continue with the remaining setup steps

#### Scenario: npm unavailable or install fails without breaking setup
- **WHEN** `npm` is not found, or an install fails and the CLI is not resolvable
- **THEN** the script SHALL report a warning naming the failure and the manual `npm install -g <package>@latest` command for that package, and SHALL continue with the remaining setup steps rather than aborting

#### Scenario: Plugin not targeted skips CLI provisioning
- **WHEN** the setup script's target plugins do not include `powerbi`
- **THEN** the script SHALL skip Power BI CLI provisioning entirely
