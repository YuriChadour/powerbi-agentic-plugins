<!-- DRAFT for review. Items marked FILL need your decision. -->

## Why

Agents working in this repo and in repos built from it (Power BI, Fabric, DevOps) drift from the real model, report, or tool output: they assume instead of verifying, make sweeping edits, claim success without checking, and repeat corrected mistakes. The Pareto Analysis build (background of FIN-2205) showed the cost: behaviour that was discoverable from the existing report and model was guessed instead.

Firm policy rules (outputs are drafts, cite policy, do not invent firm facts, confirm before write actions) are already delivered to Claude sessions centrally by the Bayview Claude organization instructions. They are generic and do not tell an agent how to develop or how to ground an answer. This change covers only that missing layer: development behaviour and answer grounding.

The public repo `YuriChadour/claude-5min-workout` (v0.3.1, MIT, authored by Brian Julius) packages the generic half: Karpathy-style behavioural rules, a self-learning "Lessons" loop with an approval-gated prune skill, and SessionStart hooks. It is Claude-Code-only and writes to the user's global `~/.claude/CLAUDE.md`. This repo already ships to Claude Code, Codex and Copilot, so grounding guidance should ship the same way: one source, and an honest statement of what each harness delivers and enforces.

## What Changes

- Add a single-source grounding rule file (`grounding-rules.md`) with two sections:
  - **Development behaviour** (adapted from the workout's `karpathy-rules.md`, with attribution): ask when ambiguous, minimal surgical changes, define and run a success check, read before writing, report failures and skips.
  - **Answer grounding** (repo-specific): verify model facts with `powerbi-modeling-mcp`, `fabriciq` or TMDL; read PBIR and validate with the `powerbi-report-author` CLI; verify rendered reports with the `powerbi-desktop` Desktop Bridge CLI (reload and screenshot) or report "not verified"; run DAX instead of reading it; follow the owning skill; label claims verified (with source) or assumed; use Microsoft Learn for platform behaviour. Exact commands stay in the owning skills.
- Firm or org policy rules are **not** part of the rule file and must not be contradicted by it.
- Deliver the rules per harness by its best always-on mechanism:
  - Claude Code: a `SessionStart` hook in the new `agent-grounding` plugin prints the rule file into session context. No user file is edited.
  - Codex and Copilot: an installer-owned, marker-delimited block in the user-level instruction file, with backup, manifest hash and idempotent re-run.
- Add a project-scoped lessons loop (adapted from the workout's `self-learning.md` and `prune-lessons`): on correction the agent proposes a one-line generic lesson and writes it to a repo lessons file only after the user confirms. Lessons are reviewed in PRs and never hold credentials or client data.
- Lesson lines use a fixed, parseable format (`- [YYYY-MM-DD] [area] text`) and a `(promoted YYYY-MM-DD)` marker, so a later cross-repo promotion job can read them reliably. The prune skill removes promoted lines.
- Add an empty `shared-lessons.md` next to the rule file. It is delivered with the rules to every harness and covered by the same parity checks. Populating it from repo lessons is the follow-up change `add-lessons-promotion`.
- Add a Claude-Code `SessionStart` lessons nudge. Hooks are offline and non-blocking.
- Add validation: delivered rules match the source per harness, hook safety (no network API calls), no secret-like content in lessons.
- Remove the existing hand-copied, drifted `powerbi-agentic-plugins:start` block from user `~/.claude/CLAUDE.md`, with a backup and a notice in the setup summary. Nothing else in that file is touched.
- Explicitly **not** adopted: the auto-fetching changelog hook (conflicts with "update checks only on explicit request" and adds a network call), the bundled `es.exe` Everything binary, the third-party claude-hud status line. See design.

## Capabilities

### New Capabilities

- `repository/agent-grounding`: The grounding rule set and its scope, its single source, per-harness delivery and ownership, the project-scoped lessons loop and prune workflow, hook behaviour, and validation.

### Modified Capabilities

- `codex-team-setup`: "Setup supports repeatable target-scoped updates and recovery" gains the managed grounding block in Codex and Copilot user instruction files (backup, hash ownership, conflict reporting).
- `repository/claude-compatibility`: "Setup script installs for Claude Code" gains the `agent-grounding` plugin with its hooks, and removal (with backup and notice) of the legacy hand-copied CLAUDE.md block.

Delta spec files for both are not yet created (see tasks 1.3).

## Impact

- New plugin `agent-grounding` under `plugins/`, listed in `.claude-plugin/marketplace.json`.
- `setup-team-plugins.ps1`, `scripts/claude-projection.ps1`, `scripts/validate-codex-*.ps1`, `scripts/test-claude-compatibility.ps1`, `scripts/test-setup-team-plugins.ps1`.
- `AGENTS.md`, `COMPATIBILITY.md`, `README.md` and project `CLAUDE.md` get a short pointer; no domain guidance is duplicated.
- Privacy: the lessons file is committed text and must not hold client, position, credential or non-public firm data.
- Licensing: reused text carries the workout repo's MIT notice and attribution.
