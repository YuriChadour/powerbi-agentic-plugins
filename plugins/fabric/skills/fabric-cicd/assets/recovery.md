# Recovery and data engineering operating model

Treat source-controlled Spark notebooks as the initial authoring surface for
Lakehouse schema, Delta tables, transformations, validation and materialized
tables. Keep data pipelines focused on ingestion and orchestration. SQL views
or procedures are an explicit extension with their own deployment and recovery
contract; the SQL analytics endpoint remains a serving and readiness surface.

## Definition rollback

1. Stop dependent release stages and retain the failed run's target, managed
   scope, artifact digest, item-level outcomes and error evidence.
2. Select a retained known-good immutable artifact and verify its provenance,
   digest, prior target verification and retention. Explain the proposed target
   and changes; obtain the normal protected approval.
3. Revalidate target identity, managed scope, protected identity and permissions,
   target guard, current state and exclusive deployment lock. Redeploy the exact
   retained artifact through the protected path and verify managed definitions,
   dependencies and bindings.
4. Report any managed items introduced after the selected artifact as residual.
   Preserve them and all unmanaged items unless a separately approved deletion
   plan explicitly includes them. Record the result and remaining differences.

Do not call `unpublish_all_orphan_items()` as part of a selective deployment
or rollback: it can delete items of the selected types that are absent from the
artifact, including items outside the approved deletion plan. Microsoft's
[deployment tutorial](https://learn.microsoft.com/en-us/fabric/cicd/tutorial-fabric-cicd-azure-devops)
describes that behavior. Review any deletions separately.

The offline `compare_managed_definitions.py` helper can compare caller-normalized
expected and observed definition digests against explicit ownership and report
residual managed items. Its output is unverified: the caller must authenticate
the artifact and target reads, compare dependencies, and use the same definition
normalization on both sides. It never authorizes deletions.
For an individual Fabric `getDefinition` response,
`fabric_definition_parts.py` compares every inline base64 part with explicitly
supplied expected target-rendered bytes and fails closed on invalid encodings,
path collisions, missing parts or changed content. The caller must authenticate
the response and obtain expected bytes from the trusted artifact. It does not
fetch definitions, account for service-side normalization, compare bindings or
authorize deployment. [Fabric's API](https://learn.microsoft.com/en-us/rest/api/fabric/core/items/get-item-definition)
can require item read and write permissions even though fetching a definition
does not itself change the item.
`fabric_definition_read.py` provides an explicit opt-in read helper for one
resolved managed item, including bounded long-running-operation polling. It
requires `FABRIC_READ_TOKEN`, verifies workspace, item and logical identity,
and compares supplied expected bytes without returning definition contents.
The caller must establish the trusted artifact, target-rendered expectations,
exclusive lock and complete verification scope. This helper is not yet wired
into a protected deployment runner and has only been exercised with fixtures.
For an explicitly authorized read, supply `--contract <target.json>`,
`--managed-contract <managed.json>`, `--workspace-id <uuid>`, `--item-id
<uuid>`, `--item-path <managed-path>`, and `--expected-parts <parts.json>`.
The parts file maps exact definition-part paths to base64-encoded expected bytes;
it must come from the authenticated artifact after the approved target-specific
rendering. Do not put tokens in arguments or expected parts in logs.
The offline `rollback_selection.py` helper checks a supplied digest and
caller-authenticated verification history for the selected target and retention
window. It rejects invalid managed scope, definitions, excluded content and
unpinned inputs. It reports an unverified candidate only; protected approval, fresh
preflight and redeployment are not implemented by that helper.

To review a candidate without changing state, run `lifecycle.py rollback-plan
--repo <repo> --contract <target.json> --artifact <snapshot.zip> --digest
<trusted-sha256> --verification-record <record.json> --producer <producer>`.
The target contract must specify the workspace ID. The command rejects DEV and
checks that the record names the same target, digest, producer and successful
prior verification within the retention window. The verification `run_id` must
be a positive numeric run ID or a nonzero UUID. The candidate output includes
the run ID and verification and expiry times. A supplied record and digest
are not authenticated by this offline command; the result remains unverified,
requires normal approval and fresh protected preflight, and does not redeploy.

When the producer is Azure DevOps, `azure_devops_retention.py --organization
<org> --project <project> --build-id <run> --definition-id <pipeline>
--required-until <timezone-aware-ISO-time>` can read that run's retention
leases using `AZURE_DEVOPS_READ_TOKEN`. It never changes a lease and returns
unknown when the read or response cannot be verified. A covering lease prevents
automatic retention cleanup of that run; it does not verify the artifact,
prevent manual deletion, prove access controls or authorize a deployment.
See the [Azure DevOps retention lease API](https://learn.microsoft.com/en-us/rest/api/azure/devops/build/builds/get-retention-leases-for-build?view=azure-devops-rest-7.1).

For a read-only status summary, add `--release-evidence <record.json>` to
`lifecycle.py status` with the managed contract. The record contains `build`,
`test`, `approval`, and `prod` objects; `prod` may be null before promotion.
The build record contains `digest`, `revision`, `producer`, `run_id`, and
`expires_at`. TEST adds `build_run_id`, `target`, and `status` to its digest,
producer and run ID. Approval has `digest`, `producer`, `build_run_id`,
`run_id`, `test_run_id`, and `status`. A PROD record has `digest`, `target`,
`run_id`, `test_run_id`, and `status`. Supply full SHA-256/SHA-1 values and
workspace IDs; timestamps use ISO 8601 with a timezone. The summary reports
recorded consistency only: it does not authenticate the evidence source, prove
artifact retention, or authorize promotion.
TEST and PROD statuses are `succeeded`, `failed`, or `pending`; approval must be
`approved` for a consistent recorded promotion link.

An artifact rollback restores definitions. It does not restore Delta rows or
undo effects of pipelines, notebook execution, permissions or schedules.

## Delta data recovery

Delta recovery is a distinct operation. Identify and review the exact target,
tables, recovery version or timestamp, intended method, expected consequences,
and verification plan. Check retention and availability of the chosen recovery
point, dependencies and authorization before any data-changing command. Keep
schedules disabled as appropriate, obtain the required approval and exclusive
access, perform the approved recovery through the selected workload-specific
tool, and verify the resulting tables. Record recovery scope, point and outcome
separately from definition rollback evidence; never include secrets or row data.
If the recovery point is unavailable or a target or permission is ambiguous,
stop without modifying data and report the missing prerequisite.
