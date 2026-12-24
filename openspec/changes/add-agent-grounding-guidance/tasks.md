## 1. Resolve open decisions

- [x] 1.1 After task 1.2, verify no `FILL` remains in the change
- [x] 1.2 On the installed versions, verify: Claude Code adds `SessionStart` stdout to session context from a plugin hook; the Codex user-level `AGENTS.md` path and `CODEX_HOME` behaviour; the Copilot CLI user-level instructions path; whether Codex or Copilot offer a supported startup hook. Record results in design.md
- [x] 1.3 Create MODIFIED delta specs for `codex-team-setup` ("Setup supports repeatable target-scoped updates and recovery") and `repository/claude-compatibility` ("Setup script installs for Claude Code") matching proposal.md; verify `openspec validate add-agent-grounding-guidance --strict` passes

## 2. Rule source and plugin scaffold

- [x] 2.1 Create the `agent-grounding` plugin (manifest, marketplace entry) and verify `scripts/test-claude-compatibility.ps1 -Mode Source` and `scripts/validate-codex-catalog.ps1` pass
- [x] 2.2 Write `assets/grounding-rules.md` with the development-behaviour and answer-grounding sections (naming `powerbi-modeling-mcp`, `fabriciq`, `powerbi-report-author`, `powerbi-desktop`, `dax-test-framework`), attribution and MIT notice; verify it covers every item in the spec's first requirement, contains no firm policy section or command syntax, does not conflict with the organization instructions, and stays within about 40 lines

- [x] 2.3 Add `assets/shared-lessons.md` with a header and format note and no entries; verify the parity checks treat it as part of the delivered text

## 3. Lessons loop

- [x] 3.1 Add the project memory Lessons section template (with the `- [YYYY-MM-DD] [area] text` format and area list) and the propose-then-confirm correction rule text, including the auto-memory boundary; verify the rule forbids sensitive content and requires confirmation before writing
- [x] 3.2 Port `prune-lessons` as a skill retargeted to the project lessons file, keeping the approval gate, and handling `(promoted YYYY-MM-DD)` lines and malformed lines; verify with a fixture containing a duplicate, a contradiction, a stale entry, a promoted line and a malformed line that nothing changes before approval

## 4. Hooks

- [x] 4.1 Add `hooks/hooks.json` with the `grounding-context` hook (prints the rule file, then shared lessons when present); verify output equals the source concatenation for empty and non-empty shared-lessons fixtures, and that a missing or unreadable source exits 0 silently
- [x] 4.2 Add the `lessons-check` hook (no network, exit 0 on error, silent by default); verify with fixtures for under threshold, over threshold, missing file and unreadable file
- [x] 4.3 Confirm the changelog hook, `es.exe` and claude-hud are absent from the plugin; verify by file listing and the network-API scan, including a fixture with a URL in a comment that must not fail

## 5. Installer projection

- [x] 5.1 Implement the Markdown marker-block writer (`<!-- BEGIN/END powerbi-agentic-plugins: grounding -->`) for Codex and Copilot, containing the rules followed by shared lessons, with backup, manifest hash and conflict detection; verify first install, re-run (no change, no new backup), source change, hand-edited block, and malformed-marker cases
- [x] 5.2 Wire it to `-Target Codex|Copilot|All`; verify an unselected harness's files are untouched and the Claude target adds nothing to user `~/.claude/CLAUDE.md`
- [x] 5.3 On the Claude target, remove the legacy `powerbi-agentic-plugins:start` block from user `~/.claude/CLAUDE.md` with a backup, manifest entry and summary notice; verify with fixture profiles for block only, block plus user content (user content kept), malformed markers (file unchanged) and no block (no backup)
- [x] 5.4 Add per-harness delivery reporting to the setup summary; verify Claude says "delivered by hook" and Codex/Copilot say "instructions only, not enforced", and no summary claims compliance is enforced

## 6. Validation

- [x] 6.1 Extend the Claude, Codex and setup test scripts with delivery-parity, hook-safety and lessons-content checks; verify they fail on a deliberately broken fixture and pass on the real tree
- [x] 6.2 Run the installer against a disposable profile for all three harnesses and verify the validation scripts report PASS or NOT VERIFIED (never silent skip)

## 7. Documentation

- [x] 7.1 Add pointers in `AGENTS.md`, `COMPATIBILITY.md`, `README.md` and project `CLAUDE.md` (including the project memory pointer), and a short statement of what is delivered versus enforced per harness; verify links resolve
- [x] 7.2 Run `openspec validate add-agent-grounding-guidance --strict` and verify it passes
