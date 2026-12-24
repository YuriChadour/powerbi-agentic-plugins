## Purpose

Defines how generic lessons from per-repo lessons files are collected, approved and promoted into the shared lessons file of the `agent-grounding` plugin.

## ADDED Requirements

### Requirement: Lessons are collected from a configured set of repos
The `promote-lessons` skill SHALL read only the `## Lessons` section of root `MEMORY.md` from the default branch of each configured repo, SHALL NOT run code from those repos, and SHALL report any repo it could not read. A missing Lessons section contains no candidates. Source marking SHALL edit only approved lines within that section.

#### Scenario: Repo unreadable
- **WHEN** a configured repo cannot be read
- **THEN** the skill names it as NOT READ and continues with the others

#### Scenario: Malformed lines
- **WHEN** a lessons file contains lines that do not match the lesson format
- **THEN** those lines are listed and not considered for promotion

### Requirement: Only generic, multi-repo, safe lessons are proposed
A lesson SHALL be proposed for promotion only if it contains no repo-specific names, passes the sensitive-content scan, and appears in two or more repos or is marked cross-repo by the developer. A lesson that duplicates or contradicts the grounding rules or an existing shared lesson SHALL NOT be promoted until the developer decides.

#### Scenario: Single-repo lesson
- **WHEN** a generic lesson appears in only one repo and is not marked cross-repo
- **THEN** it is not proposed

#### Scenario: Repo-specific name
- **WHEN** a lesson mentions a repo path, table, measure, report or project name
- **THEN** it is not proposed, and the skill says why

#### Scenario: Contradiction
- **WHEN** a candidate conflicts with a rule or a shared lesson
- **THEN** the skill quotes both and asks the developer which wins

### Requirement: Promotion is approved and delivered by pull request
The skill SHALL show every proposed shared lesson with its source lines, SHALL change nothing before the developer approves, and SHALL deliver approved promotions as one pull request to this repository that changes only the shared lessons file. Each promoted lesson SHALL keep the lesson format and record its sources. The shared lessons length cap SHALL hold after the change.

#### Scenario: No approval
- **WHEN** the developer does not approve
- **THEN** no file is changed and no pull request is opened

#### Scenario: Cap exceeded
- **WHEN** approved promotions would exceed the length cap
- **THEN** the skill proposes which shared lessons to retire before opening the pull request

### Requirement: Source lines are marked promoted with per-repo approval
After the promotion pull request merges, the skill SHALL propose, for each source repo, adding `(promoted YYYY-MM-DD)` to the promoted source lines, and SHALL push or open a pull request to a repo only with explicit approval for that repo.

#### Scenario: Marking declined for a repo
- **WHEN** the developer declines marking for a repo
- **THEN** that repo is not changed and the skill reports it as unmarked
