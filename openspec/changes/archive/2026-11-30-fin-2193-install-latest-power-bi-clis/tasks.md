## 1. Setup script

- [x] 1.1 Add shared `Install-NpmGlobalCli` helper to `setup-team-plugins.ps1` (npm check, `npm install -g <pkg>@latest` every run, PATH verification, version report, warn-and-continue; "may be out of date" warning when the install fails but an older command resolves). Failure is detected via `$LASTEXITCODE` because a failing native `npm` does not throw in PowerShell.
- [x] 1.2 Reduce `Install-ReportAuthoringCli` and `Install-DesktopBridgeCli` to thin wrappers over the helper (names and call sites unchanged)
- [x] 1.3 Update the script header text to say both CLIs are installed or upgraded to the latest release

## 2. Docs and versioning

- [x] 2.1 Update `DEVELOPER_SETUP.md` to say setup installs or upgrades both CLIs to the latest release
- [x] 2.2 Bump the `powerbi` plugin version in `.claude-plugin/marketplace.json` (0.5.1 -> 0.5.2)

## 3. Verification

- [x] 3.1 `openspec validate fin-2193-install-latest-power-bi-clis --strict` passes
- [x] 3.2 Simulated scenarios against the helper (all pass): npm missing, missing then installed, outdated then upgraded, already current, installed but not on PATH, upgrade fails with older install present, install fails with none present, npm throws; plus wrapper package-name checks
- [x] 3.3 Real tests against npm: reinstalled bridge at 0.1.2, ran `Install-DesktopBridgeCli` -> "upgraded (0.1.2 -> 1.1.0)"; re-run -> "already at latest (1.1.0)"; report-authoring wrapper -> already at latest (0.5.0); unreachable registry with an install present -> warns "may be out of date", returns true, version unchanged
- [x] 3.4 Both CLIs at npm latest (`powerbi-desktop` 1.1.0, `powerbi-report-author` 0.5.0). All `powerbi-desktop` subcommands the skill documents (`status`, `open`, `reload`, `manifest`, `screenshot`, `screenshot-all`) exist in 1.1.0; flags were not exhaustively verified.

## 4. Close out

- [x] 4.1 Archive the OpenSpec change (syncs the MODIFIED requirement)
- [ ] 4.2 Update FIN-2193 with the findings (pending: not yet pushed or PR'd)
