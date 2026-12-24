---
name: prune-lessons
description: Review and curate the Lessons section of repository MEMORY.md - find duplicates, contradictions, stale, vague, promoted and malformed lesson lines, propose a cleaned list, and apply it only after the user approves. Use when the user asks to prune, clean up, review or consolidate lessons, or when a session-start nudge suggests it.
metadata:
  version: "0.1.1"
---

<!-- Adapted from the prune-lessons skill in claude-5min-workout by Brian Julius (MIT); see plugins/agent-grounding/NOTICE. -->

# Prune Lessons

Curate the project's `## Lessons` section of root `MEMORY.md`. Lessons are one-line team rules agents recorded after user corrections. Over time they accumulate duplicates, conflicts and stale entries. This skill is interactive: NEVER modify the file before showing the proposal and getting explicit approval.

Valid line format: `- [YYYY-MM-DD] [area] text`, where area is one of `dev`, `model`, `dax`, `pbir`, `report`, `fabric`, `devops`, `other`. A line may end with `(promoted YYYY-MM-DD)`.

## Steps

1. **Read** root `MEMORY.md`. Take every bullet under `## Lessons` up to the next heading. If there are none, say so and stop. Read the rest of the file and the grounding rules too, for contradiction checks.

2. **Classify** each line:
   - **Promoted** - ends with `(promoted YYYY-MM-DD)`; it is delivered through shared lessons now. Propose removal.
   - **Malformed** - does not match the format. Report it and propose a corrected line (date, area, wording); never guess a date: use the file's git history or ask.
   - **Duplicate** - same rule as another lesson or already covered by the rules. Propose delete or merge.
   - **Contradiction** - conflicts with another lesson or a rule. Quote both, recommend one, and ASK which wins. Never resolve silently.
   - **Stale** - names a tool, file or workflow that no longer exists. Verify on disk before claiming it.
   - **Vague** - too unspecific to change behaviour. Propose a concrete rewrite or deletion.
   - **Sensitive** - contains a client identifier, position, credential, token or non-public firm information. Propose a generalized line or deletion, without repeating the sensitive text.
   - **Keep** - specific, current, non-duplicative. Leave verbatim.

3. **Propose**: a table of current line, verdict, proposed action, then the full proposed `## Lessons` section. Quote every line that is deleted or changed so the edit can be reversed from the conversation. Change nothing yet.

4. **Confirm** with one question: apply all, let me pick, or cancel. Apply only what is approved, editing only the `## Lessons` section. If the user has not approved, the file stays byte-identical.

5. **Reset the nudge clock**, only after changes were applied or the user chose to keep everything as is: run `node "${CLAUDE_PLUGIN_ROOT}/hooks/lessons-check.cjs" --touch`.

6. **Report** what changed, line by line.

## Rules

- When unsure whether a line is stale or still wanted, keep it and flag it.
- Never delete a prohibition ("never do X") without explicit per-line approval.
- Never promote lessons into other files from here; promotion to shared lessons is a separate reviewed change.
- Do not copy lessons into per-user auto-memory.
