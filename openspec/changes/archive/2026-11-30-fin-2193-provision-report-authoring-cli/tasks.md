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

- [x] 4.1 Diff `skills-for-fabric` `powerbi-authoring` content against `plugins/powerbi/skills/*`. Findings (upstream head `d80edb2`): every upstream skill exists locally and no upstream-only files were found. Local-only skills: check-updates, dax-data-quality, dax-test-framework, dax-unit-testing, paginated-report-authoring, powerbi-cicd, prep-powerbi-for-report-copilot, skill-merge-planner, sql-data-quality, tmdl. Content differs from upstream (expected after local merges and edits, not triaged line by line): powerbi-report-authoring 12 files, powerbi-report-design 8, semantic-model-authoring 8, powerbi-report-management 1 (SKILL.md), powerbi-report-planning 1 (SKILL.md). A line-by-line triage of whether local copies lag upstream CLI behavior is a separate follow-up ticket.

## 5. Verification

- [x] 5.1 Run `openspec validate fin-2193-provision-report-authoring-cli --strict`
- [x] 5.2 Real fresh-install test: uninstalled global `@microsoft/powerbi-report-authoring-cli` (0.1.4), ran `Install-ReportAuthoringCli` against real npm; it installed 0.5.0 and `powerbi-report-author --version` succeeded; a second run took the already-installed skip path. This exercised the function, not the full `setup-team-plugins.ps1` on a clean machine.
- [x] 5.3 Simulated scenarios against the extracted function: npm missing, already installed, missing then installed, installed but not on PATH, npm throws (5/5 pass)
- [x] 5.4 Existing repo tests: none cover the setup script, so none were run
- [x] 5.5 Tested CLI versions for the PR: `powerbi-report-author` 0.5.0 (fresh install), `powerbi-desktop` 0.1.2 (not reinstalled; npm latest is 1.1.0, so the installed bridge CLI is stale and setup never upgrades an existing install by design). Supply-chain/software-approval review is not done; policy name/number unknown.

## 6. Jira

- [x] 6.1 Update FIN-2193 with the PR link and findings from 4.1 (PR #53)
