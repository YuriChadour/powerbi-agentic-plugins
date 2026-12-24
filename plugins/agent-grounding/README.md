# Agent Grounding

Delivers one set of grounding rules (development behaviour and answer grounding) and a project-scoped
lessons loop to Claude Code, Codex and Copilot. Spec: `openspec/specs/repository/agent-grounding`
(change `add-agent-grounding-guidance` until archived).

Firm and organization policy is out of scope; the organization instructions own it.

## Delivery

| Harness | Mechanism | Reported as |
|---------|-----------|-------------|
| Claude Code | `SessionStart` hook prints `assets/grounding-rules.md` and `assets/shared-lessons.md` | delivered by hook |
| Codex, Copilot | installer-owned marker block in the user-level instruction file | instructions only, not enforced |

Delivery is guaranteed for Claude Code; compliance is advisory in every harness.
To disable on Claude Code, disable or uninstall the `agent-grounding` plugin.
