#!/usr/bin/env node
// SessionStart nudge: suggest the prune-lessons skill when the Lessons section of MEMORY.md grows past a
// threshold or has not been pruned for a while (LESSONS_PRUNE_DAYS overrides 30). Silent otherwise.
// `--touch` resets the per-project age marker (used by the prune-lessons skill).
// Adapted from claude-5min-workout by Brian Julius (MIT); see plugins/agent-grounding/NOTICE.
// Offline: no network access, no model calls. Any problem exits 0.
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");

const THRESHOLD = 15;
const MAX_AGE_DAYS = Number(process.env.LESSONS_PRUNE_DAYS) || 30;

try {
  const project = process.env.CLAUDE_PROJECT_DIR || process.cwd();
  const lessons = path.join(project, "MEMORY.md");
  const markerDir = path.join(os.homedir(), ".claude", "hooks");
  const id = crypto.createHash("sha1").update(path.resolve(project)).digest("hex").slice(0, 12);
  const marker = path.join(markerDir, ".lessons-last-pruned-" + id);

  if (process.argv.includes("--touch")) {
    fs.mkdirSync(markerDir, { recursive: true });
    fs.writeFileSync(marker, new Date().toISOString());
    process.exit(0);
  }

  const text = fs.readFileSync(lessons, "utf8");
  const m = text.match(/^##[ \t]+Lessons[ \t]*\r?$/im);
  if (!m) process.exit(0);
  const after = text.slice(m.index + m[0].length);
  const next = after.search(/^#{1,6}\s/m);
  const section = next === -1 ? after : after.slice(0, next);
  const count = section.split("\n").filter((l) => /^\s*[-*]\s+\S/.test(l)).length;
  if (count === 0) process.exit(0);

  if (!fs.existsSync(marker)) {
    fs.mkdirSync(markerDir, { recursive: true });
    fs.writeFileSync(marker, new Date().toISOString());
  }
  const ageDays = (Date.now() - fs.statSync(marker).mtimeMs) / 86400000;

  if (count >= THRESHOLD) {
    console.log(`The Lessons section of MEMORY.md has ${count} entries (threshold ${THRESHOLD}) - consider running the prune-lessons skill.`);
  } else if (ageDays > MAX_AGE_DAYS) {
    console.log(`The Lessons section of MEMORY.md has not been pruned in ${Math.round(ageDays)} days - consider running the prune-lessons skill.`);
  }
} catch (e) {
  // Never block session start over a nudge.
}
process.exit(0);
