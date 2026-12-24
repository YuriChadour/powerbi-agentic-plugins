## Context

`add-agent-grounding-guidance` defines:
- the `## Lessons` section of per-repo `MEMORY.md` with lines `- [YYYY-MM-DD] [area] text`, optionally ending `(promoted YYYY-MM-DD)`;
- `plugins/agent-grounding/assets/shared-lessons.md`, shipped empty and delivered after the rules to every harness, with a length cap (about 30 lessons) and a sensitive-content scan;
- a `prune-lessons` skill that removes promoted lines after approval.

This change adds the step that fills `shared-lessons.md`. It must be implemented after that change lands.

## Goals / Non-Goals

**Goals:**
- Generic lessons from several repos reach every harness through one reviewed file.
- Every promotion is traceable to its source lines and approved by the developer who runs the promotion.

**Non-Goals:**
- Automatic promotion without review.
- Promoting lessons into `grounding-rules.md` (rules change only through normal PRs).
- Scheduled or automatic promotion (Claude Code `/schedule`, CI). Promotion is developer-driven only (decided 2026-12-04).

## Decisions

### D1. Developer-driven skill
`promote-lessons` runs when a developer asks, and that developer approves each promotion. Judging whether a lesson is generic needs a model and a human check, which a pure CI script cannot do well. Rejected: Claude Code `/schedule` (cloud task opening a PR monthly) and a scheduled CI job; both remove the developer from the decision.

### D2. Repo discovery
A list file in this repo, `plugins/agent-grounding/lessons-sources.json`, names each source repo (URL and branch). It is explicit and changed through PRs like any other file (decided 2026-12-04). Rejected: GitHub topic or org search via `gh`; less upkeep, but it can pick up repos nobody intended.

The skill reads only the `## Lessons` section of root `MEMORY.md` from each repo's default branch through `gh` or a shallow fetch. It never runs code from those repos.

### D3. Promotion criteria
A candidate lesson must:
1. match the line format;
2. contain no repo-specific names (paths, tables, measures, reports, projects) by a pattern check, confirmed by the developer;
3. appear, by meaning, in two or more repos, or be marked cross-repo by the developer;
4. pass the sensitive-content scan;
5. not duplicate or contradict `grounding-rules.md` or an existing shared lesson. A contradiction is shown with both lines quoted and is not promoted until the developer decides.

Near-duplicates across repos are merged into one wording; the proposal shows every source line.

### D4. Output
One PR to this repo that changes only `shared-lessons.md`. Each promoted lesson keeps the format, uses the promotion date, and is followed by a source comment (`<!-- from: repoA, repoB -->`). If the cap would be exceeded, the skill proposes which shared lessons to retire first.

### D5. Marking sources
After the PR merges, the skill proposes, per source repo, a change that adds `(promoted YYYY-MM-DD)` to the source lines, as a PR or a patch for that repo's owner. Nothing is pushed to another repo without explicit approval for that repo.

## Risks / Trade-offs

- [Cross-repo leakage of client or firm data] → Content scan, generic-name check, developer approval, PR review.
- [Shared lessons grow and dilute attention] → Length cap, retire-first proposal, existing prune skill on `shared-lessons.md`.
- [Wrong generalization] → Two-repo threshold and developer approval; PR review can reject.
- [Access to other repos] → Uses the developer's existing `gh` login; no stored credentials.

## Open Questions

- None.
