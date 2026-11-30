## Context

`setup-team-plugins.ps1` already provisions per-user tooling when the `powerbi` plugin is targeted
(`Install-Uv`, `Install-DesktopBridgeCli`, `Install-AdomdClient`; call site around line 1777-1780). Only the
bridge CLI is installed from the pair the `powerbi-report-authoring` skill needs. Upstream
`skills-for-fabric` ships no CLI source; both tools are published npm packages, so "missing" means
"not provisioned", not "not vendored".

## Architecture Diagram

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TD
    A[setup-team-plugins.ps1] --> B{powerbi plugin targeted?}
    B -- no --> Z[skip CLI provisioning]
    B -- yes --> C[Install-ReportAuthoringCli]
    B -- yes --> D[Install-DesktopBridgeCli]
    C --> E{npm on PATH?}
    D --> E
    E -- no --> W[warn + manual npm command, continue]
    E -- yes --> F{command already resolvable?}
    F -- yes --> G[report present, skip]
    F -- no --> H[npm install -g package]
    H --> I{command resolvable now?}
    I -- yes --> J[report version]
    I -- no --> W
```

## Decisions

1. **Mirror, do not generalize (for now).** Add `Install-ReportAuthoringCli` as a sibling of
   `Install-DesktopBridgeCli`. Rationale: smallest reviewable change, same non-fatal contract. A shared
   `Install-NpmCli -Package -Command` helper is cleaner, but refactoring the working bridge installer is
   scope creep; revisit if a third CLI appears. Alternative considered: refactor both now (rejected).
2. **No pinning in the setup script.** Fresh installs take the registry's latest, matching how the bridge
   CLI is handled and upstream's `@latest` guidance. Existing installs are not auto-upgraded by setup
   (user-initiated). Pinning is deferred until a compatibility break is observed.
3. **Skill guidance uses `@latest` plus `--version` checks**, aligned to upstream, so the skill is
   self-sufficient when the setup script was not used.
4. **Non-fatal everywhere.** Matches the existing `uv`/ADOMD requirements: a failed CLI install warns and
   continues.
5. **Versioning.** Bump `metadata.version` on the edited skill and the `powerbi` plugin version in its
   `plugin.json` and the `.claude-plugin/marketplace.json` entry (values must match). FIN-2188's
   enforcement script is not on `DEV` yet, so the match is checked manually.

## Risks / Trade-offs

- **Supply chain**: a new global npm dependency. Mitigation: Microsoft-published scope; review against
  firm software-approval policy before rollout (policy not identified here).
- **Unverified license/provenance** of the package; verify before merge.
- **`@latest` drift**: a future breaking CLI release can break the skill. Mitigation: note in tasks to
  record tested versions (report-authoring 0.1.4, desktop-bridge 0.1.2) in the PR.
- **Windows PATH refresh**: a newly installed global npm command may not resolve until the shell restarts;
  handled by the warning scenario.

## Open Questions

- Does firm policy require an approved-package list or version pin for global npm installs?
- Are there Codex/Copilot-specific copies of the skill (e.g. under `.agents/` or `.github/`) that also need
  the CLI Setup update? Confirm by search during implementation.
