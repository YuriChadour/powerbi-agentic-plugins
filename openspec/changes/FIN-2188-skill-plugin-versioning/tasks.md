## 1. Completed history (applied before this proposal)

- [x] 1.1 Add `metadata.version: 0.1.0` to the 22 non-vendored skills that had no version under `plugins/devops`, `plugins/fabric`, `plugins/powerbi`, and `plugins/spec-lifecycle`; verify with `git diff --numstat` showing only two added lines per file
- [x] 1.2 Bump plugin versions devops 0.2.1, fabric 0.2.1, powerbi 0.5.1, spec-lifecycle 0.1.1 in each `plugin.json` and in `marketplace.json`; verify the two values match per plugin with `scripts/list-skill-versions.ps1`
- [x] 1.3 Add the skill and plugin versioning rule to `MEMORY.md` under durable project conventions; verify by reading the bullet
- [x] 1.4 Create `scripts/list-skill-versions.ps1` as a read-only report; verify by running it and confirming OK, STALE, UNVERSIONED, and legacy output

## 2. Validation

- [x] 2.1 Run `openspec validate FIN-2188-skill-plugin-versioning --strict` and resolve any reported issue in the proposal, specs, or design; verified: command reports "is valid" with exit 0

## 3. Handoff

- [x] 3.1 Commit the versioning changes and this change directory after user approval; verified: committed as badd721 on feature/FIN-2188-skill-plugin-versioning, with the staged set reviewed before commit
- [ ] 3.2 Reinstall the `powerbi-agentic-plugins` plugins in each target the user uses (Copilot, Codex, Claude Code) so installed copies pick up the new versions; verify by re-running `scripts/list-skill-versions.ps1` and confirming no STALE rows for repository skills
