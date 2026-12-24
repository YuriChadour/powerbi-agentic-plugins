## Purpose

Defines how a single set of agent grounding rules (development behaviour and answer grounding) and a project-scoped lessons loop are delivered to Claude Code, Codex and Copilot, what each harness delivers and enforces, and how delivery is validated.

## ADDED Requirements

### Requirement: Grounding rules have one source and a fixed scope
The repository SHALL keep the grounding rules in one source file inside the catalog. Every harness delivery SHALL be generated from or byte-compared against that file, and SHALL NOT be a separately maintained rewrite. The rules SHALL cover development behaviour (asking when ambiguous, minimal and surgical changes, defining and running a success check before reporting success, reading existing code before writing, reporting failures and skips) and answer grounding (verifying model facts with the modeling MCP, `fabriciq` or TMDL; reading PBIR and validating it with `powerbi-report-author`; verifying rendered report changes with `powerbi-desktop` reload and screenshot review or reporting them as not verified; checking DAX by executing it; following the owning skill; labelling claims as verified with a source or assumed). The rules SHALL name tools and required checks and SHALL NOT duplicate commands documented in skills. The rules SHALL NOT restate firm or organization policy and SHALL NOT instruct the agent to change files without the confirmation the organization instructions require. Reused text SHALL retain attribution and the original MIT notice.

#### Scenario: Delivery matches source
- **WHEN** validation compares a harness delivery with the source rule file
- **THEN** the rule text is identical after line-ending and trailing-whitespace normalization, or validation fails and names the harness

#### Scenario: Out-of-scope content
- **WHEN** the rule file is reviewed or validated
- **THEN** it contains no firm policy section and stays within the length cap

#### Scenario: Desktop Bridge unavailable
- **WHEN** an agent following the rules changes a report and `powerbi-desktop` cannot connect to Desktop
- **THEN** the agent reports the rendered result as not verified instead of claiming it is correct

#### Scenario: Attribution present
- **WHEN** the rule file or lessons skill contains text adapted from `claude-5min-workout`
- **THEN** the repository includes the upstream MIT notice and author attribution

### Requirement: Rules are delivered to each harness without overwriting user content
For Claude Code, the `agent-grounding` plugin SHALL deliver the rules through a `SessionStart` hook that prints the source file, and SHALL NOT add content to a user instruction file; the only permitted change is removing the legacy block described below. For Codex and Copilot, the installer SHALL deliver the rules as a block between `<!-- BEGIN powerbi-agentic-plugins: grounding -->` and `<!-- END powerbi-agentic-plugins: grounding -->` in the harness's user-level instruction file. It SHALL back up the file before the first change, record the file, backup and a hash of the written block in the harness manifest, be idempotent on re-run, update only its own block, and SHALL NOT alter content outside the markers. A harness target that is not selected SHALL NOT be written.

#### Scenario: Claude session start
- **WHEN** a Claude Code session starts with the `agent-grounding` plugin enabled
- **THEN** the rule text is added to the session context and no user instruction file is modified

#### Scenario: Claude plugin disabled
- **WHEN** the `agent-grounding` plugin is disabled or uninstalled
- **THEN** the rules are no longer delivered and no residue remains in user files

#### Scenario: First install for Codex or Copilot
- **WHEN** setup runs for Codex or Copilot and no managed block exists
- **THEN** a backup is created, the block is added, the manifest records its hash, and the summary lists the file and backup path

#### Scenario: Re-run with unchanged source
- **WHEN** setup runs again and the block already matches the source
- **THEN** no file is changed and no new backup is created

#### Scenario: Source changed
- **WHEN** setup runs after the source rules changed and the block still matches the manifest hash
- **THEN** only the content between the markers is replaced and the manifest hash is updated

#### Scenario: User edited inside the block
- **WHEN** the managed block content differs from the manifest hash and `-Force` is not given
- **THEN** setup reports a conflict and leaves the file unchanged

#### Scenario: Malformed markers
- **WHEN** a BEGIN marker has no matching END marker, or markers repeat
- **THEN** setup fails before writing and leaves the file unchanged

#### Scenario: Unselected harness
- **WHEN** setup runs with `-Target Codex`
- **THEN** no Claude Code or Copilot file is written

#### Scenario: Legacy hand-copied block
- **WHEN** setup runs for Claude and the user `~/.claude/CLAUDE.md` contains a `<!-- powerbi-agentic-plugins:start -->` block
- **THEN** setup backs up the file, removes only the text between and including the two markers, and the summary states the removal and the backup path

#### Scenario: Legacy block with malformed markers
- **WHEN** the start marker has no matching end marker, or either marker repeats
- **THEN** setup reports the block and leaves the file unchanged

#### Scenario: No legacy block
- **WHEN** setup runs for Claude and the file has no legacy block or does not exist
- **THEN** the file is not touched and no backup is created

### Requirement: Delivery and enforcement are reported per harness
For each harness the setup summary SHALL state how the rules are delivered. Claude Code SHALL be reported as delivered by hook. Codex and Copilot SHALL be reported as instructions only. No summary SHALL describe agent compliance with the rules as enforced.

#### Scenario: Codex or Copilot target
- **WHEN** setup completes for Codex or Copilot
- **THEN** the summary reports "instructions only, not enforced" for that harness

#### Scenario: Claude Code target
- **WHEN** setup completes for Claude Code
- **THEN** the summary lists the installed hooks, states that they guarantee delivery but not compliance, and says how to disable them

### Requirement: Lessons are project-scoped, confirmed and reviewed
When the user corrects an agent, the agent SHALL propose a one-line generic lesson for the `## Lessons` section of root `MEMORY.md`, and SHALL write it only after the user confirms. Lessons SHALL be reviewed in the pull request flow and shared with the team. The lessons loop SHALL NOT write to a global instruction file by default. A lesson SHALL NOT contain client data, positions, credentials, tokens, or non-public firm information. In Claude Code, a lesson recorded in the lessons file SHALL NOT be duplicated into the per-user auto-memory. Repository instruction files SHALL point to `MEMORY.md`. Durable project decisions remain in ordinary memory sections. Investigation evidence and history belong in `TROUBLESHOOTING.md`. Lesson parsing, validation, and pruning SHALL be scoped to the Lessons section. A missing section SHALL be silent at session start and may be added when the first lesson is approved. Pruning SHALL show the proposed result, quote every changed or removed line, and apply only what the user approves.

#### Scenario: User corrects the agent
- **WHEN** the user corrects an agent in a project with the lessons file
- **THEN** the agent proposes one generic lesson line and writes it only after the user confirms

#### Scenario: User declines the lesson
- **WHEN** the user declines the proposed lesson
- **THEN** the lessons file is not modified

#### Scenario: Correction contains sensitive content
- **WHEN** the correction involves a credential, client identifier or non-public firm data
- **THEN** the agent proposes a generalized lesson without that content, or none, and says so

#### Scenario: Prune without approval
- **WHEN** the prune skill proposes changes and the user has not approved them
- **THEN** the lessons file is not modified

#### Scenario: Contradiction found
- **WHEN** two lessons, or a lesson and a rule, conflict
- **THEN** the skill quotes both and asks which wins instead of resolving it

#### Scenario: Lesson line format
- **WHEN** a lesson is written
- **THEN** it has the form `- [YYYY-MM-DD] [area] text`, where `area` is one of `dev`, `model`, `dax`, `pbir`, `report`, `fabric`, `devops`, `other`

#### Scenario: Promoted lesson
- **WHEN** the prune skill runs and a line ends with `(promoted YYYY-MM-DD)`
- **THEN** it proposes removing that line, and removes it only after approval

#### Scenario: Malformed lesson line
- **WHEN** the prune skill or validation finds a lesson line that does not match the format
- **THEN** it reports the line and, for the prune skill, proposes a corrected line for approval

### Requirement: Shared lessons are delivered with the rules
The catalog SHALL contain a shared lessons file next to the rule file. It SHALL be delivered with the rules to every harness, after the rule text, through the same hook and managed block, and SHALL be covered by the same parity, length-cap and sensitive-content checks. This change SHALL ship the file with no lesson entries; populating it is out of scope.

#### Scenario: Empty shared lessons
- **WHEN** the shared lessons file has no entries
- **THEN** the Claude hook prints only the rules, and the Codex/Copilot block contains only the rules

#### Scenario: Shared lessons present
- **WHEN** the shared lessons file has entries
- **THEN** every harness delivery contains the rules followed by the shared lessons, and parity validation compares against that concatenation

### Requirement: Hooks are offline and non-blocking
The `agent-grounding` plugin SHALL ship only two `SessionStart` hooks: one that prints the rule file and one that nudges lesson pruning. Every hook SHALL run without network access and without model calls, SHALL complete within its timeout, and SHALL exit 0 on any internal error. The lessons hook SHALL print nothing when there is nothing to report. No hook SHALL perform an update check, because update checks run only on explicit user request.

#### Scenario: Nothing to report
- **WHEN** the lessons file is under its threshold and recently pruned
- **THEN** the lessons hook prints nothing and exits 0

#### Scenario: Hook error
- **WHEN** a hook cannot read its inputs
- **THEN** it exits 0 without output and the session starts normally

#### Scenario: Network use
- **WHEN** validation scans hook scripts and finds a network API call (`fetch(`, `require('http')`, `require('https')`, socket modules, `curl`/`wget` invocation, `Invoke-WebRequest`, `Invoke-RestMethod`)
- **THEN** validation fails and names the script

#### Scenario: URL text only
- **WHEN** a hook script contains a URL only in a comment or string that is not passed to a network API
- **THEN** the network check does not fail on it

### Requirement: Delivery is validated
The repository SHALL provide read-only validation that, for Claude Code, confirms the plugin hooks parse and the grounding hook output matches the source, and for Codex and Copilot, confirms the managed block is present and matches the source. Validation SHALL check that hooks satisfy the hook requirement and that the lessons file and skill contain no prohibited content patterns. Checks that were not run SHALL be reported as NOT VERIFIED.

#### Scenario: Block missing
- **WHEN** validation runs against a Codex or Copilot profile without the block
- **THEN** it reports FAIL for that harness

#### Scenario: Claude hook output differs
- **WHEN** the grounding hook output differs from the source after normalization
- **THEN** validation reports FAIL for Claude Code

#### Scenario: Live check unavailable
- **WHEN** a live harness check cannot run
- **THEN** the result is NOT VERIFIED, not PASS
