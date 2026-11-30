## 1. Setup script

- [x] 1.1 Add `Install-ReportAuthoringCli` to `setup-team-plugins.ps1`, mirroring `Install-DesktopBridgeCli` (npm check, `powerbi-report-author` already-installed check, `npm install -g @microsoft/powerbi-report-authoring-cli`, PATH verification, non-fatal warnings)
- [x] 1.2 Call it inside the `powerbi` plugin block next to `Install-DesktopBridgeCli`
- [x] 1.3 Update the script's header/help text that mentions the bridge CLI to name both CLIs

## 2. Docs and skill

- [x] 2.1 Update `DEVELOPER_SETUP.md` (line ~65) to state setup installs both CLIs
- [x] 2.2 Update `powerbi-report-authoring/SKILL.md` CLI Setup: `@latest` for both packages (the `--version` checks for both commands already existed)
- [x] 2.3 Search for Codex/Copilot copies or other docs repeating the install line and align them (none found; `references/powerbi-desktop.md` is bridge-specific and intentionally unchanged)

## 3. Versioning

- [x] 3.1 Bump `metadata.version` on the edited skill (0.4.0 -> 0.4.1)
- [x] 3.2 Bump the `powerbi` plugin version (0.5.0 -> 0.5.1). On `DEV` the version lives only in the `.claude-plugin/marketplace.json` entry; there is no `plugin.json` for `powerbi` to keep in sync. FIN-2188 also bumps this to 0.5.1, so expect a trivial conflict when both merge.

## 4. Drift review

- [ ] 4.1 Diff `skills-for-fabric` `powerbi-authoring` content against `plugins/powerbi/skills/*` and record findings in the PR description (separate tickets for large items)

## 5. Verification

- [x] 5.1 Run `openspec validate fin-2193-provision-report-authoring-cli --strict`
- [ ] 5.2 Run the full setup script on a clean machine where `powerbi-report-author` is absent (not done: this machine already has both CLIs installed; only the already-installed path was confirmed live, `powerbi-report-author` 0.1.4 and `powerbi-desktop` 0.1.2)
- [x] 5.3 Simulated scenarios against the extracted function: npm missing, already installed, missing then installed, installed but not on PATH, npm throws (5/5 pass)
- [x] 5.4 Existing repo tests: none cover the setup script, so none were run
- [ ] 5.5 Record tested CLI versions in the PR; note supply-chain review status

## 6. Jira

- [ ] 6.1 Update FIN-2193 with the PR link and findings from 4.1
