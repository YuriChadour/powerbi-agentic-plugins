## Why

FIN-2193 made `setup-team-plugins.ps1` provision both Power BI CLIs, but only when a CLI is missing; an
existing install is never touched. On the reference machine that left `powerbi-desktop` at 0.1.2 while npm
latest is 1.1.0, and `powerbi-report-author` at 0.1.4 while latest is 0.5.0. The `powerbi-report-authoring`
skill already tells users to install `@latest`, so setup and the skill disagree and developers silently run
stale CLIs.

## What Changes

- `setup-team-plugins.ps1`: both CLI installers run `npm install -g <package>@latest` on every run when the
  `powerbi` plugin is targeted (idempotent; a no-op when already current), instead of skipping when the
  command already resolves. Report the resulting version.
- Replace the two near-identical installers with one shared helper; `Install-ReportAuthoringCli` and
  `Install-DesktopBridgeCli` stay as thin wrappers so call sites do not change.
- If the upgrade fails but a previously installed CLI still resolves, warn that it may be out of date and
  continue (non-fatal), rather than reporting the CLI as missing.
- `DEVELOPER_SETUP.md` and the script header: say setup installs or upgrades both CLIs to the latest release.
- Bump the `powerbi` plugin version (`.claude-plugin/marketplace.json`).

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `powerbi/dev-environment-provisioning`: the "Power BI CLI Provisioning" requirement changes from
  install-if-missing to ensure-latest for both CLIs.

## Impact

- Code: `setup-team-plugins.ps1`, `DEVELOPER_SETUP.md`, `.claude-plugin/marketplace.json`.
- Behavior: every setup run now contacts the npm registry for two packages and may upgrade a CLI across a
  major version (bridge 0.1.2 -> 1.1.0). Offline or blocked-registry runs fall back to warn-and-continue.
- Risk: `@latest` can introduce breaking CLI changes. Mitigation: the bridge 1.1.0 command surface
  (`status`, `manifest`, `open`, `reload`, `screenshot`, `screenshot-all`) was checked against the skill's
  documented usage; supply-chain/software-approval review of the packages remains open.
- Not affected: existing installs of other tools.
