# Read-only Azure DevOps discovery

Supply a short-lived, appropriately scoped Entra bearer token through
`AZURE_DEVOPS_READ_TOKEN` using your approved secret-delivery mechanism. The
lifecycle does not acquire or persist it. Supply the organization **name** and
project name in the target contract; no organization or project is inferred.

With a valid managed contract, `--inspect-ado-environments` inspects the TEST
and PROD environment names from that contract. Optional
`--inspect-ado-resources <requirements.json>` reads an explicit array of
non-secret resource names, for example:

```json
[
  {"kind": "service_connection", "name": "replace-with-approved-connection"},
  {"kind": "variable_group", "name": "replace-with-approved-group"},
  {"kind": "agent_pool", "name": "replace-with-approved-pool"}
]
```

Results are in input order and use indexes rather than echoing resource names.
Responses may be filtered by the caller's permissions; `not-observed` is not
proof of absence. Enumeration does not verify pipeline access, approvals,
exclusive locks, Key Vault connectivity or agent-pool permissions. An observed
service connection's reported readiness is not authorization to deploy.
Read failures, partial pages, malformed responses and unavailable credentials
remain unknown; never paste tokens or variable values into the requirements.

`--inspect-ado-checks <checks.json>` can inspect explicitly selected resource
IDs and check types using a separate requirements file:

```json
[
  {"resource_type": "environment", "resource_id": "replace-with-resource-id", "check_types": ["Approval", "Exclusive lock"]}
]
```

Supported resource types are `environment`, `endpoint`, `variablegroup`, and
`queue`. An observed enabled check does not establish correct approvers, check
settings, pipeline permissions or a successful approval. Missing `isDisabled`,
partial responses and access failures remain unknown.

`--inspect-ado-policy <policy.json>` compares one explicit build-validation
policy against a repository ID, exact branch, pipeline definition ID, and
ordered path filters:

```json
{
  "repository_id": "<repository-uuid>",
  "ref_name": "refs/heads/<branch>",
  "build_definition_id": 123,
  "path_filters": ["/fabric/*", "/cicd/fabric-validation.yml"]
}
```

Replace every illustrative value with the reviewed target values. The comparison
checks that the selected policy is enabled, blocking, automatically queued, and
uses the exact scope and filters. Inherited, broader or differently configured
policies are reported as conflicts or unverified; the lookup does not change
them or verify bypass permissions.
# Pipeline permissions

`--inspect-ado-permissions <requirements.json>` explicitly reads pipeline
permissions for each selected protected resource. The file is a JSON array of
objects with `resource_type` (`environment`, `endpoint`, `variablegroup`, or
`queue`), `resource_id` (string) and positive integer `pipeline_id`. Results
separately report the selected pipeline's observed authorization and open access
to all pipelines. Missing open-access metadata remains unknown. This inspection
does not prove the identity, checks or authorization to deploy.

API reference: https://learn.microsoft.com/en-us/rest/api/azure/devops/approvalsandchecks/pipeline-permissions/get?view=azure-devops-rest-7.1

For a reviewable diff, `azure_devops_permission_plan.py plan --organization
<org> --project <project> --scope <fabric-or-power-bi> --requirements
<requirements.json>` reports the exact resource IDs and pipeline IDs that
would need authorization. Use `save-plan` with an explicit new `--output` path
only when a saved review is requested. Open access and unreadable access block
the plan; the tool does not close open access automatically. Resource ownership,
pipeline identity and checks still require independent verification. This is a
read-only plan; automatic application is not implemented.

For an Azure Repos-backed source in the same organization, lifecycle `plan` or
`status` accepts `--inspect-ado-pipeline-id <id>` with the managed contract.
The read checks that the selected pipeline ID has the contract's pipeline name
and points to the configured source repository. If permission requirements
are also supplied, every requested pipeline ID must match. A match does not
verify protection of the pipeline definition, its templates, checks, or the
artifact download. GitHub and cross-organization source linkage remain
unverified by this adapter.
For one selected Azure DevOps principal, add `--inspect-ado-branch-access
<principal.json>` to that lifecycle read. The file contains only
`{"descriptor":"<Azure-DevOps-identity-descriptor>"}`. The branch, project
ID and repository ID come from the matched managed source and pipeline, not
from caller-supplied arbitrary ACL paths. The result reports `contribute` and
`bypass_policies_when_pushing` separately without printing the descriptor.
Group membership, all effective access and branch-policy effects remain
unverified; the check never grants permissions. See the [Git branch token
format](https://learn.microsoft.com/en-us/previous-versions/azure/devops/integrate/previous-apis/security/tokens?view=tfs-2017)
and [Azure Repos branch permissions](https://learn.microsoft.com/en-us/azure/devops/repos/git/branch-permissions?view=azure-devops).
With `--inspect-ado-permission-targets` and explicit permission requirements,
the read also matches selected environment IDs and service-connection IDs to
the TEST or PROD contract. Service-connection matching requires the contract's
tenant and client IDs and ready identity metadata. Agent pools and variable
groups are not matched by this adapter and remain unknown. These reads do not
verify approvals or effective access and do not apply the plan.

`azure_devops_fabric_permission_apply.py` provides a narrower reviewed apply
for **one** TEST or PROD environment or approved service connection and one
Azure Repos-backed pipeline at a time. Supply `--contract`, `--managed-contract`
and `--requirement` JSON files. Run `plan`, then `save-plan --output <new-file>`
after review. Only after the resource owner explicitly approves that exact
change may `apply --reviewed <file> --confirm` run. The adapter re-reads the
pipeline, target resources and permission before writing, refuses open access,
changes only the selected pipeline authorization, and performs readback. A
write or readback failure is `unknown`; inspect the target before any retry.
Plan and readback use `AZURE_DEVOPS_READ_TOKEN`; apply additionally uses an
explicitly supplied `AZURE_DEVOPS_WRITE_TOKEN`. Neither token belongs in the
contract or command arguments. This adapter cannot configure checks, pools,
variable groups, branch policies, Power BI resources, or deployment; it does
not establish pipeline-definition protection or grant release readiness. It has
been tested with controlled fixtures only and has not been exercised live.
The same adapter is available through `lifecycle.py permission-plan`,
`permission-save-plan` and `permission-apply`. Supply `--repo`, `--contract`,
`--managed-contract` and `--permission-requirement`; save with `--output` and,
only after explicit approval, apply with `--reviewed` and
`--confirm-external-write`. The permission requirement contains exactly
`resource_type`, `resource_id`, `pipeline_id` and `pipeline_yaml` for one
selected resource. The YAML value is an explicit repository-relative path; it
must match the pipeline definition and cannot be under the Power BI root.

```json
{
  "resource_type": "environment",
  "resource_id": "<resolved-environment-id>",
  "pipeline_id": 123,
  "pipeline_yaml": "cicd/fabric-test.yml"
}
```

The example is illustrative: resolve and review every value for the selected
target. The adapter does not create the referenced YAML or protected resource.

For `--inspect-ado-resources`, a `service_connection` requirement may also
include both `tenant_id` and `client_id` UUIDs. The read compares these with
the observed Service Principal or Workload Identity Federation metadata and
returns only matched, mismatch or unknown; it never returns authorization
parameters or secrets. Other authentication schemes and missing identity
metadata remain unknown. Matching metadata does not establish usable credentials,
pipeline permissions or deployment authorization.
Identity fields: https://learn.microsoft.com/en-us/azure/devops/pipelines/release/automate-service-connections

For a `variable_group` requirement, optional `vault_name`, `secret_name`, and
`service_endpoint_id` must be supplied together. The reader compares those
references and the secret's enabled/secret metadata without returning its value.
When the target contract names a Key Vault, lifecycle planning also compares
the requested vault and secret references with that contract. Missing fields
remain unknown; matching metadata does not prove that the pipeline can retrieve
the secret. Provider data reference:
https://pkg.go.dev/github.com/microsoft/azure-devops-go-api/azuredevops/v6/taskagent#AzureKeyVaultVariableGroupProviderData

`--inspect-ado-build <build.json>` reads one selected producer build. Supply a
JSON object with positive integer `build_id` and `definition_id`, an Azure Repos
`repository_id` UUID, full `branch` ref and lowercase 40-character `revision`.
The branch and revision must also match the target contract's selected DEV
source. The selected repository UUID is also read and compared with the
configured Azure Repos organization, project and repository name. This does
not prove the live Fabric Git connection, bind a downloaded artifact digest,
prove retention, authenticate TEST evidence or authorize deployment. Unreadable
metadata remains unknown; GitHub-backed sources are not supported by this
Azure Repos-specific check. Cross-organization source linkage remains unknown.

For a separately retrieved source snapshot and its build metadata,
`build_provenance.py --artifact <snapshot.zip> --metadata <build-metadata.json>
--build <build.json> --contract <target.json> --managed-contract <managed.json>`
compares the snapshot digest and revision with the recorded run claim and reads
the selected Azure DevOps build and repository using `AZURE_DEVOPS_READ_TOKEN`.
It reports `producer-match-artifact-origin-unverified` when those checks agree.
The local snapshot and metadata may have been substituted, so this does not
authenticate artifact origin, TEST evidence or approval, and never authorizes
deployment. A protected artifact retrieval path is still required.

Add `--inspect-artifact-name fabric-source-snapshot` to read metadata for
that exact artifact on the selected pipeline and run. The read does not ask
for a signed download URL or download files. An `observed-unverified` result
establishes only that the named metadata was returned; it does not bind the
local bytes to that artifact or authenticate the pipeline definition.
See the [pipeline artifact API](https://learn.microsoft.com/en-us/rest/api/azure/devops/pipelines/artifacts/get?view=azure-devops-rest-7.1).
Add `--retention-until <future-ISO-time>` to check the same producer run's
retention leases. The deadline must cover at least the contract's retention
days from the time of the check. A covering lease is not proof of access
controls, artifact origin, manual-deletion protection, or a later promotion's
full rollback window; recheck it for the actual release timeline.
If either requested read is missing or fails, the command exits unsuccessfully.

For an explicitly selected artifact download, run `azure_devops_artifact_download.py
--contract <target.json> --managed-contract <managed.json> --build <build.json>
--download-host <reviewed-exact-host> --output <new-snapshot.zip>`. This reads
the selected Azure DevOps producer and requests a short-lived artifact URL. It
accepts only HTTPS on the explicitly reviewed host, does not forward the Azure
DevOps token to the download host, does not follow redirects, and does not print
the signed URL. It expects an outer ZIP containing exactly `fabric-source.zip`
and `build-metadata.json`; unsupported archive formats fail closed. The command
checks snapshot content, revision and managed mapping, but it cannot establish
that the producer definition is protected, bind TEST verification or approval,
or authorize release. It has only been tested with simulated responses; a
failed file write may leave a partial output that must not be used.
An optional `--queue-review <saved-review.json>` additionally compares the
producer, source, contract hashes and downloaded digest with the saved
source-snapshot queue plan. This is a consistency check, not authentication of
the saved review or proof that the pipeline definition was protected.
When the non-secret queue result has also been explicitly saved, add
`--queue-result <result.json>` with the review to compare the recorded run ID,
review hash and expected snapshot digest as well. Both supplied files remain
unauthenticated until retained and verified by the protected evidence system.

API reference: https://learn.microsoft.com/en-us/rest/api/azure/devops/build/builds/get?view=azure-devops-rest-7.1
