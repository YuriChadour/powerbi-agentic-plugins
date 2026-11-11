---
name: fabric-cicd
description: Plan and develop a reusable Fabric CI/CD lifecycle, including one-click workspace setup, Azure DevOps pipelines and governance, DEV Git integration, target-specific bootstrap, Power BI opt-in, immutable releases, protected deployments and recovery. Use when setting up, reviewing or operating Fabric data engineering CI/CD or its workspace and release workflows; coordinate endpoint-specific Fabric operations with specialist skills.
---

# Fabric CI/CD lifecycle

This skill is under development. It provides read-only discovery and planning,
local contract and source checks, reviewed offline starter and validation asset
generation, and partial protected-resource inspection. Coordinated workspace
bootstrap, protected deployment, promotion and recovery automation are not yet
implemented. Do not claim those operations are available or complete.

## Discover a repository

```powershell
py -3 <skill-path>/scripts/discover.py --repo <repository-path>
```

The JSON report identifies candidate source roots, existing CI/CD files, local
branch names and remote names. Folder presence is not approval to deploy.
Fabric Git connection, synchronization evidence and target mappings are
reported as unknown until established through authorized discovery. Pass an
explicit `--workspace-id <uuid>` to read Fabric's Git connection using a supplied
`FABRIC_READ_TOKEN`; this is read-only and requires authenticated workspace access. The command
never changes repository or external state and does not print remote URLs.
An optional `--evidence <path>` accepts non-secret JSON with `target_branches`
(`dev`, with optional `test` and `prod`), `fabric_git_connection` (`workspace_id`, `branch`,
`directory`) and `initial_sync_evidence` (`direction`, `result`,
`source_revision`). Supplied sections are reported as unverified and never
establish live state or authorize deployment.

`py -3 <skill-path>/scripts/lifecycle.py plan --repo <repo> --contract <target.json>`
and `status` return a redacted, read-only input assessment; they do not establish
release readiness. They enumerate unverified release requirements and never
authorize a deployment. Use the separate `save-plan` mode with `--output <new-file>`
to persist it explicitly, without overwriting existing files. Supply
`--managed-contract <managed-items.yml>` to compare a resolved target ID with
configured DEV, TEST and PROD. Name-only targets remain unresolved until a
separate authorized lookup; missing mappings remain unverified.
When a managed mapping is supplied, the selected source root, DEV branch,
managed item paths, types and dependencies must agree with it. Repository
identity and selected revision still require separate verification.
Add `--inspect-source` with the managed mapping to check that the exact selected
commit exists locally, is an ancestor of the configured DEV branch, and follows
the recorded initial-sync baseline. This does not authenticate the repository
remote or inspect the live Fabric Git connection.
Use `--inspect-remote <remote-name>` with a managed mapping to compare one
explicit local Git remote against the declared GitHub or Azure DevOps repository.
The target repository selector must be the repository name or its
provider-qualified path. Credential-bearing URLs and unrecognized hosts,
including GitHub Enterprise hosts, remain unknown; no remote URL is printed.
`--inspect-fabric-git` separately reads the mapped DEV workspace connection and
compares its provider, repository, branch, directory and sync head with the
managed contract and local Git. The historical initial-sync direction remains
recorded but independently unverified; this check does not approve release.
With an approved managed mapping, `--inspect-target` explicitly requests a
read-only Fabric lookup. ID lookup needs workspace access; name lookup requires
a complete tenant-admin workspace inventory to prove uniqueness or absence.
Unavailable or incomplete access stays unknown and never implies creation.
Follow the Fabric CLI skill's authentication and API-access intake before
using the optional lookup. Obtain the short-lived Fabric read token separately
and supply it through `FABRIC_READ_TOKEN`; lifecycle reads do not invoke a CLI
credential cache. Never place the token in the contract, command line or logs.
After an explicit workspace has been resolved, `py -3
<skill-path>/scripts/workspace_roles.py --workspace-id <uuid> --contract
<target.json>` can read direct role assignments for the selected identities.
It requires sufficient workspace access and reports principal types without
printing names. It does not prove effective access through groups or authorize
role changes or deployment. Incomplete pagination or unavailable access stays
unknown. Lifecycle `plan` and `status` can request the same read using
`--inspect-target --inspect-roles` alongside the approved managed mapping;
role inspection occurs only for a resolved existing target.
Add `--inspect-lakehouse-id <uuid>` with `--inspect-target` to read the
specified Lakehouse, compare its name and workspace, and inspect schema support
and SQL endpoint provisioning. The output excludes connection strings and
does not establish item bindings or deployment permission.
Add `--inspect-items` with `--inspect-target` to enumerate selected managed
logical IDs and types. An item not observed in the returned inventory is not
proof of absence and does not authorize creating a shell.
The offline `notebook_binding.py` helper compares a caller-supplied notebook
definition's default Lakehouse metadata with explicit workspace and Lakehouse
IDs. One percent-encoded UUID layer is supported; missing, malformed, duplicate
or repeatedly encoded identifiers remain unknown. A
match does not establish that the definition was read from the target.
The offline `pipeline_bindings.py` helper checks explicitly enumerated JSON
references against target workspace, Lakehouse and approved connection IDs.
It decodes one valid layer of percent-encoding in selected UUID values;
malformed or repeated encoding remains unknown.
It cannot prove that the enumeration covers every destination or that the
definition came from the target; it never authorizes workload execution.
For a resolved managed item, `item_connections.py` can explicitly read item
identity and connection metadata, compare observed connection IDs to the target
contract, and omit connection details. Fabric requires item read/write access
for this read; sensitivity labels or insufficient access can leave the result
unknown. Automatic connections without an ID also remain unknown. A matching
subset is not complete binding verification.
`protected_identity.py` provides an explicitly invoked read-only TEST/PROD
client-secret preflight. It requires the contract's approved tenant/client IDs
and `FABRIC_TENANT_ID`, `FABRIC_APP_ID`, `FABRIC_APP_SECRET` from the protected
job; it does not use developer credential fallbacks. A successful metadata read
requires `azure-identity` and does not prove Azure DevOps resource protection or
authorize a target write. The pinned deployment toolchain remains unfinished.
`key_vault_preflight.py` can explicitly test the approved contract's vault and
secret-name references using that same designated client-secret identity. It
returns only whether retrieval was observed, never the value, and does not
verify variable-group authorization or approve deployment. This path requires
the protected credential to be available before the Key Vault read.
With `--inspect-target` and an approved managed mapping, lifecycle `plan` or
`status` can explicitly request these reads with `--inspect-protected-identity`
and `--inspect-keyvault`. The credential variables are supplied by the protected
job; results remain non-authorizing and variable-group permissions remain a
separate check. Never place a secret in chat or command arguments.

## Validation-only asset generation

For explicitly approved Power BI mappings, `lifecycle.py validate-pbi --repo
<repo> --pbi-mapping <repo>/cicd/pbi-assets.yml` performs limited offline text,
JSON and credential-like-content checks. It reports `checked-unverified` and
does not perform PBIR or semantic-model validation or authorize deployment.
`pbi-plan --repo <repo> --pbi-mapping <mapping>` assesses Power BI independently
of Fabric Git. If a mapping declares Fabric prerequisites, supply an explicit
`--release-graph`; graph validation does not establish a successful release.
Use `pbi-validation-plan`, `pbi-validation-save-plan`, and
`pbi-validation-apply` to review, save, and apply a separate validation-only
pipeline for the approved repository mapping. Supply `--repo`, `--agent-image`
and `--python-version`; save requires `--output`, apply requires `--reviewed`,
and replacing existing files requires explicit `--replace` paths.

For a new repository, first supply an explicit valid managed-item mapping; use
`assets/templates/managed-items.yml` as a reference for its required fields.
`py -3 <skill-path>/scripts/starter_bootstrap.py plan --repo <repo>
--input-contract <mapping.json>` previews that mapping and the setup guide. Save
the review with `save-plan --output <new-file>`, then use `apply --reviewed <file>`;
approve existing file replacements individually with `--replace <path>`.
The review is bound to the resolved repository and file contents.
The lifecycle entry point exposes the same operations as `starter-plan`,
`starter-save-plan`, and `starter-apply`, using `--starter-contract` for the
supplied mapping.

After supplying a structurally valid `cicd/managed-items.yml`, review a
validation-only plan with `py -3 <skill-path>/scripts/validation_bootstrap.py plan
--repo <repo> --agent-image <image> --python-version <major.minor.patch>`.
The separate `save-plan` mode takes `--output <new-file>`. After reviewing the
saved diff, invoke `apply` with the same inputs and `--reviewed <file>`; add
`--replace <relative-path>` only for each explicitly approved existing file.
The saved plan is bound to the manifest and rendered bytes; stale plans stop.
This produces secretless source-validation scripts, pipeline examples and
path-filter policy instructions, not release pipelines or Azure DevOps policy
changes. Non-Python notebook cells and unsupported item types fail closed.
The validator checks required Git item file layouts and confirms metadata type
and logical ID against the manifest; it does not yet perform complete Fabric
definition-schema or live dependency validation.
Run the same secretless local checks through the lifecycle entry point with
`py -3 <skill-path>/scripts/lifecycle.py validate --repo <repo>
--managed-contract <repo>/cicd/managed-items.yml`. This mode needs no target
contract, credentials or network and does not approve a release.
The lifecycle entry point also offers `validation-plan`,
`validation-save-plan`, and `validation-apply`; provide the target contract,
the repository's `cicd/managed-items.yml` as `--managed-contract`, an explicit
`--agent-image`, and an exact `--python-version`. Save and apply use `--output`
and `--reviewed`, respectively. These modes generate validation assets only.

Preview a target-specific, pending manual checklist with
`py -3 <skill-path>/scripts/manual_checklist.py <target.json>`. To review a
repository file diff, add `--repo <repo> --target-key <target-key>`; use
`--save-plan <new-file>` to persist that review separately. Apply the reviewed
plan with the same inputs and `--reviewed <file>`, and explicitly approve any
replacement with `--replace cicd/targets/<target-key>/manual-verification.md`.
The plan is bound to the target contract and current file contents. This local
generation does not deploy, persist evidence, or establish verification. Record
results separately in the approved evidence location.
See `assets/manual-verification.md` for the separate result record and its
offline validation limits; a complete record is not authenticated evidence.

For an offline target overlay, run `py -3 <skill-path>/scripts/target_overlay.py
plan --repo <repo> --contract <target.json> --target-key <target-key>`. This
shows diffs for an isolated contract, pending checklist, structured pending
task list and separate evidence template, without resolving a
workspace or authorizing deployment. `save-plan` with `--output <new-file>`
persists a review; `apply` with the same inputs and `--reviewed <file>` applies
it. Explicitly approve each existing file replacement with `--replace <path>`.
When the contract contains explicit, resolved `binding_mappings`, the overlay
also includes a target-specific, item-file-scoped parameter file. Review every
source occurrence and verify destination and connection coverage before use;
generation alone establishes neither coverage nor target authorization.
`inspect-bindings` checks declared source literals against a digest-verified
snapshot. `render-config` previews a target-only fabric-cicd configuration after
checking the snapshot, extracted bytes, selected scope and parameter contents.
Keep extracted and parameter paths protected from concurrent changes; neither
mode verifies live targets, checks, approval or permission to deploy.
`config-plan`, `config-save-plan`, and `config-apply` review and create a
target-only `config.yml` in an explicitly chosen directory, with the same
snapshot, contract, extracted directory and parameter inputs plus `--config-dir`.
Save requires `--output`; apply requires `--reviewed`, and overwriting requires
`--replace config.yml`. The config contains execution-specific absolute paths.
Any changed contract or file makes the saved review stale. This is not yet the
coordinated workspace and deployment bootstrap.
The same local operations are available from the lifecycle entry point as
`overlay-plan`, `overlay-save-plan`, and `overlay-apply`, with `--repo`,
`--contract`, `--target-key`, and the corresponding `--output` or `--reviewed`
argument. Supply `--managed-contract` to check a target ID against configured
environment IDs before generating an overlay. A name-only target remains
unverified until a separate authorized resolution. Lifecycle overlay reviews
are bound to the supplied managed mapping as well as the target contract.
For a name-based rehearsal contract, overlay modes may also take an explicit
`--resolved-workspace-id <uuid>` and the managed contract. This creates a
target-specific contract with that ID without changing the original or shared
DEV/TEST/PROD mapping; IDs that alias those environments are rejected. The
review records the selected name and ID, but the ID remains caller-supplied
and must be independently read back from Fabric before protected use.
For a snapshot-declared item, `inspect-item-name` explicitly reads the target
inventory to report same-name candidates or conflicts. A missing candidate is
not proof of absence. `item-link-plan` derives a source-to-target candidate
from an explicitly selected item ID, and `item-link-save-plan` writes it only
to a selected new path. Both require the target and managed contracts, source
snapshot, digest and item path; link modes also require `--item-id`. Neither
establishes ownership or authorizes deployment. The lifecycle's
`--inspect-item-links` option can compare those candidate links during explicit
target and item inspection; link matches remain unverified.

`py -3 <skill-path>/scripts/package_git_source.py --repo <repo> --revision
<full-dev-commit> --output <new-file>` writes an immutable source snapshot from
that committed revision. Its digest establishes content identity only. The
snapshot is not a release artifact, has not authenticated live Git integration
or protected resources, and cannot authorize a deployment.
To select a subset of the declared managed items, repeat `--item <relative-item-path>`
for every chosen item and its dependencies. The snapshot retains the original
committed manifest and a derived selected manifest; missing dependencies or
ambiguous paths stop packaging. Omitting `--item` uses the whole declared scope.
Offline promotion and rollback candidate checks also revalidate the snapshot's
declared source scope and pinned inputs before considering supplied evidence;
passing them does not authenticate that evidence or authorize deployment.
`snapshot-plan`, `snapshot-save-plan`, and `snapshot-apply` can review and
render a source-only Azure Pipelines snapshot builder using explicit agent image
and Python version inputs. The producer and digest remain unverified until
authenticated separately; the builder does not configure or run deployment.
For the source-only pipeline, `scripts/snapshot_queue_plan.py plan` reads the
selected Azure Repos-backed pipeline and compares its YAML and source scripts
with the exact committed assets. Supply `--repo`, `--contract`,
`--managed-contract`, `--remote`, `--pipeline-id`, `--pipeline-name`,
`--agent-image` and `--python-version`. The plan is read-only. To save it,
use `save-plan` with the same inputs and `--output <new-review.json>`.
Show that exact plan and obtain explicit user approval before using `queue`
with the same inputs, `--reviewed <new-review.json>` and `--confirm`.
Queueing requires `AZURE_DEVOPS_READ_TOKEN` and `AZURE_DEVOPS_WRITE_TOKEN`,
only starts the source-snapshot builder, and has simulated-service coverage
only. It does not establish trusted producer protection or deploy anything.
Queue requests are not idempotent. If the result is unknown, inspect Azure
DevOps before deciding whether another request is appropriate.
The same workflow is available from `lifecycle.py` as `snapshot-queue-plan`,
`snapshot-queue-save-plan` and `snapshot-queue`, using `--source-pipeline-id`,
`--source-pipeline-name` and `--source-remote` for the selected source pipeline;
the queue action uses `--confirm-external-write` after explicit approval.
For an existing resolved target, `scripts/fabric_workspace_role_apply.py plan`
can review one direct role assignment using explicit `--contract`,
`--managed-contract`, `--workspace-id` and `--identity-id` inputs. The
identity's type must be declared in the contract; an existing different role
blocks the operation. Save a plan only when requested with `save-plan --output
<new-review.json>`. Show the exact plan and obtain explicit user approval
before `apply --reviewed <review.json> --confirm` with the same inputs. The
target-specific write guard must be `true` and `FABRIC_WRITE_TOKEN` must be
supplied for the selected authorized operator. The apply adds only that direct
assignment, rechecks it, and never changes a conflicting assignment. Effective
access, approved deployment identity and target deployment remain unverified.
It has simulated-service coverage only; inspect the workspace before retrying
an unknown result.
The lifecycle entry point provides the equivalent `role-plan`, `role-save-plan`
and `role-apply` modes; the last requires `--confirm-external-write` after
explicit approval.
For a named rehearsal target with an explicit capacity, `workspace-plan`
checks a complete tenant workspace inventory and the selected capacity using
`FABRIC_READ_TOKEN`; the read identity's capacity access is not proof that
the creating identity has access. Use `workspace-save-plan --output
<new-review.json>` only when a saved review is requested. Show the exact plan
and obtain explicit approval before `workspace-apply --reviewed <review.json>
--confirm-external-write`. Creation also requires the rehearsal write guard and
the selected authorized operator's `FABRIC_WRITE_TOKEN`. The operation only
creates or reuses the named rehearsal workspace; it does not create item shells,
grant roles, establish deployment readiness or delete incompatible targets.
It has simulated-service coverage only. Inspect an unknown result before retrying.
`scripts/write_guard.py` checks a resolved TEST, PROD or isolated rehearsal
workspace against both contracts and requires its named environment guard to
equal `true`. A passing
guard is only one precondition; it neither proves pipeline protection nor
authorizes a target write.
Use `rollback-plan` with an explicit target contract, snapshot, independently
trusted digest, prior verification record and expected producer to inspect a
candidate without writes; see `assets/recovery.md` for the command and limits.
For recorded TEST/PROD status, `status --release-evidence <record.json>` accepts
an explicit non-secret record and managed contract. It reports consistency as
unverified and does not authenticate the record or authorize promotion.
To inspect an archive against a digest obtained from independently trusted
evidence, use `py -3 <skill-path>/scripts/release_artifact.py verify --artifact
<file> --digest <sha256>`. The `extract` mode additionally requires `--output
<new-directory>`. Extraction requires a parent protected from untrusted
concurrent writers; a failed extraction can leave partial output that must not
be used. These commands check integrity only, not release provenance or approval.

For an implementation request, consult the lifecycle OpenSpec change and its
task state before continuing. Hand off to `jira-workflow` for the user-provided
ticket, `RESUME.md` record, work area and then bug/feature/story selection.
Stop if a selection or ticket is unresolved; use equivalent plain-text choices
when a structured selector is unavailable. Pass the resulting scope, work type
and ticket to the DevOps branch route. For exclusive Fabric data engineering
in an adopter repository, obtain its configured DEV branch and invoke the
existing `git-branch-guard` with `-Scope fabric-data-engineering-only` and
`-DevBranch <configured-name>`, plus the selected `-WorkType` and user-provided
`-Ticket`. Missing or invalid configuration stops work;
if the branch differs, apply normal branch checks and reuse. Power BI, other,
mixed and ambiguous work use normal branch rules. The plugin implementation
itself is not eligible. Do not implement a second guard.
Alternatively invoke `scripts/route_guard.py` with `--repo`, the actual
installed guard path as `--guard`, the resolved `--scope`, `--work-type` and
user-provided `--ticket`; supply `--dev-branch` only for exclusive Fabric data
engineering. It delegates the branch decision to the existing guard and does
not create or switch branches.
Fabric work is authored in DEV; protected release targets and identities are
configured explicitly. Do not deploy to DEV, infer production mappings, include
secrets in generated files, or weaken remote branch protections.

`assets/reference-inventory.md` records the reference asset dispositions; it is
provenance, not a runtime dependency or authorization to deploy. The planned
bundle must work without the reference repository and must not contain its
project-specific defaults.
`assets/reference-inventory-4a77113.md` records the later UAT snapshot.

See `assets/managed-items.md` for the explicit Fabric contract,
`assets/pbi-mapping.md` for the separate optional Power BI mapping contract and
`assets/target-contract.md` for bootstrap input validation. See
`assets/dev-authoring.md` and `assets/recovery.md` for authoring and recovery
guidance; these do not imply deployment or recovery automation is implemented.
`assets/adoption.md` covers separate Fabric and Power BI workspace procedures,
offline review and the protected setup boundary.
`scripts/scan_sources.py --root <repo> <relative-file>...` performs a bounded
heuristic check on explicitly selected files without echoing their contents.
It is not a complete secret-detection system or a release validation gate.
`scripts/governance_plan.py` contains an offline comparison helper for explicit
non-secret Azure DevOps resource requirements and caller-supplied inventories.
It does not discover resources, authenticate inventory provenance, configure
policies or establish protected-resource readiness.
With an explicit managed mapping, lifecycle `--inspect-ado-environments` can
read the selected TEST and PROD environment names using a separately supplied
short-lived `AZURE_DEVOPS_READ_TOKEN`. It never logs the token, does not invoke
Azure CLI authentication, and reports unobserved resources without claiming
they are absent. Checks, permissions, service connections and other governance
resources remain unverified.
The same token can be used with `--inspect-ado-resources <requirements.json>`
to read explicitly named service connections, variable groups and agent pools.
See `assets/azure-devops-discovery.md` for the non-secret input shape and
visibility limits. Neither lookup changes policies or protected resources.
The same guide describes the limited Fabric pipeline-permission adapter. Before
invoking its external apply mode, show the exact saved plan and obtain explicit
approval for that specific resource and pipeline. Re-read state after approval;
stale, open or unknown access blocks the change. Never infer approval from a
planning request.
An explicit service-connection requirement can include approved tenant and
client IDs for a redacted metadata comparison; a match still does not prove
credential usability or authorize deployment.
`--inspect-ado-checks <checks.json>` reads explicitly selected protected-resource
check types but does not verify their settings, approvers or permissions.
`--inspect-ado-permissions <permissions.json>` separately reads selected
pipeline permissions and whether a resource is open to all pipelines; missing
metadata remains unknown and the result cannot authorize deployment.
For an Azure Repos source, `--inspect-ado-pipeline-id <id>` checks the selected
pipeline and source repository. Add `--inspect-ado-branch-access <principal.json>`
to read one principal's DEV branch ACL. Contribute and push-bypass are reported
separately; group-derived effective access and policy outcomes remain unverified.
`--inspect-ado-build <build.json>` compares an explicitly selected successful
producer run with the selected DEV branch and revision. It does not authenticate
the artifact digest, retention, TEST result or protected approval.
`--inspect-ado-policy <policy.json>` compares an explicit repository, branch,
pipeline definition and ordered path filters against observed build policies;
it does not change policy or verify bypass permissions.
If an external setup action is declined or the Azure DevOps integration is
unavailable, run `py -3 <skill-path>/scripts/governance_recovery.py --reason
declined` or `--reason unavailable` to show `assets/azure-devops-manual.md` as
manual setup and recovery steps without changing repository files.
