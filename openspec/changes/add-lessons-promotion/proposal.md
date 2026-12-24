<!-- DRAFT for review. Depends on add-agent-grounding-guidance. -->

## Why

`add-agent-grounding-guidance` keeps lessons in each repository under the `MEMORY.md` Lessons section, reviewed in each repo's PRs. Lessons that apply to every Power BI or Fabric repo stay trapped in the repo where the correction happened, so other repos and teammates repeat the same mistake. A periodic, reviewed promotion step moves generic lessons into the central `shared-lessons.md`, which that change already delivers to Claude Code, Codex and Copilot.

## What Changes

- Add a `promote-lessons` skill in the `agent-grounding` plugin. It reads the lessons files of a configured set of repos, proposes generic lessons for promotion with their sources, and after the developer approves opens a PR to this repo that updates `plugins/agent-grounding/assets/shared-lessons.md`.
- Promotion criteria: the lesson is generic (no repo paths, table, measure, report or project names) and appears in two or more repos, or the developer marks it as cross-repo. Repo-specific lessons stay in their repo.
- Before proposing, the skill runs the sensitive-content scan and checks for duplicates and contradictions against `grounding-rules.md` and existing shared lessons.
- After the PR merges, the skill proposes adding `(promoted YYYY-MM-DD)` to the source lines, through a PR or a patch per source repo, so the existing prune skill removes them later.
- Promotion is developer-driven: a developer runs the skill and approves each promotion. There is no scheduled or automatic run.

## Capabilities

### New Capabilities

- `repository/lessons-promotion`: How lessons are collected across repos, which ones qualify for promotion, the approval and PR flow into `shared-lessons.md`, and how source lines are marked promoted.

### Modified Capabilities

<!-- None. repository/agent-grounding is still a pending change; it already defines the lesson format, the promoted marker and shared-lessons delivery. -->

## Impact

- New skill under `plugins/agent-grounding/skills/promote-lessons/`.
- New repo list file `plugins/agent-grounding/lessons-sources.json` (repo URL and branch per entry).
- Reads other repos (git clone/fetch or `gh`); writes only through PRs.
- Privacy: lessons cross repo boundaries, so the content scan and developer approval are mandatory. No credentials are stored in the repo list or the skill.
