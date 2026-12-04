<!-- DRAFT for review. Items marked FILL need your decision. -->

## Context

See `proposal.md`. Today:

- `powerbi-report-planning` produces `specs/<JIRA>-<slug>/brief.md` (planning only).
- `powerbi-architect` turns the brief into `<Name>.spec.md` for PBIR delivery: EARS requirements, an embedded Design Brief, and tasks for `powerbi-developer`.
- Fabric apps (Rayfin) live in their own projects. Each project ships version-matched skills in `.agents/skills/` covering connectors, analytics, visuals, interactivity, validation and deployment, so those skills change with the pinned Rayfin version.

Evidence: the Pareto Analysis build (`C:\Development\pareto-analysis\LESSONS-LEARNED.md`). Six issues took extra rounds; four were behavioural or model facts that the report and model already contained.

## Goals / Non-Goals

**Goals:**

- Give report-replacement apps a behavioural contract before any code is written.
- Reuse the existing planning → architect flow instead of adding a parallel workflow.
- Keep Rayfin "how-to" guidance in the app project, where it is version-matched.

**Non-Goals:**

- Owning Fabric app implementation mechanics in this repo.
- Replacing the PBIR delivery path.

## Architecture Diagram

```mermaid
flowchart LR
    R[Existing Power BI report\nmetadata + visual interactions] --> A
    SM[Semantic model\nmeasures, parameters, relationships] --> A
    MK[Optional mockup] -.-> P
    U[Replacement request] --> P[powerbi-report-planning\ndelivery_target: fabric-app]
    P --> B[specs/JIRA-slug/brief.md]
    B --> A[powerbi-architect\nfabric-app template]
    A --> Q[Run real DAX at min/mid/max\nrecord acceptance values]
    Q --> S[specs/JIRA-slug/Name.spec.md\ninteraction matrix, parameters,\nmeasure inventory, acceptance]
    S --> X{Implementer\nFILL: option a or b}
    X --> APP[App project skills\nanalytics, visuals,\nvisual-interactivity, app-validation]
    APP --> V[Scripted click tests +\nacceptance values in browser]
```

## Decisions

### Decision 1: Delivery target, not a new workflow

`delivery_target: pbir | fabric-app` in the brief front-matter selects which spec template the architect uses. Planning, the work-folder layout and the Revisions rules stay the same.

**Alternative rejected:** a separate `report-to-app` skill. It would duplicate planning and model inspection.

### Decision 2: The parity source is read, not reverse-engineered

For a replacement, the architect reads the report definition (PBIR via `powerbi-report-management` get-definition, or FabricIQ `GetReportMetadata`), including visual-interaction overrides. Power BI's default is cross-highlight between all visuals, and the report file stores only overrides, so the matrix must start from that default. <!-- FILL: confirm which tool is preferred in your tenant. -->

If no report exists, the spec says so, and the interaction matrix is filled from user answers.

### Decision 3: Acceptance values come from real queries

The architect runs the model's measures at three or more parameter values and records the outputs as acceptance values. Values that are identical across settings fail the step: they indicate a parameter that isn't applied, as in the Pareto generated-decimal bug.

### Decision 4: What vs how boundary

The spec names behaviours and acceptance values. It may name the app project's skills as owners (for example "cross-filtering per the app template's `visual-interactivity` skill"), but it must not restate their APIs. This keeps the plugin valid across Rayfin versions.

### Decision 5: Implementer

<!-- FILL: choose one and delete the other.
(a) The app project's coding agent consumes `<Name>.spec.md` directly. Simplest; no developer-agent change.
(b) `powerbi-developer` gets a fabric-app mode: it reads the spec, works in the app project, and follows that project's AGENTS.md and skills. Keeps one execution contract and the ExecutionSummary.
-->

## Risks / Trade-offs

- [The report doesn't exist or is PBIR-Legacy] → Fall back to the mockup plus a user-confirmed interaction matrix, and record the gap in the spec.
- [Real queries need model access at spec time] → The architect already inspects models. If access is missing, block and record it rather than inventing values.
- [Spec drifts from the app template's capabilities] → The spec states behaviour only; the app's skills decide feasibility, and gaps go back to the architect as Revisions.
- [Sensitive data in acceptance values] → Record aggregates only. <!-- FILL: confirm whether specs with real values may be committed for regulated models. -->

## Open Questions

- <!-- FILL: implementer option (a) or (b) -->
- <!-- FILL: preferred tool for reading report metadata -->
- <!-- FILL: should the CDP click-test script ship as a reference asset? -->
- <!-- FILL: Jira ticket for this change -->
