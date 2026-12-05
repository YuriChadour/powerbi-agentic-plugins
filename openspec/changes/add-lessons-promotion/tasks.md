## 1. Prerequisites and decisions

- [ ] 1.1 Confirm `add-agent-grounding-guidance` is implemented (lesson format, promoted marker, `shared-lessons.md` delivery); verify by its validation scripts passing
- [ ] 1.2 Verify no `FILL` remains in the change

## 2. Skill

- [ ] 2.1 Add `plugins/agent-grounding/lessons-sources.json` (repo URL and branch, no credentials); verify it parses and an unreadable repo is reported as NOT READ
- [ ] 2.2 Write the `promote-lessons` skill: collect, filter by format, generic-name check, sensitive-content scan, cross-repo matching, duplicate and contradiction checks; verify with fixtures for a single-repo lesson, a repo-specific name, a secret-like string, a contradiction and a valid two-repo lesson
- [ ] 2.3 Add the approval gate and PR output that changes only `shared-lessons.md`, with sources and cap handling; verify nothing changes without approval and the cap holds
- [ ] 2.4 Add per-repo promoted-marker proposals; verify a declined repo is untouched and reported

## 3. Validation and docs

- [ ] 3.1 Extend the agent-grounding validation to check `shared-lessons.md` format, sources comment and cap; verify it fails on a broken fixture
- [ ] 3.2 Document the developer-run promotion workflow in the plugin README; run `openspec validate add-lessons-promotion --strict` and verify it passes
