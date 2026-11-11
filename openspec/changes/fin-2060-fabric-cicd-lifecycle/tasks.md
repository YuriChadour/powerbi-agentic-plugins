## 1. Discovery and repository contracts

- [x] 1.1 Implement repository discovery for `fabric/`, `pbi/`, `cicd/`, Git remotes, target branches, Fabric Git connection state, initial synchronization evidence, and existing pipeline assets; verify the plan distinguishes Fabric-only, Power BI-only, mixed, and unconfigured repositories.
- [x] 1.2 Define and validate `cicd/managed-items.yml` for DEV/TEST/PROD workspaces, DEV branch mapping, protected resources, items, dependencies and exclusions; validate the initial workspace-to-branch baseline.
- [x] 1.3 Define a separate `pbi-assets.yml` contract for Power BI source-to-workspace mappings and Fabric prerequisites; verify a `pbi/` folder alone does not trigger Power BI or Fabric deployment setup.
- [x] 1.4 Add explicit cross-domain dependency validation so a Power BI release can require a successful Fabric release without sharing workspace credentials; verify invalid or cyclic dependency fixtures are rejected.

## 2. Repository bootstrap and templates

- [x] 2.1 Inventory all 29 tracked files in Analytics Reporting `cicd/` at commit `db118e88dff09f5c422a4351eeb024d8ba539cf0`, record each file's disposition and provenance, and verify the inventory matches the source tree.
- [ ] 2.2 Generalize the connected reference bootstrap, packaging, deployment and verification dependency set and the necessary dependency inputs and guidance into a versioned skill bundle; verify no project-specific identity, workspace, item list, secret, or operational record becomes a default.
- [ ] 2.3 Parameterize the applicable reference pipeline YAML and configuration, adapting TEST and PROD to promote one TEST-verified artifact while preserving independent Power BI and Key Vault examples; verify every YAML reference in both dated inventories has a documented disposition and all rendered cross-file paths resolve.
  - Progress: secretless Fabric and opt-in Power BI validation templates, a source-snapshot pipeline, a separately selected Key Vault example, and a Windows/Python 3.11 reference lock are available. Protected release wrappers and the remaining configuration files are pending.
- [x] 2.4 Implement a minimal-input offline bootstrap with a single validation entry point; verify a synthetic adopter can render and validate without the reference checkout or network access, and missing placeholders fail with actionable errors.
- [ ] 2.5 Add idempotent templates for manifest/configuration, dependency locks, validation entry points, release packaging, deployment guards, post-deployment checks, and lifecycle documentation; verify bootstrap produces a reviewable diff and preserves unrelated files.
- [ ] 2.6 Reconcile basic source checks with the reference and existing pipeline flow; retain only useful checks, avoid requiring a separate generated source-validation pipeline, and distinguish file checks from Fabric runtime verification. Verify repository-only checks do not request Fabric deployment credentials.
  - Progress: standalone validation assets exist, but their necessity and integration must be reassessed against the simplified contract before this task is complete.
- [x] 2.7 Document Data Engineering extension authoring, review and commit to DEV, initial workspace-to-branch synchronization, and deliberate DEV revision selection for release.
- [ ] 2.8 Generate shared release-stage templates plus thin `fabric-test.yml` and `fabric-prod.yml` wrappers with target-specific configuration; verify both consume the same immutable artifact without repository checkout or rebuild and no DEV deployment wrapper is generated.
- [ ] 2.9 Generate immutable release and protected TEST/PROD deployment templates for the Fabric scope; verify the artifact includes revision, manifest, dependency, and content-hash metadata.
- [ ] 2.10 Generate Power BI validation/release assets only when `pbi-assets.yml` contains an explicit approved mapping; verify Fabric-only repositories receive no Power BI pipeline files.
  - Progress: the explicitly approved mapping can generate a separate secretless validation pipeline; Power BI release assets and promotion remain pending.
- [ ] 2.11 Generate target-specific TEST/PROD write guards, protected environment and service-connection references, and verification/audit assets; verify missing guards stop before writes and repeated TEST deployment is idempotent.
- [ ] 2.12 Provide one coordinated setup entry point based on the parameterized reference workflow, with reviewable planning and status, resume and recovery as needed; verify planning and status do not mutate repository or external state and internal stages do not require separate user commands.

## 3. Azure DevOps governance configuration

- [ ] 3.1 Implement read-only discovery and diff planning for path-scoped Azure Repos policies, environments, service connections, variable groups/Key Vault references, agent pools, and protected checks; verify the plan reports exact missing or conflicting resources and does not introduce Azure Boards policy by default.
- [ ] 3.2 Plan and, after confirmation, configure direct DEV commit permissions and policies for Fabric data engineering and retain feature/bugfix branch and PR policies for Power BI and other work; verify idempotency and scope.
- [ ] 3.3 Configure protected `fabric-test` and `fabric-prod` environments, approved target-specific deployment identity/service-connection references, and agent-pool permissions without exposing secret values; verify unauthorized or missing protected resources block readiness.
- [ ] 3.4 Add protected variable-group and Key Vault connectivity preflight; verify the required secret can be retrieved by the approved identity without logging its value and that failures stop before deployment.
- [ ] 3.5 Keep Fabric and Power BI governance resources separately scoped; verify Power BI policy changes cannot grant Fabric deployment permissions and vice versa.
- [x] 3.6 Provide manual recovery instructions when the user declines an external write or the Azure DevOps CLI/API is unavailable; verify repository files remain unchanged in that case.

## 4. DEV authoring and release validation

- [ ] 4.1 Establish and validate the DEV workspace-to-branch integration and initial baseline.
- [ ] 4.2 Exercise extension authoring in DEV and committing resulting definitions to the DEV branch.
- [x] 4.3 Integrate the branch-guard change’s scope-first intake and DEV exception; verify work area precedes bug/feature/story and Power BI, other and mixed work retain their applicable rules.
- [ ] 4.4 Review pending workspace changes, commit selected supported items to DEV, and validate a deliberately selected DEV commit; verify validation failures block release and validation never writes to Fabric.
- [ ] 4.5 Verify packaging uses the exact selected DEV commit and release pipelines reject DEV as a target.
- [ ] 4.6 Verify TEST deployment excludes operational state and publishes verification and integration evidence.

## 5. Release, deployment, and evidence

- [ ] 5.1 Implement source, manifest, secret, dependency, and excluded-data validation before packaging; verify invalid or incomplete source cannot produce a release artifact.
- [ ] 5.2 Build an immutable Fabric artifact from the exact selected DEV revision; verify the package records content hashes, resolved manifests, pinned dependencies, approved TEST/PROD identity references, and artifact identity without secret values.
- [ ] 5.3 Implement protected TEST and PROD deployment preflight and identity checks; verify mismatched revisions, manifests, identities, guards, approvals, or inputs stop before any target write and PROD requires successful TEST.
- [ ] 5.4 Add post-deployment checks and audit records for both TEST and PROD managed definitions, dependencies, generated companion availability, and policy state, including configured TEST execution/integration checks; verify partial failures stop dependent actions and retain item-level evidence.
- [ ] 5.5 Add rollback selection based on a prior known-good immutable artifact and digest with target verification history; verify rollback requires the same protected approval and target preflight as a normal release.
- [ ] 5.6 Add optional Power BI promotion ordering after successful Fabric prerequisites; verify Power BI-only releases remain independent and mixed releases respect the declared dependency graph.
- [ ] 5.7 Bind trusted producer/run, artifact digest, TEST verification, approval, and PROD consumption in retained access-controlled evidence; verify TEST failure, mismatches, missing evidence, or expired artifacts block PROD and no second build occurs.
  - Progress: offline evidence comparisons, Azure DevOps producer and retention reads, and a source-artifact retrieval helper have focused tests. Retrieval has only simulated-service coverage; protected producer, TEST evidence, approval, retention, and PROD consumption are not yet bound end to end.
- [ ] 5.8 Compare deployed supported definitions and dependencies to the artifact and track managed inventory and approved deletions; verify rollback reports introduced residual items and preserves unmanaged resources.
- [x] 5.9 Extend release status and recovery evidence with TEST and PROD target identities, artifact digests, verification outcomes, and promotion linkage; verify a known-good rollback selection shows its digest and prior verification history.

## 6. Fabric orchestration and security integration

- [x] 6.1 Route cross-workload CI/CD requests from `FabricDataEngineer` to the new lifecycle skill; verify existing specialist Fabric skills remain the owners of endpoint-specific implementation.
- [x] 6.2 Consume the `fin-2060-fabric-de-branch-guard` capability rather than duplicating its implementation; verify scope, selected work type, Jira handoff and DEV branch configuration reach the guard.
- [ ] 6.3 Enforce approved TEST/PROD deployment identities; verify no fallback to developer credentials occurs.
- [ ] 6.4 Redact tokens, passwords, connection strings, and secret values from command output, reports, and build artifacts; verify secret-scan fixtures pass for normal and failure paths.

## 7. Tests, reference bootstrap, and rollout

- [x] 7.1 Add unit fixtures for manifest parsing, mixed-scope routing, dependencies, source validation, excluded content and reports.
- [ ] 7.2 Test bootstrap idempotency, scoped branch routing, DEV commit selection and validation, immutable artifacts, protected deployment and rollback; verify TEST failure blocks PROD and PROD receives the TEST-verified digest.
- [x] 7.3 Run the orchestrator in report-only mode against the reference Analytics Reporting `cicd/` asset map; verify existing assets are inventoried before any generated replacement is proposed.
- [x] 7.4 Validate templates and secretless source checks offline; exercise release gates with controlled fixtures, and report protected-resource connectivity and live TEST/PROD promotion as unverified until separately tested.
- [x] 7.5 Validate OpenSpec artifacts and document adoption, dry-run, confirmation, rollback, and separate Fabric/Power BI workspace procedures; verify the final status reports all planning artifacts complete.

- [ ] 7.6 Apply skill-creator guidance to the Fabric lifecycle skill triggers, inputs and handoffs; after installation test selected harnesses independently for discovery, scope-first intake, DEV routing and release entry points, including plain-text fallback. Record unavailable or unselected harnesses as unverified.
  - Progress: skill metadata validation passes and evaluation prompts are present. Installed Codex and Copilot discovery and invocation tests remain pending.

## 8. Installed skill testing

- [ ] 8.1 After offline checks pass, install the relevant plugin skills for the selected Codex and Copilot harnesses using their supported installation workflows; record source revision and installed version.
- [ ] 8.2 Verify discovery separately in each selected harness; verify Codex through installed skills and agents and Copilot through its plugin list, and record unavailable harnesses as unverified.
- [ ] 8.3 Invoke installed skills against a controlled test context for scope and branch routing, read-only planning, offline starter rendering, validation, and failure and recovery behavior; retain results.
- [ ] 8.4 Exercise Fabric-only and explicitly opted-in Power BI paths and declared cross-domain dependency behavior from the installed skills; report untested paths rather than inferring success.
- [ ] 8.5 If a live exercise is separately selected, resolve explicit scope, target, permissions and protected resources before execution; retain redacted results and distinguish live verification from offline tests.

## 9. Target-neutral bootstrap and recovery

- [x] 9.1 Add explicit target name/ID and capacity inputs, isolated rehearsal target planning and target-ID alias checks; verify existing DEV/TEST/PROD mappings remain unchanged and plan/status make no writes.
- [x] 9.2 Generate target-specific deployment configuration from versioned plugin scripts/templates and package selected revision definitions without rebuilding business logic; verify idempotency, diffs and preservation of unrelated files.
- [ ] 9.3 Verify schema-enabled Lakehouse, endpoint, identities, managed shells, notebook Lakehouse bindings and pipeline workspace/Lakehouse/connection destinations; test missing, mismatched and encoded references.
  - Progress: read-only Lakehouse, endpoint, identity, connection, and binding checks have fixture coverage. For a null target logical ID, inventory and definition checks can compare an explicit snapshot-bound source-to-target link; link provenance and approved shell creation or adoption remain unverified.
- [ ] 9.4 Enforce an exclusive lock for deployment through verification and require explicit selection of data-writing runtime checks; verify schedules remain disabled and unexpected target writes fail closed.
- [x] 9.5 Document and validate Spark-first data engineering, protected artifact rollback, separately reviewed Delta recovery and residual-item handling.
- [ ] 9.6 Require an approved evidence location and retention period, record provenance-bound redacted results and revalidate mutable state on resume; test target and permission changes.

## 10. One-click reference reconciliation and operator setup

- [x] 10.1 Inventory every tracked `cicd/` file at Analytics Reporting commit `4a77113ec051907c3e10e6da9d4a89e62bfb58ea` alongside the historical baseline; record per-file provenance, dependencies, disposition, modifications and tests, distinguishing reference task claims from independently verified evidence.
- [ ] 10.2 Starting with the reference's tested behavior, generalize `uat_bootstrap.py`, `create_uat.ps1`, target/plan/result/evidence/tasklist schemas, `release_contract.py`, `compare_release.py`, notebook validation, UAT YAML and bootstrap tests as a compatible set; preserve native interfaces where practical and verify no reference-specific workspace, capacity, identity or item defaults enter the bundle.
- [x] 10.3 Define and validate the adopter input contract, including source revision, target and capacity, managed scope and dependencies, principal object IDs and roles, protected resources, write guard, verification selection, timeout, evidence location and retention; test missing, ambiguous and inconsistent inputs.
- [ ] 10.4 Implement coordinated plan, approved apply and optional queueing with isolated overlays, schema-enabled Lakehouse readiness, exact managed shells and identity readback; test incompatible targets, target aliasing, two-target isolation, protected preflight and the authorized `FeatureNotAvailable` fallback.
  - Progress: read-only planning, isolated overlays including caller-selected rehearsal workspace IDs, capacity and identity checks, Lakehouse readiness, reviewed rehearsal workspace creation or reuse, a source-snapshot queue operation, and single-principal direct role assignment are implemented. External operations have simulated-service coverage only; coordinated bootstrap, shell creation, authorized fallback, and deployment queueing remain pending.
- [x] 10.5 Keep plan/status free of local and external writes; offer separately requested redacted plan persistence to an explicit location, and test both modes and secret exclusion.
- [ ] 10.6 Generate isolated-target deployment and an adopter-specific manual verification checklist with separate evidence; verify deployment does not run workloads, pending verification is not reported as success, and optional automation requires explicit selection.
  - Progress: target-specific manual checklists, task lists, and separate pending evidence templates are generated. Isolated-target deployment and its end-to-end verification remain pending.
- [ ] 10.7 Revalidate target, roles, source revision, target contract, protected resources and lock on resume; test changed state and incomplete stages without duplicate or destructive actions.
- [x] 10.8 Generate and validate `SETUP.md` covering prerequisites, permissions, inputs, offline bootstrap, plan and explicit persistence, approved apply, protected setup, deployment, manual verification, evidence, resume, troubleshooting and rollback.

## 11. Simplify around the reference workflow

- [x] 11.1 Audit the plugin against the reference one-click setup and release flow; record concrete consolidation candidates, verification limits and preservation requirements in `implementation-audit.md`.
- [ ] 11.2 Trace the compatible reference bootstrap, release and verification dependency set through an adopter workflow; map existing plugin helpers, generated files and callers to required behavior before replacing or removing anything.
  - Progress: the reference path, its 40-file inventory, the plugin's 77-script static caller inventory, and concrete format, packaging and promotion differences are recorded in `implementation-audit.md` and `script-dependency-audit.md`. Dynamic and adopter-facing callers still need tracing during migration.
- [ ] 11.3 Consolidate overlapping setup entry points and generated artifacts around the reviewed workflow; preserve target isolation, protected writes, revision and artifact provenance, and separate deployment and verification results. Verify a synthetic adopter can follow the simplified flow.
- [ ] 11.4 Reconcile tests and documentation with the simplified workflow; verify offline checks do not claim Fabric runtime success and retain focused coverage of security and failure behavior.
- [ ] 11.5 Prefer the reference YAML manifest and workspace mappings as the adopter-facing baseline; reconcile additional required contract fields without forcing an unrelated replacement format, or provide an explicit tested migration if preserving the format is impractical. Verify the reference input does not fail merely because the plugin currently expects JSON syntax in a `.yml` file.
- [ ] 11.6 Adapt reference packaging and TEST/PROD pipelines to include only approved release scope and required tooling, exclude data and secrets, and promote the exact TEST-verified artifact rather than rebuilding it for PROD; test mismatched and unintended inputs.
