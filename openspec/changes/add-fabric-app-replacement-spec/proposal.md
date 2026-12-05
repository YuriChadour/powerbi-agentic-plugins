<!-- DRAFT for review. Items marked FILL need your decision. Remove this comment when done. -->

## Why

When a Fabric app (Rayfin) replaces an existing Power BI report, the build has no upstream contract for the report's behaviour. The Pareto Analysis build (2026-11-30, `C:\Development\pareto-analysis\LESSONS-LEARNED.md`) took several extra rounds because:

- the slider/parameter was validated only at its default, which hid a generated-decimal matching bug;
- cross-filtering was expected ("this is supposed to replace Power BI") but never specified, because screenshots can't show behaviour;
- model measures behaved differently outside a Power BI visual context (blank rank/cumulative values, a synthetic "Others" row dropped under a filter).

All three were discoverable from the existing report and semantic model before coding. `powerbi-report-planning` and `powerbi-architect` already inspect models and produce specs, but only for PBIR delivery. There is no Fabric-app delivery target, so the spec never captures what an app build needs.

<!-- FILL: add other replacement apps or tickets that motivate this, if any. -->

## What Changes

- Add a `fabric-app` delivery target to the planning brief (`delivery_target` front-matter) and to the architect spec template, alongside the existing PBIR target.
- For a `fabric-app` target that replaces a report, require the architect to read the **parity source**: the existing report's metadata (pages, visuals, slicers, visual interactions) and the semantic model (measures, parameter tables, relationships). If no report exists, record that and fall back to the mockup plus user-stated behaviour.
- Add required spec sections for the `fabric-app` target:
  - **Interaction matrix**: source visual → target visual: filter / highlight / none, including synthetic members such as "Others".
  - **Parameter behaviour**: range taken from the model's parameter table, which visuals each parameter drives, and the matching rule for generated decimal series.
  - **Model measure inventory**: measures used, plus flagged quirks (`SELECTEDVALUE` defaults, `ALLSELECTED`/`ISINSCOPE`, blanks outside visual context, bidirectional relationships, synthetic tables).
  - **Acceptance values**: expected results from real DAX queries at three or more parameter values (min, mid, max); the values must differ.
  - **Interaction acceptance scenarios**: click scenarios to verify with scripted browser tests, not screenshots alone.
- Define the handoff boundary: the spec states *what* the app must do; the app project's own version-matched skills (for example `analytics`, `visuals`, `visual-interactivity`, `app-validation`) own *how*. The plugin never restates Rayfin instructions.
- <!-- FILL: who implements a fabric-app spec? Options: (a) the app project's coding agent reads the spec directly; (b) `powerbi-developer` gains a fabric-app mode that delegates to the app project's skills. -->
- Document the replacement workflow in `plugins/powerbi/README.md`.

## Capabilities

### New Capabilities

- `powerbi/fabric-app-replacement-spec`: Defines the Fabric-app delivery target, parity-source discovery, required behavioural spec sections, real-query acceptance values, and the handoff boundary to the app project's own skills.

### Modified Capabilities

- `powerbi/report-planning-boundary` (pending change `separate-report-planning-from-implementation`): the brief gains `delivery_target`. <!-- FILL: confirm whether to modify that capability here or after it is archived. -->

## Impact

- `plugins/powerbi/skills/powerbi-report-planning/SKILL.md` and its `brief.md` template
- `plugins/powerbi/agents/powerbi-architect.agent.md` and `.toml` (spec template sections for the `fabric-app` target)
- <!-- FILL: `plugins/powerbi/agents/powerbi-developer.agent.md` and `.toml`, only if option (b) is chosen -->
- `plugins/powerbi/README.md` and root `README.md`
- No Rayfin template, semantic-model, PBIR or runtime changes. No Rayfin skills are copied into this repo.

## Non-Goals

- Bundling or forking the official Rayfin plugin or the app template's skills.
- Generating Fabric app code from the spec.
- Automating the browser click-test harness. <!-- FILL: or include a reference CDP click-test script as an asset? -->
