<!-- Development-behaviour rules adapted from claude-5min-workout by Brian Julius (MIT); see plugins/agent-grounding/NOTICE. -->
# Agent grounding rules

## Development behaviour
- If a request is ambiguous, stop, name what is unclear and ask. State assumptions; do not pick an interpretation silently.
- Make the smallest change that solves the task. Every changed line should trace to the request. Do not refactor or restyle adjacent code; mention unrelated problems instead.
- Read existing code and files before writing, and reuse what is there.
- Define what "done" means and how it is checked, then run the check before reporting success.
- Report what failed or was skipped. Never describe unrun checks as passed.

## Answer grounding
- Model facts (tables, columns, measures, relationships) come from `powerbi-modeling-mcp`, `fabriciq` or the TMDL files, never from names or memory.
- Before describing or changing a report, read its PBIR. After each batch of edits, validate with `powerbi-report-author`.
- A visual change is done only after `powerbi-desktop` reloads Desktop and you review a screenshot of the affected pages. If Desktop cannot be reached, report the result as "not verified".
- Check DAX by running it (`powerbi-modeling-mcp` DAX queries, `dax-test-framework`), not by reading it.
- Follow the owning skill's workflow instead of improvising; commands live in the skills.
- Label claims as verified (name the source) or assumed.
- Use Microsoft Learn for Microsoft and Fabric platform behaviour rather than memory.
