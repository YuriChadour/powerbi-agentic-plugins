## Why

The `powerbi-report-authoring` skill was merged from `skills-for-fabric` and depends on two npm CLIs:
`@microsoft/powerbi-report-authoring-cli` (`powerbi-report-author`) and
`@microsoft/powerbi-desktop-bridge-cli` (`powerbi-desktop`). Our team setup script
(`setup-team-plugins.ps1`) and `DEVELOPER_SETUP.md` provision only the desktop bridge CLI, so a developer
who follows setup ends up with a skill whose primary authoring CLI is missing (FIN-2193).

## What Changes

- `setup-team-plugins.ps1`: add `Install-ReportAuthoringCli`, mirroring `Install-DesktopBridgeCli`
  (npm presence check, already-installed check, non-fatal on failure, PATH verification), invoked
  whenever the `powerbi` plugin is targeted.
- `DEVELOPER_SETUP.md`: document that setup installs both CLIs.
- `powerbi-report-authoring` skill, CLI Setup section: install both CLIs with `@latest`, and add
  `--version` PATH checks for `powerbi-report-author` and `powerbi-desktop`.
- Bump `metadata.version` on the changed skill and the `powerbi` plugin version (`plugin.json` and the
  `marketplace.json` entry, which must match).
- Record a drift diff of the remaining `skills-for-fabric` powerbi-authoring content (findings only;
  large items become separate tickets).

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `powerbi/dev-environment-provisioning`: add a requirement that setup provisions both Power BI CLIs
  (report authoring and desktop bridge) without administrator rights and without failing the run.

## Impact

- Code: `setup-team-plugins.ps1`, `DEVELOPER_SETUP.md`,
  `plugins/powerbi/skills/powerbi-report-authoring/SKILL.md`, `plugins/powerbi/.claude-plugin/plugin.json`
  and the matching `marketplace.json` entry (exact paths confirmed during implementation).
- Dependencies: adds a global npm install of a Microsoft-published package. Review against firm
  software-approval and supply-chain policy before rollout (policy name/number unknown; confirm with the
  authoritative source). Package license terms are not yet verified.
- Not affected: existing installs (reinstalling is user-initiated), other marketplaces.
