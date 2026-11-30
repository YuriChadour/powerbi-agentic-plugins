## Why

Installed copies of this repository's skills and plugins are not identifiable. Nothing records which version of a skill a given install has, so it is not possible to tell whether a Codex, Copilot, or Claude Code install is current. Claude Code also keys installs by plugin version, so a skill change without a plugin version bump may not reach installed users. This change makes versions the record of "who has what" and gives a read-only way to check it.

## What Changes

- Every skill under `plugins/<plugin>/skills/<skill>/SKILL.md` carries `metadata.version` (semver). The version is bumped whenever the skill is added or its content changes.
- The owning plugin's version is bumped in the same change, in both `plugins/<plugin>/.claude-plugin/plugin.json` and its entry in `.claude-plugin/marketplace.json`. The two values must match.
- `scripts/list-skill-versions.ps1` is added as a read-only report. It compares repository versions with the Codex, Copilot, and Claude Code installs and shows plugin versions from the Claude Code registry.
- Codex-only copies that are not in the repository are listed under `powerbi (legacy)` and kept. They are not removed.
- `MEMORY.md` records the versioning rule (already applied).

Already applied in the working tree before this proposal. Recorded here as completed history, not as new work:
- Baseline `metadata.version: 0.1.0` added to 22 previously unversioned skills under `devops`, `fabric`, `powerbi`, and `spec-lifecycle`.
- Plugin version bumps: `devops` 0.2.0 → 0.2.1, `fabric` 0.2.0 → 0.2.1, `powerbi` 0.5.0 → 0.5.1, `spec-lifecycle` 0.1.0 → 0.1.1.
- `scripts/list-skill-versions.ps1` created.

**Out of scope:**
- The `skill-creator` plugin, which is vendored unmodified from upstream and is exempt from the version rule.
- Other marketplaces installed on this machine (`fabric-collection`, `power-bi-agentic-development`, `awesome-copilot`, `claude-plugins-official`). They are left as they are, and the listing script reports only this repository's marketplace.
- Removing any install. Reinstalling to refresh installed copies is a separate, user-initiated step.

## Capabilities

### New Capabilities
- `repository/skill-versioning`: skill and plugin version fields, the bump rule, version consistency between `plugin.json` and `marketplace.json`, and the read-only listing report.

### Modified Capabilities
<!-- None. No existing capability's requirements change. -->

## Impact

- Skill files: `metadata.version` on every non-vendored skill under `plugins/powerbi`, `plugins/fabric`, `plugins/devops`, and `plugins/spec-lifecycle`.
- Plugin manifests: `plugins/{powerbi,fabric,devops,spec-lifecycle}/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`.
- Scripts: `scripts/list-skill-versions.ps1` (new).
- Docs: `MEMORY.md` versioning rule.
- Installed copies in Codex, Copilot, and Claude Code are not modified by this change. They report STALE until reinstalled.
- `openspec/specs/powerbi/update-check-docs` reads `marketplace.json` versions; the version values it reads remain valid.
