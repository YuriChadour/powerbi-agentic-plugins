#!/usr/bin/env node
// SessionStart hook: print the grounding rules, then shared lessons when they have entries.
// Offline and non-blocking: any problem exits 0 without output.
const fs = require("fs");
const path = require("path");

const normalize = (t) =>
  t.replace(/\r\n?/g, "\n").replace(/[ \t]+$/gm, "").trim();

try {
  const assets = path.join(__dirname, "..", "assets");
  const rules = normalize(fs.readFileSync(path.join(assets, "grounding-rules.md"), "utf8"));
  if (!rules) process.exit(0);
  let out = rules;
  try {
    const shared = normalize(fs.readFileSync(path.join(assets, "shared-lessons.md"), "utf8"));
    if (/^- \[\d{4}-\d{2}-\d{2}\]/m.test(shared)) out += "\n\n" + shared;
  } catch (e) {
    // Shared lessons are optional.
  }
  process.stdout.write(out + "\n");
} catch (e) {
  // Never block session start.
}
process.exit(0);
