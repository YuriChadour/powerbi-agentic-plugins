# Project Memory

> Repository memory pointer: `/memories/repo/` should reference only this
> file for durable project facts. Route records and local session state remain
> in their own records.

## Cold-start orientation

This repository is a Microsoft Fabric development plugin collection organized
as **plugins → agents → skills**. Plugins live under `plugins/` and are grouped
by workload. Shared implementation guidance lives in `common/`; durable route
records live in `openspec/changes/`, Power BI `specs/`, and
`TROUBLESHOOTING.md`.

Use the repository `AGENTS.md` for operating constraints and
`DEVELOPER_SETUP.md` for setup and deployment. Use the relevant plugin skill
before changing a Fabric, Power BI, DevOps, or migration artifact. Preserve
parameterization, externalize secrets, and validate generated definitions
before handoff.

## Durable project conventions

- **Hard rule — OpenSpec authority:** OpenSpec is authoritative. Implementation sessions are execution sessions, not architecture sessions. Do not add capabilities, abstractions, refactors, utilities, validation frameworks, or architectural changes that are not required by the approved OpenSpec. Report potentially valuable out-of-scope improvements separately only after completing the requested work; do not implement them.
- **Hard rule — requirement mapping:** Before modifying code, map every planned code change to a specific approved OpenSpec requirement. If a change cannot be mapped to a requirement, do not make it.
- Draw diagrams vertically, with the primary flow running from top to bottom.
- `C:\Development\Glasslake CICD` is the Power BI CI/CD proof-of-concept
  project; `C:\Development\Analytics Reporting` is the Fabric data-engineering
  CI/CD proof-of-concept project. Treat both as read-only references when
  developing reusable plugin skills, scripts, and templates; do not modify
  either project unless the user explicitly requests it.
- `C:\Development\Servicing Oversight` is the second Fabric CI/CD adopter
  (read-only reference). Its `TROUBLESHOOTING.md` records the live failures
  that `fabric-cicd` must prevent; its `cicd/fabric/` holds the live-proven
  fixes (Copy Jobs, connection bindings, SQL endpoint rule, per-branch triggers).
- CI/CD skills are script-driven: the user supplies minimal inputs, a plan
  script writes a reviewable `SETUP.md` and setup file, the user approves, and
  scripts execute. Missing values are asked for, never guessed; generated
  files are never hand-edited.
- Fabric work follows Bronze → Silver → Gold medallion boundaries, with Delta
  Lake tables for Lakehouse storage.
- Power BI new-report work follows approved business planning, canonical
  architecture, then explicit implementation. Existing report, semantic-model,
  and management work may use their specialist routes directly.
- Jira work is user-routed after branch setup. Jira metadata is context only;
  it is not an architectural classification.
- Investigations use one ticket section in `TROUBLESHOOTING.md`, preserve
  evidence and blockers, and extract confirmed reusable guidance separately.
- `MEMORY.md` contains only durable, vendor-neutral facts that a new harness
  can understand without conversation history. It never contains ticket
  status, active changes, branches, or next steps.
- Skill versioning: every skill's `SKILL.md` carries `metadata.version`
  (semver). Bump it whenever a skill is added or its content changes, so
  installed copies can be told apart from the repository. In the same change,
  bump the owning plugin's version in `plugins/<plugin>/.claude-plugin/plugin.json`
  and in its entry in `.claude-plugin/marketplace.json`; the two must match
  (vendored plugins such as `skill-creator` are exempt). Claude Code keys
  installs by plugin version, so a skill change without a plugin bump may not
  reach installed users. Verify with
  `scripts/list-skill-versions.ps1`, which is read-only and compares the
  repository with the Codex, Copilot, and Claude Code installs.

## Agent adapter conventions

- Agent adapters packaged into shared harness directories require globally
  unique names and filenames across all plugins.
- Adapter parity checks normalize line endings and trailing whitespace before
  comparing developer instructions.
- Cross-platform process launchers must resolve executable paths before process
  startup when the host cannot resolve shell shims reliably.
- User-owned profile entries are preserved; repository-managed projections may
  report stale conflicts for explicit cleanup rather than deleting unrelated
  configuration.

## Record roles and recovery

| Record | Role | Tracked |
|---|---|---|
| `MEMORY.md` | Durable, vendor-neutral project facts | yes |
| `SESSION_RESUME.md` | Last commit, validation, current state, next resume point | no |
| `TROUBLESHOOTING.md` | Investigation history and shared reusable guidance | yes |
| Route recovery record | Planned work and progress markers | yes |
| Jira | Ticket status and findings comments | external |

Route recovery records are the Power BI `specs/<JIRA>-<slug>/` folder, the
Fabric `openspec/changes/<JIRA>-<slug>/` change, or the matching ticket section
in `TROUBLESHOOTING.md`. Agents update those records as work completes;
`SESSION_RESUME.md` is convenient but never required for recovery.

## End-of-session workflow

Run `scripts/end-session.ps1` with the active OpenSpec change and the exact
publishable files. It validates OpenSpec and whitespace, reports unchecked
tasks without marking them complete, stages only `MEMORY.md`, declared files
under the active OpenSpec change, and an explicitly selected Power BI
`specs/<JIRA>-<slug>/` recovery folder, then commits. Use `-ResumePath` only
for the local handoff; it is ignored, never staged, and is updated after the
commit before push, Jira-comment, or PR handling.

If no publishable changes are staged, the script reports that no publishable
handoff changes exist and exits without committing. After the commit, offer
the Jira summary comment and PR independently according to the Jira workflow.

## Recording lessons

Propose one generic lesson after a correction. Record it in the Lessons section
after the user confirms. Use the format `- [YYYY-MM-DD] [area] text`, with an
area of dev, model, dax, pbir, report, fabric, devops, or other. Exclude client
data, positions, credentials, and non-public firm information. Use the
`prune-lessons` skill to review entries. A `(promoted YYYY-MM-DD)` suffix records
that a reviewed lesson was copied into shared guidance.

## Lessons

- [2026-12-24] [dev] Before introducing a new repository guidance file, check existing memory conventions and define a single authoritative home for overlapping content.
