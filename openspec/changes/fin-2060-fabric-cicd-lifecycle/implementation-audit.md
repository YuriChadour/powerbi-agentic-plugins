# Fabric CI/CD implementation audit

Reference inspected read-only: Analytics Reporting commit
`4a77113ec051907c3e10e6da9d4a89e62bfb58ea`, `cicd/`. The existing
`reference-inventory-4a77113.md` records the reference files individually.
This audit concerns the plugin implementation and its generated outputs, not
changes to the reference repository.

## Findings

1. **The main workflow is incomplete.** `scripts/lifecycle.py` and `SKILL.md`
   expose many partial operations, but coordinated bootstrap, protected release
   and promotion remain unfinished. The reference has `uat_bootstrap.py`,
   `fabric-uat.yml`, `build_release.py`, `deploy_artifact.py` and related
   release helpers forming a more direct starting point. Their presence is not
   proof that they work in another tenant or that all plugin requirements are
   met. Generalize and test this compatible path before building more parallel
   infrastructure.
2. **The public interface is too fragmented.** `lifecycle.py` exposes many
   separate plan/save/apply modes, including starter, validation, snapshot,
   workspace, role and permission operations. Keep one understandable setup
   entry point with plan, apply, status and recovery as needed; internal Python
   modules may remain when they have a clear responsibility. Consolidation must
   preserve reviewed scope, idempotency, and protection for external writes.
3. **A separate generated source-validation pipeline is not inherently
   necessary.** The reference `fabric-validation.yml` invokes
   `validation-steps.yml`, which checks configuration, secrets and a managed
   manifest. Its notebook validator also inspects source; it does not execute
   the notebook. The plugin `validation_bootstrap.py` creates two YAML files,
   six Python files and a policy guide for this separate workflow. Reassess
   these outputs and reuse useful checks in the chosen pipeline flow. Checks of
   files cannot verify execution, permissions, data or connectivity in Fabric.
4. **The source snapshot path is additional to release packaging.** The plugin
   `snapshot_bootstrap.py` generates a source-only pipeline and ten scripts;
   `snapshot_queue_plan.py` queues it. The reference UAT wrapper validates and
   packages the selected revision before deploying it. Compare these paths
   against the protected build-once release contract and retain a separate
   snapshot pipeline only if it proves necessary; do not weaken exact revision
   or artifact provenance checks.
5. **Workspace preparation and evidence are split across many helpers.**
   Workspace, role, target overlay, managed-item link, manual task list and
   evidence scripts and their schemas represent real concerns, but separate
   commands and documents are not automatically required. Trace which records
   the coordinated reference-derived workflow actually consumes. Consolidate
   redundant representations, retaining target isolation, explicit identity,
   deployment result, verification status and a usable manual checklist.
6. **Fixture success is not a deployed system.** Existing offline and mocked
   tests support individual components. They do not prove installation in both
   harnesses, real permissions, Fabric execution, or TEST-to-PROD promotion.
   Keep those tasks open until separately verified. Deployment success and
   manual or explicitly selected runtime verification remain distinct.
7. **The reference and plugin manifests are not directly compatible.** The
   reference `cicd/managed-items.yml` uses YAML and fields such as
   `dev_workspace`, `test_workspace` and `prod_workspace`. The plugin starter
   reads its supplied mapping with `strict_json.loads`; its template uses JSON
   syntax and a `workspaces` object. Its `.yml` extension does not make it a
   general YAML parser. Adapt the reference format or implement an explicit,
   tested translation before claiming existing repositories work unchanged.
8. **The reference release topology needs a deliberate adaptation.** The
   reference `fabric-test.yml` and `fabric-prod.yml` each invoke
   `build_release.py` in their own build stage. They do not by themselves prove
   that PROD consumes the artifact verified in TEST. Preserve the change's
   build-once promotion contract when generalizing the pipelines, and test the
   producer, digest, TEST verification and PROD consumption together.
9. **Reference packaging is broader than a managed-item selection.** The
   reference `build_release.py` copies the `fabric/` and `cicd/` trees into
   staging before archiving them. When generalizing, verify that the package
   includes only the approved source scope and necessary deployment assets,
   and excludes data, secrets and unrelated files. Do not infer that a manifest
   check alone constrains every file copied into the archive.

## Recommended implementation order

1. Trace the reference UAT bootstrap, release and verification dependency set;
   identify tenant-specific values and differences from this change's protected
   promotion requirements.
2. Build one parameterized, reviewable setup path around that compatible set.
   Integrate only necessary file checks and keep actual Fabric verification
   clearly separate. Preserve the existing explicit choice of manual versus
   authorized automated runtime verification.
3. Consolidate duplicate public modes, generators and evidence formats only
   after mapping their callers and migrating needed behavior and tests. Remove
   files only when their use and replacement are established.
4. Complete protected TEST/PROD promotion and meaningful integration tests;
   then test installed skills separately in Codex and Copilot. Report any
   unavailable live or installed checks as unverified.

## Reference workflow trace

At the inspected reference revision, `create_uat.ps1` is the operator wrapper
around `uat_bootstrap.py`: it selects plan, execute with optional deployment
queueing, or resume. The bootstrap builds the target plan and evidence, prepares
the workspace and managed items, and can queue `fabric-uat.yml`. The reference
plan writes local files; the plugin's current requirement for read-only planning
must be preserved when adapting it. The wrapper and Python bootstrap contain
reference-specific workspace and capacity defaults that must become explicit
adopter inputs.

`fabric-uat.yml` uses `validation-steps.yml`, validates the selected revision and
target contract, invokes `build_release.py`, validates the target overlay and
publishes the release artifact. Its protected deployment stage verifies and
extracts that artifact, invokes `auth_check.py` and `deploy_artifact.py`, and
records release metadata with `record_release.py`. `build_release.py` and
`deploy_artifact.py` depend on `release_contract.py`. `run_uat_runtime.py`
imports the bootstrap's runtime facilities for separately selected execution.
The UAT pipeline and configuration also contain reference-specific values that
must be parameterized; their current presence does not authorize reuse as
defaults. This trace identifies an adaptation starting point, not an assertion
that its UAT result establishes protected TEST-to-PROD promotion.

The plugin currently separates related work across `starter_bootstrap.py`,
`target_plan.py`, `target_overlay.py`, `fabric_workspace_apply.py`,
`fabric_workspace_role_apply.py`, `snapshot_bootstrap.py`,
`snapshot_queue_plan.py`, and manual checklist/evidence helpers. These are
candidate internal components or consolidation targets, not a proposed list
for deletion: their callers and behavior must be mapped before removal.

`script-dependency-audit.md` lists all current plugin Python scripts with
statically discovered plugin callers and matching tests. Its stated limitations
apply: it does not establish dynamic or external call coverage. In particular,
removing CLI modes, generated scripts or schemas requires checking generated
templates, skill documentation and adopter compatibility as well as imports.

The reference's 30 `test_uat_bootstrap.py` tests passed on the inspected local
checkout using Python 3.11, with temporary output locations and bytecode writes
disabled. These are offline tests, not a live Fabric or Azure DevOps exercise.

The reference-derived UAT flow and its tests are the implementation baseline,
not merely examples for rebuilding each stage with unrelated helpers. Preserve
the native YAML managed-item format and existing interfaces where practical;
parameterize workspace, capacity, item scope, principals, protected resources,
source revision and pipeline settings. Add only the inputs and adaptations
needed for target isolation and the declared protected release contract. In
particular, the existing separate TEST and PROD builds do not supply a
TEST-verified artifact for PROD, so that requirement remains a real extension.
Run equivalent tests against the generalized set before treating it as a
replacement or removing existing helpers.

The plugin's full Python unittest discovery ran 249 tests: 242 passed and seven
were skipped. The five optional JSON-schema tests subsequently passed using the
cached `jsonschema` dependency. Two symbolic-link tests remain skipped because
the Windows environment did not permit creating the required links. All 77
Python scripts parsed, all six JSON schemas decoded, and strict OpenSpec
validation passed. The audit checked that all 40 tracked reference `cicd/`
files occur in the existing inventory and all 77 plugin scripts occur in the
static dependency inventory. These checks do not validate generated assets as
an integrated release, live permissions or Fabric runtime behavior.

The plugin contained 77 Python files in `scripts/` and 81 Python files in
`tests/` at the time of this audit; the reference had 17 tracked Python files
under `cicd/` (including its bootstrap test). These numbers describe different
scopes and do not establish that any particular file can be deleted. Not every
plugin script is generated into an adopter repository. The current
`lifecycle.py` argument parser exposes 42 mode choices; the intended experience
is a coordinated setup workflow with review and recovery, not 42 user steps.
