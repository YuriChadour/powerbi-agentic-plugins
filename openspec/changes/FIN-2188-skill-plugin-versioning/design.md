## Context

See proposal.md - Why. Skills live in `plugins/<plugin>/skills/<skill>/SKILL.md`. Installs are created by the repository's installers and by Claude Code's plugin registry:

- Copilot copies plugins to `%USERPROFILE%\.copilot\installed-plugins\powerbi-agentic-plugins\<plugin>\`.
- Codex projects skills flat into `%USERPROFILE%\.codex\skills\<skill>\`.
- Claude Code records each install in `%USERPROFILE%\.claude\plugins\installed_plugins.json` with a plugin-level `version`, `installPath`, and `gitCommitSha`. The cache path is versioned.

Existing skills already declare `metadata.version` in some cases; the top-level `version:` form appears in upstream copies that are not in this repository.

## Architecture Diagram

```mermaid
flowchart TD
    A[Skill or plugin change] --> B[Bump metadata.version in SKILL.md]
    B --> C[Bump plugin.json and marketplace.json version together]
    C --> D[Commit]
    D --> E[Installers copy or project the plugin]
    E --> F1[Copilot installed-plugins]
    E --> F2[Codex skills folder]
    E --> F3[Claude Code plugin registry and cache]
    F1 --> G[scripts/list-skill-versions.ps1 read-only]
    F2 --> G
    F3 --> G
    G --> H[Status per skill: OK, STALE, NOT INSTALLED, UNVERSIONED]
```

## Goals / Non-Goals

**Goals:**
- Every non-vendored skill and its plugin expose a version that can be compared with installed copies.
- One command shows which installs are current.

**Non-Goals:**
- Changing how installers copy or project files.
- Automatically reinstalling stale copies.
- Enforcing version bumps in CI. This is a convention checked by review and the listing script.
- Managing other marketplaces or removing legacy Codex copies.

## Decisions

**Skill version lives in `metadata.version`, not a new top-level key.** It matches the shape already used by several repository skills, so no existing parser needs to change. Alternative considered: a sidecar `VERSION` file per skill. Rejected because it adds a second file that can drift from the skill it describes.

**The listing script reads both `metadata.version` and top-level `version:`.** The second form appears only in legacy Codex copies. Accepting both keeps those copies visible without changing them. Alternative: ignore top-level versions. Rejected because it would hide the legacy copies' versions.

**Plugin version is bumped with every skill bump.** Claude Code keys installs by plugin version, so a skill change under an unchanged plugin version may not reach installed users. Alternative: bump only the skill version. Rejected for that reason.

**Baseline `0.1.0` for previously unversioned skills.** Recorded as completed history in the proposal. Alternative: leave them unversioned and report `UNVERSIONED`. Rejected because it leaves the report unable to say anything about 22 skills.

**The script is PowerShell with `Set-StrictMode`.** It matches the repository's existing `.ps1` tooling and runs on the Windows machines where the installs live. It does not write files and does not invoke the installers.

**Installed copies are not modified by this change.** Reinstalling is a separate user action. Until then the report shows them as `STALE`, which is the intended signal.

## Risks / Trade-offs

- [Version bump forgotten in a change] → The listing script reports the mismatch as `STALE` once installed; review checks the bump rule in MEMORY.md.
- [Plugin version and marketplace version drift apart] → Verified by the scenario in the plugin-version requirement; no automatic check yet.
- [Claude Code registry format changes] → The script reads only `version`, `installPath`, and `gitCommitSha`, and treats missing fields as `-`.
- [Legacy Codex copies mistaken for repository skills] → They are labelled `powerbi (legacy)` in their own section.

## Migration Plan

No migration. Rollback is reverting the commit. Stale installs need a reinstall after the plugin version bump, which the user performs.

## Open Questions

None.
