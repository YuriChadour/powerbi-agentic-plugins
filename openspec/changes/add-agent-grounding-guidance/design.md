## Context

See proposal.md for motivation. Observed current state:

- The workout repo is a single Claude Code plugin: `assets/karpathy-rules.md` and `assets/self-learning.md` are merged into the user's global `~/.claude/CLAUDE.md` by an interactive `/setup` command; two `SessionStart` hooks (`lessons-check.cjs`, `changelog-check.cjs`) run Node scripts; `prune-lessons`, `changelog-skill` and `everything-search` are skills. Its README states the key distinction: hooks always run, skills and CLAUDE.md text are judgment calls.
- This repo already projects one catalog to three harnesses (`COMPATIBILITY.md`): Codex (`~/.codex/skills`, `.codex/agents`, `config.toml`), Claude Code (generated marketplace plus generated agent copies), Copilot (`~/.copilot/installed-plugins`). Each has a manifest and backups. Codex `config.toml` entries are owned through `# BEGIN powerbi-agentic-plugins: <name>` / `# END ...` markers. `AGENTS.md` is the shared instruction entry point; project `CLAUDE.md` mirrors the skill routing.
- The user-level `~/.claude/CLAUDE.md` on at least one developer machine holds a hand-copied `<!-- powerbi-agentic-plugins:start -->` / `:end -->` block with the routing text. No installer code writes it, and it has drifted from project `CLAUDE.md` (it lacks the measure-testing section and `pql-tester`).
- No plugin here ships hooks today. Repo rule: update checks run only when explicitly asked (`AGENTS.md`, `CLAUDE.md`, `check-updates` skill).
- Firm policy rules reach Claude sessions through the Bayview Claude organization instructions (confirmed current 2026-12-03). They are generic: they do not cover development behaviour or how to verify an answer. Organization instructions take priority over anything this repo delivers to Claude.
- Report verification tooling exists: `powerbi-report-author` (`@microsoft/powerbi-report-authoring-cli`) validates PBIR; `powerbi-desktop` (`@microsoft/powerbi-desktop-bridge-cli`, the Desktop Bridge) reloads Desktop and captures screenshots. Both are documented in the `powerbi-report-authoring` skill.

## Goals / Non-Goals

**Goals:**
- One rule source covering development behaviour and answer grounding, delivered to all three harnesses, with ownership and rollback.
- Corrections become durable, reviewed, team-shared lessons.
- Be explicit about delivery (guaranteed per session, or instructions file) versus compliance (advisory in every harness).

**Non-Goals:**
- Firm or org policy rules. They are owned by the Claude organization instructions. Accepted consequence: Codex and Copilot users do not receive firm rules from this repo.
- Reimplementing or forking the workout plugin; we adapt text and keep attribution.
- Changing any domain skill (`powerbi-*`, `semantic-model-authoring`, ...).
- Delivering the skill routing list outside this repo. Skills trigger from their own descriptions; inside this repo the project `CLAUDE.md` covers routing. Nothing is added to user `~/.claude/CLAUDE.md`; the only change setup makes there is removing the legacy block (D7) (decided 2026-12-04).

## Architecture Diagram

```mermaid
flowchart LR
    SRC["plugins/agent-grounding/assets/grounding-rules.md<br/>(single source, attributed)"]
    SHL["plugins/agent-grounding/assets/shared-lessons.md<br/>(empty; filled by add-lessons-promotion)"]
    SHL --> HOOK
    SHL --> INST
    SRC --> HOOK["Claude plugin hooks.json<br/>SessionStart: grounding-context, lessons-check"]
    HOOK -->|stdout into session context| CL["Claude Code session"]
    SRC --> INST["setup-team-plugins.ps1<br/>managed-block writer"]
    INST -->|marker block + backup + manifest hash| CX["Codex: ~/.codex/AGENTS.md"]
    INST -->|marker block + backup + manifest hash| CP["Copilot: user instructions file"]
    LES["Project MEMORY.md / Lessons<br/>(in repo, PR-reviewed)"] --> HOOK
    CL & CX & CP -->|agent proposes lesson, writes after confirmation| LES
    PRUNE["prune-lessons skill<br/>(approval-gated)"] --> LES
    VAL["validate scripts<br/>parity, hook safety, content scan"] -.-> SRC
    VAL -.-> HOOK & CX & CP
```

## Decisions

### D1. One source, delivered by each harness's best always-on mechanism
Source: `plugins/agent-grounding/assets/grounding-rules.md`.
- **Claude Code:** a `SessionStart` hook in the `agent-grounding` plugin prints the file; Claude Code adds `SessionStart` stdout to session context. Enabling or disabling the plugin turns the rules on or off, the marketplace versions them, and no user file is edited. Verified 2026-12-04 on Claude Code 2.1.336: a plugin `SessionStart` hook's stdout appeared in the model's session context (`claude -p --plugin-dir` probe).
- **Codex and Copilot:** the installer writes the file into a marker-delimited block (D7) in the user-level instruction file. Codex: `~/.codex/AGENTS.md` (respecting `CODEX_HOME`). Copilot: `$COPILOT_HOME/copilot-instructions.md` (default `~/.copilot/copilot-instructions.md`); verified 2026-12-04 on Copilot CLI 1.0.114 with `copilot instruction list` against a temporary `COPILOT_HOME` (listed under "Personal instructions"). Codex `$CODEX_HOME/AGENTS.md` verified on codex-cli 0.172.0 (`codex debug prompt-input` with a temporary `CODEX_HOME` included the file's text).

Alternatives rejected: ship rules only inside skills (skills load only when judged relevant; grounding must apply to every task); merge into a user file without markers, as the workout does (cannot be updated or removed cleanly); a marker block in `~/.claude/CLAUDE.md` for Claude (needs backup and conflict handling that the plugin hook avoids).

### D2. Scope: development behaviour and answer grounding only
The rule file has two sections, target under about 40 lines in total:
- **Development behaviour:** ask when ambiguous; make the smallest change that solves the task; define "done" and how it is checked, and run the check before reporting success; read existing code and files before writing, and reuse; report what failed or was skipped.
- **Answer grounding:** model facts come from `powerbi-modeling-mcp`, `fabriciq` or TMDL, never from names; before describing or changing a report, read its PBIR and run `powerbi-report-author validate` after each edit batch; a visual change is done only after `powerbi-desktop` reload and a screenshot review of the affected pages, otherwise report "not verified"; check DAX by running it (`dax_query_operations`, `dax-test-framework`); follow the owning skill's workflow; label claims verified (with source) or assumed; use Microsoft Learn for Microsoft and Fabric behaviour.

The rule file names tools and required checks only. Commands, PID selection and error handling stay in the owning skills (`powerbi-report-authoring/references/powerbi-desktop.md`, etc.), so there is no second copy of domain guidance (consistent with codex-plugin-compatibility). Rule text SHALL NOT restate firm policy and SHALL NOT contradict the organization instructions; in particular, scope rules describe what to change, never whether to ask before changing.

### D3. Lessons are project-scoped and confirmed

Root `MEMORY.md` is the canonical record for durable decisions and confirmed lessons, following the convention used by Glasslake-1. `TROUBLESHOOTING.md` holds investigation history and evidence.
The workout appends to global `~/.claude/CLAUDE.md`. A global, unreviewed, self-edited file can accumulate client-specific or wrong rules that follow the user into every repo. Decision: lessons go to the `## Lessons` section of root `MEMORY.md`, referenced by repository instruction files, reviewed in PRs. On correction the agent proposes one generic lesson line and writes it only after the user confirms.

Relation to Claude Code auto-memory: the Lessons section holds team-wide, generic working rules for the repo; Claude's per-user auto-memory holds personal preferences and project context. A correction that is a team rule goes to that section (after confirmation) and is not duplicated into auto-memory.

Lesson line format, so the follow-up promotion job (`add-lessons-promotion`) can parse lessons without judgment:

```
- [YYYY-MM-DD] [area] One generic lesson sentence.
- [YYYY-MM-DD] [area] One generic lesson sentence. (promoted YYYY-MM-DD)
```

`area` is one of `dev`, `model`, `dax`, `pbir`, `report`, `fabric`, `devops`, `other`. The `(promoted YYYY-MM-DD)` suffix is added when a lesson has been copied into `shared-lessons.md` (D10).

Prune skill adapted from the workout, retargeted to that file, keeping its approval gate and "never delete a prohibition without per-line approval". It also proposes removing lines marked promoted, because they are now delivered through `shared-lessons.md`, and flags lines that do not match the format.

### D4. Hooks: grounding context and lessons nudge only
`hooks/hooks.json` in the `agent-grounding` plugin declares two `SessionStart` hooks running Node scripts:
- `grounding-context`: prints `grounding-rules.md`, then `shared-lessons.md` when it has entries (D1, D10).
- `lessons-check`: ported from `lessons-check.cjs`; counts entries in the project lessons file and nudges at threshold or age; silent otherwise.

The workout's `changelog-check.cjs` is excluded: it makes a network call every session day and nudges release reading, which conflicts with the "update checks only on explicit request" rule and adds an outbound call in a regulated environment. Node is already a prerequisite for the MCP servers (`COMPATIBILITY.md`).

Codex and Copilot hook support is not assumed absent: task 1.2 re-verifies it on the installed versions. If a supported startup hook exists, it may replace the marker block for that harness in a later change; this change ships marker blocks for both.

### D5. Exclusions
- `everything-search`: Windows-only, redistributes an unmodified third-party `es.exe`; committing a binary will trip security tooling, and file search is not grounding.
- claude-hud: third-party plugin, unrelated to grounding.
- Fetching or running the workout repo from this one at install time: no.

### D6. Packaging: new `agent-grounding` plugin
A new catalog plugin keeps the change discoverable and removable, and lets the Claude marketplace generator and Codex projection treat it uniformly. Alternative: place under `devops`. Rejected: devops is Jira/branch workflow; grounding applies to all plugins. Decided 2026-12-04.

### D7. Marker style and ownership
Markdown instruction files use `<!-- BEGIN powerbi-agentic-plugins: grounding -->` and `<!-- END powerbi-agentic-plugins: grounding -->`, mirroring the Codex `config.toml` markers. The harness manifest records the file path, backup path and SHA-256 of the normalized block content last written. On re-run:
- block content equals source: no change, no backup;
- block content equals the stored hash but source changed: replace only between markers;
- block content differs from the stored hash: user edit, report a conflict and leave the file unchanged unless `-Force`;
- malformed or unmatched markers: fail before writing, as for Codex MCP markers.

Legacy block: the hand-copied `<!-- powerbi-agentic-plugins:start -->` ... `<!-- powerbi-agentic-plugins:end -->` block in user `~/.claude/CLAUDE.md` is drifted and redundant now that project `CLAUDE.md` and the plugin cover it. The Claude target removes it (decided 2026-12-04): it backs up the file (`CLAUDE.md.before-legacy-block-removal-<timestamp>.bak`), removes only the text between and including the two markers, records the backup in the Claude manifest, and states the removal and the backup path in the summary. Content outside the markers is unchanged. If the markers are malformed (missing end, repeated, out of order), setup reports the block and does not modify the file. No `-Force` is needed, because the block is matched only by its exact markers.

### D8. Validation extends existing scripts
Add checks to `scripts/test-claude-compatibility.ps1`, `validate-codex-projection.ps1` and `test-setup-team-plugins.ps1` rather than a new framework:
- Claude: plugin present, hooks parse, `grounding-context` output equals source after normalization.
- Codex and Copilot: block present and equal to source.
- Hook scripts contain no network API calls: `fetch(`, `require('http')`, `require('https')`, `net`/`tls` socket modules, `child_process` invocations of `curl`/`wget`, `Invoke-WebRequest`, `Invoke-RestMethod`. Plain URL strings in comments are not failures.
- Lessons file and skill contain no secret-like patterns.

Unrun live checks print NOT VERIFIED.

### D9. Licensing and attribution
Upstream is MIT (Brian Julius). Adapted files keep the copyright notice in a `NOTICE`/header; text is adapted, not vendored wholesale. No separate permission is sought: the MIT license allows reuse as long as the notice is kept (decided 2026-12-04).

### D10. Shared lessons placeholder
`plugins/agent-grounding/assets/shared-lessons.md` holds lessons promoted from repo lessons files. It is separate from `grounding-rules.md` so the rules stay stable and capped, while shared lessons can grow, be pruned, and keep their source. It ships empty (header and format note only) in this change. Delivery concatenates rules then shared lessons: the `grounding-context` hook prints both (skipping an empty shared-lessons body), and the Codex/Copilot managed block contains both. Parity checks compare against the concatenation. The shared lessons file has its own length cap (target about 30 lessons) and the same sensitive-content scan.

Populating it (collecting repo lessons, choosing generic ones that appear in two or more repos, opening a reviewed PR) is out of scope here and belongs to the follow-up change `add-lessons-promotion`.

## Risks / Trade-offs

- [Compliance is advisory in every harness] → Hooks guarantee delivery in Claude, not behaviour. Summaries say "delivered by hook" (Claude) or "instructions only" (Codex, Copilot); none say "enforced".
- [Long always-on instructions dilute attention and cost tokens] → Cap the rule file (about 40 lines) and test the cap.
- [Rule text conflicts with org instructions] → Org instructions win in Claude; review rule text against them; no "edit without asking" wording.
- [Desktop Bridge unavailable (non-Windows, preview feature off, Desktop closed)] → Rule requires reporting "not verified" instead of assuming the render is correct.
- [Lessons file captures sensitive content] → Rule forbids it; confirmation before write; content scan; PR review; prune skill checks for it.
- [Managed block edited by hand] → Hash-based conflict detection; `-Force` only for installer-owned updates.
- [Harness instruction paths or hook behaviour differ or change] → Isolate paths per harness in the projection scripts; verify on installed versions (task 1.2).
- [Overlap with a user's existing Karpathy rules] → Separate, labelled block or hook output; user content untouched.

## Migration Plan

1. Land plugin, rule file, hooks and validation behind the normal installer flow.
2. Existing users re-run `setup-team-plugins.ps1` with `-Target` selecting harnesses. Codex and Copilot instruction files are backed up on first write. Claude users get the rules by installing or updating the plugin.
3. Setup removes the legacy `powerbi-agentic-plugins:start` block from user `~/.claude/CLAUDE.md` with a backup and reports it; restoring the backup undoes it.
4. Rollback: disable or uninstall the plugin (Claude); remove the marked block or restore the backup (Codex, Copilot).

## Open Questions

- None open from task 1.2. Findings (2026-12-04): Claude `SessionStart` stdout reaches context; Codex user instructions live at `$CODEX_HOME/AGENTS.md`; Copilot's at `$COPILOT_HOME/copilot-instructions.md`. Hook support: Codex lists a stable `hooks` feature (`plugin_hooks` is `removed`); Copilot CLI documents user-level `hooks` in `settings.json` including `SessionStart`. Neither was tested end to end, so this change keeps marker blocks for both (D4); hook delivery for them is a candidate follow-up.
- How the promotion job finds repos: deferred to `add-lessons-promotion`.
