<!-- DRAFT. Confirm the FILL items in proposal.md and design.md before starting. -->

## 1. Planning brief

- [ ] 1.1 Add `delivery_target` (`pbir` | `fabric-app`) and `replaces` front-matter to the `brief.md` template in `powerbi-report-planning`. Verify the default when the field is absent.
- [ ] 1.2 Add a planning question that sets the delivery target. When a report is being replaced, record the report name and workspace.

## 2. Architect fabric-app template

- [ ] 2.1 In `powerbi-architect.agent.md`, branch the spec template on `delivery_target`.
- [ ] 2.2 Add parity-source discovery: read the report definition and visual interactions, and the model's measures, parameters and relationships. Record the gap when the report is unavailable.
- [ ] 2.3 Add the required sections: interaction matrix, parameter behaviour, measure inventory with quirks, acceptance values, and interaction scenarios.
- [ ] 2.4 Add the real-query step at min, mid and max parameter values. Fail the step when results are identical.
- [ ] 2.5 Add the what/how boundary: tasks name the app project's skills and never restate Rayfin APIs.
- [ ] 2.6 Sync the changes into `powerbi-architect.toml`.

## 3. Implementer

- [ ] 3.1 <!-- FILL: option (a) document how the app project's agent consumes the spec; or option (b) add a fabric-app mode to `powerbi-developer.agent.md` and `.toml` -->

## 4. Documentation

- [ ] 4.1 Add a "Replacing a report with a Fabric app" section to `plugins/powerbi/README.md` with the flow diagram and the ownership boundary.
- [ ] 4.2 Add the scenario to the root `README.md`.

## 5. Validation

- [ ] 5.1 Dry-run the flow on Pareto Analysis (model `Pareto Design`). Verify that the spec would have captured the slider range and rounding rule, the cross-filter matrix, "Others" semantics, and acceptance values of 20% → 1, 50% → 4, 80% → 9 and 95% → 14 customers.
- [ ] 5.2 Run `scripts/validate-codex-projection.ps1` and `scripts/validate-codex-catalog.ps1`, then check frontmatter length (1,024 characters or fewer) and the referenced paths.
- [ ] 5.3 Run `openspec validate --strict --changes "add-fabric-app-replacement-spec"`.
