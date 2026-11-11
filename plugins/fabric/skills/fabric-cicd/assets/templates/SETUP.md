# Fabric CI/CD setup

This guide describes the currently available offline starter components. The
full workspace bootstrap, protected deployment and rollback runner are still
under development. Review each scope, target and protected resource before
applying any change.

## Prerequisites and inputs

- Select supported managed Fabric items and dependencies, source repository and
  root, DEV branch and the exact source revision. Establish and verify the DEV
  Git connection and initial synchronization baseline.
- Supply distinct DEV, TEST and PROD workspace mappings. For a separately
  selected rehearsal provide its workspace name or ID and capacity if creation
  is needed. Confirm target aliases, Lakehouse, connections and managed scope.
- Identify principal object IDs and required workspace roles. Configure protected
  deployment identity references, environments, service connections or variable
  groups, pipeline access, agent permissions and write guards. Keep secrets in
  protected resources; do not place them in repository configuration or logs.
- Select evidence storage, retention and timeout. Opt in to Power BI only with
  explicit source-to-workspace mappings and declared Fabric prerequisites.
- Review and commit a complete dependency lock for the actual deployment agent
  and Python version. The skill includes a Windows/Python 3.11 reference lock
  with hashes; it is not selected automatically and must be reviewed for the
  adopter's platform. A syntactically valid lock alone does not prove that all
  transitive dependencies are present or the runtime is compatible.

## Render and validate

For a new repository, supply an explicit valid workspace and managed-item
mapping using the installed skill's managed-items template as a reference.
Start with `py -3 <skill-path>/scripts/lifecycle.py starter-plan --repo <repo>
--starter-contract <mapping.json>`. Use `starter-save-plan` with the same inputs
and `--output <new-review.json>`, then `starter-apply` with the same inputs and
`--reviewed <new-review.json>` to create the supplied manifest and this guide.
The starter does not create cloud resources.

Use the installed skill's lifecycle entry point to review the target overlay:

```powershell
py -3 <skill-path>/scripts/lifecycle.py overlay-plan --repo <repo> --contract <target.json> --managed-contract <repo>/cicd/managed-items.yml --target-key <target-key>
```

Use `overlay-save-plan` with `--output <new-review.json>` to save the review,
then `overlay-apply` with the same inputs and `--reviewed <new-review.json>` to
apply it. Existing files require an explicit `--replace <relative-path>` per
file. The overlay includes a pending checklist, structured `manual-tasklist.json`
and an evidence template; none is verification evidence. The task list uses the
same check IDs as the separate evidence record.
If the target contract contains explicitly reviewed `binding_mappings`, the
overlay also contains a target-specific `binding-parameters.yml`. Review the
exact source occurrences, scope and destinations; generating it neither proves
complete binding coverage nor approves deployment.
Use `lifecycle.py inspect-bindings --repo <repo> --contract <target.json>
--artifact <snapshot.zip> --digest <trusted-sha256>` to check those literals
against the selected snapshot. Missing values block the check, and multiple
occurrences require review. Complete binding coverage remains unverified.

Use `validation-plan`, `validation-save-plan`, and `validation-apply` with the
same `--repo`, `--contract`, and `--managed-contract` inputs, plus
`--agent-image <hosted-image>` and `--python-version <major.minor.patch>`; omit
`--target-key` for these modes. They render the secretless validation
bundle. Inspect its diff and approve replacements explicitly. The generated
source validator checks supported item files and metadata but does not yet
provide complete schema or live dependency verification. Non-Python notebook
cells and unsupported item types fail closed.
Save its review with `--output <new-validation-review.json>` and apply with
`--reviewed <new-validation-review.json>`; `validation-apply` also accepts an
explicit `--replace <relative-path>` for each reviewed replacement.
Validate locally with `py -3 <skill-path>/scripts/lifecycle.py validate --repo
<repo> --managed-contract <repo>/cicd/managed-items.yml`, or run the generated
`py -3 <repo>/cicd/validate_source_tree.py --repo <repo> --manifest
<repo>/cicd/managed-items.yml`. Both checks are offline and credential-free.

To review a source-snapshot pipeline, run `lifecycle.py snapshot-plan --repo
<repo> --agent-image <hosted-image> --python-version <major.minor.patch>`. Use
`snapshot-save-plan` with `--output <new-review.json>`, then `snapshot-apply`
with `--reviewed <new-review.json>`; approve any existing-file replacements
with `--replace`. To include a reviewed lock in the same diff, supply the same
`--lock-source <lock-file>` to all three commands. With no lock source the
generator leaves any existing lock untouched; the selected DEV commit must
contain a valid `cicd/requirements-fabric-cicd.lock` before packaging. The
generated, manually queued pipeline packages the selected
DEV checkout and publishes a source snapshot. It does not authenticate producer
provenance, configure retention, deploy to any workspace or grant approval.
Protect its definition and verify the producer, exact run and digest separately.
The skill's `snapshot_queue_plan.py` can prepare a read-only plan for an exact
Azure Repos source commit and pipeline. `save-plan` explicitly writes a new
review file; after the exact plan is approved, `queue --reviewed <review.json>
--confirm` sends one queue request using the same inputs. This is a source-only
build, not target deployment. The feature has simulated-service coverage only;
check Azure DevOps before retrying an unknown result to avoid duplicate runs.
The artifact includes the snapshot and a build metadata record. Treat that
record as a claim until it is compared with the authenticated producer run;
the record itself is not proof of provenance.
The supplied snapshot YAML uses Pipeline Artifacts for Azure DevOps Services;
Azure DevOps Server requires a separately reviewed artifact-publishing adapter.
To include the separate protected-job Key Vault example, add
`--include-key-vault-example` to all three snapshot review/apply commands. It
is not referenced by the source-snapshot or secretless validation pipeline.

For explicitly opted-in Power BI scope, supply an approved
`cicd/pbi-assets.yml` and use `lifecycle.py validate-pbi --repo <repo>
--pbi-mapping <repo>/cicd/pbi-assets.yml`. Use `pbi-validation-plan`,
`pbi-validation-save-plan`, and `pbi-validation-apply` to review and generate
the separate Power BI validation pipeline with explicit agent and Python inputs.
These source checks do not validate PBIR schemas or semantic-model behavior.
Use `pbi-plan` with that mapping to assess a Power BI-only scope without a Fabric
target. If it declares Fabric prerequisites, include `--release-graph` and
verify the required Fabric release separately before promotion.

## Plan and configure

Run `py -3 <skill-path>/scripts/lifecycle.py plan --repo <repo> --contract
<target.json> --managed-contract <repo>/cicd/managed-items.yml` and review target, scope, identity,
protected resources, artifact provenance and intended effects. Saving a redacted
plan is a separate explicit action: repeat the command with `save-plan` in place
of `plan` and add `--output <new-plan.json>`. Run `status` with the same inputs
to inspect the current assessment without saving. Resolve missing or ambiguous values before
continuing. Review the proposed Azure DevOps resource changes, then apply only
approved changes and verify protected resource access without printing secrets.
A narrowly scoped, separately reviewed pipeline-permission adapter is available;
other automatic Azure DevOps configuration is still under development. Use the
installed skill's `assets/azure-devops-manual.md` for manual setup and recovery.
Read-only Fabric and Azure DevOps discovery require separate, short-lived read
tokens and explicit inspection flags documented in the installed skill; do not
put tokens in contracts, command arguments, reports or repository files.
For a named rehearsal target with an approved capacity, `workspace-plan`
compares a complete tenant workspace inventory and checks that capacity is
active. `workspace-save-plan` saves an explicitly requested review. After the
exact plan is approved, `workspace-apply` requires `--reviewed`,
`--confirm-external-write`, the rehearsal guard, and the authorized operator's
`FABRIC_WRITE_TOKEN`. This creates or reuses only the selected workspace; item
shell creation and deployment remain separate and unfinished. The adapter has
simulated-service coverage only and an unknown result must be inspected before
retrying.
Workspace, role and source-queue results include a hash of their reviewed plan
to help correlate the result with that review. The hash is not authenticated
evidence; retain the plan and result in the approved evidence location and
revalidate the actual service state before continuing.
After a rehearsal workspace ID is independently read back, use the normal
`overlay-plan` / `overlay-save-plan` / `overlay-apply` workflow with the
managed contract and `--resolved-workspace-id <uuid>` to produce an isolated
target contract and checklist. The source name-based contract and shared
DEV/TEST/PROD workspace mapping remain unchanged. The overlay records a
caller-supplied, unverified ID and does not substitute for target preflight.
For an existing resolved target, the lifecycle's `role-plan` and
`role-save-plan` modes can review a single direct assignment selected by
`--workspace-id` and `--identity-id`. The identity must include its principal
type in the target contract. After the exact review is approved, `role-apply`
requires `--reviewed` and `--confirm-external-write`, the target write guard,
and the authorized operator's `FABRIC_WRITE_TOKEN`. It never changes a
conflicting existing role. This adapter has simulated-service coverage only.

## Deploy and verify

The intended release path is to review the exact DEV revision, build one
immutable artifact, use the protected TEST path, and retain digest, target and verification
evidence. Promote the same TEST-verified digest to PROD only under the release
contract and protected approval. Release pipelines must reject DEV as a target.
The protected build, deployment and promotion runners are not yet implemented;
the source snapshot and integrity commands do not authorize deployment.
For offline source inspection, `py -3 <skill-path>/scripts/package_git_source.py
--repo <repo> --revision <full-dev-commit> --output <new-snapshot.zip>` creates a
snapshot of the selected committed scope. The emitted digest identifies its
contents; independently authenticated producer, approval and verification
evidence are still required before a release.
Add `--item <relative-item-path>` for each selected managed item and every
dependency to package a subset; omitting it packages the whole declared scope.
After extracting a snapshot against an independently trusted digest, the
`config-plan`, `config-save-plan`, and `config-apply` modes can review and create
a target-only configuration in an explicitly selected execution directory. See
the installed skill's `assets/target-contract.md` for the required snapshot,
target and parameter arguments. This does not verify or authorize a deployment.
For a separately selected isolated target, definition deployment and developer
verification are distinct results. Follow the generated workload-specific
manual checklist; record target, artifact digest, run IDs and outcomes. A
pending checklist is not verification. Runtime data checks and ingestion require
explicit selection and authorization; schedules remain disabled.
Store the completed, redacted result in the approved evidence location for the
configured retention period. The generated evidence template is pending until
an operator records results; offline record checks cannot authenticate them.

## Resume, troubleshoot and recover

Resume only after revalidating the target, source revision, permissions,
contract, protected resources and deployment lock. Preserve existing unrelated
items and collect redacted stage diagnostics. For definition rollback, select a
retained known-good artifact, repeat protected approval and target preflight,
redeploy it, verify the result and report residual managed items. Delta data
recovery is a separately reviewed operation with an explicit scope and recovery
point; it is not implied by definition rollback. Follow the installed skill's
recovery guidance for prerequisites and evidence.
If validation fails, inspect its field-specific errors, correct the supplied
mapping or source, and regenerate any stale review before retrying. If Azure
DevOps access is unavailable or configuration is declined, use the manual
recovery guide; do not treat unobserved resources as absent. If deployment or
verification partially fails, stop dependent stages and retain redacted item
results before selecting any recovery action.
