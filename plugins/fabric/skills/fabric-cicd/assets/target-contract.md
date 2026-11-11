# Target bootstrap inputs

Provide a JSON object with `version: 1` and the following non-secret fields.
The validator checks structure and consistency; no cloud state is read or
changed and validation does not approve a plan or authorize deployment.
`assets/schemas/target-contract.schema.json` describes the portable structural
shape for editors and integrations. It does not replace the Python validator,
which also checks IDs, dependency graphs and cross-field target bindings.

| Field | Required inputs |
| --- | --- |
| `source` | `repository`, repository-relative `source_root`, `branch`, exact 40-character `revision` |
| `target` | `class` (`rehearsal`, `test`, `prod`), `lakehouse` object with `name` and optional resolved `id`, and exactly one workspace ID or workspace name. Creating a workspace also requires `capacity_id`; existing targets may specify it for later verification. |
| `managed_items` | Nonempty list of `path`, `type`, and `dependencies` containing other managed item paths. |
| `identities` | Nonempty list of principal `object_id` UUID and approved workspace `role`. An optional `principal_type` is `User`, `ServicePrincipal`, `Group`, or `ServicePrincipalProfile`; an actual role-creation request requires the type to be explicitly supplied or independently resolved. |
| `connections` | Optional explicit list of approved nonzero connection UUIDs. A missing list does not approve any connection or establish that no connections are needed. |
| `binding_mappings` | Optional explicit list of `kind` (`workspace`, `lakehouse`, `connection`), `item_type` (`Notebook`, `DataPipeline`), selected `item_path`, source UUID and target UUID (`source_id`, `target_id`). Target IDs must match the selected workspace, selected Lakehouse, or an approved connection respectively. The selected IDs must already be resolved; no ID is inferred from a name. An explicitly empty list records that no replacements were declared; it does not prove none are needed. |
| `deployment` | Azure DevOps `organization`, `project`, `pipeline`, protected `environment`, `identity_reference` and `write_guard`. Optional `tenant_id` and `client_id` must be supplied together and are required by protected identity preflight. Optional `key_vault` contains the approved `name` and `secret_name` references; both are required for the Key Vault preflight. TEST and PROD have their respective target guards; rehearsal requires a distinct `ALLOW_FABRIC_<NAME>_WRITE` guard. |
| `verification` | Boolean `runtime_selected`; runtime execution additionally requires its own explicit authorization. |
| `evidence` | Approved non-secret `location` and positive `retention_days`. |
| `timeout_seconds` | Positive integer. |

Run `py -3 <skill-path>/scripts/validate_target_contract.py <contract.json>`.
This is only an input contract. Discovery and protected preflight must resolve
names to IDs, check target aliases and permissions, establish approved evidence
storage, verify item support and compare the exact queued inputs. Credentials
belong in protected resources and must never be placed in the contract.
`lifecycle.py plan --inspect-capacity` can explicitly read the selected
capacity using `FABRIC_READ_TOKEN`. An active result is visibility for that read
identity only; it does not establish that the workspace-creating identity has
capacity permission or authorize a write.

If an approved workflow creates a Lakehouse through the REST API, it must
explicitly set `creationPayload.enableSchemas` to `true`; schemas are not
enabled by default for that API. Afterwards, verify the returned Lakehouse's
`properties.defaultSchema` and SQL endpoint provisioning state. These are
separate checks: requesting schemas does not prove that the endpoint is ready.
See Microsoft's [schema creation guidance](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-schemas)
and [Lakehouse read API](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/items/get-lakehouse).

The [Fabric create-item API](https://learn.microsoft.com/en-us/rest/api/fabric/core/items/create-item)
can return a null logical ID. The current inventory helper matches declared
logical IDs, so a `not-observed` result is not proof that an item or shell is
absent. Do not create another item based on that result alone. Shell creation
needs an approved, verifiable mapping from source identity to target item ID.
`managed_name_resolution.py --contract <target.json> --managed-contract
<managed.json> --artifact <snapshot.zip> --digest <sha256> --item-path
<managed-path>` can explicitly inspect the resolved target inventory for the
source item's name and type using `FABRIC_READ_TOKEN`. It reports a single
candidate as unverified and rejects conflicting or ambiguous matches. A
`not-observed` result is not proof of absence and does not authorize creation.
The read follows the paginated [Fabric item list API](https://learn.microsoft.com/en-us/rest/api/fabric/core/items/list-items)
and requires workspace viewer access; verify the effective identity and access
used for any later write separately.
For definition comparison only, `fabric_definition_read.py` accepts an explicit
`--identity-link <link.json> --artifact <snapshot.zip> --digest <sha256>` as a
group. The link records `version`, `workspace_id`, `item_id`, `item_path`,
`source_logical_id`, `item_type`, `display_name`, `source_revision`, and
`artifact_sha256`. It must match the snapshot, managed mapping, target contract,
and returned target item identity. A null target logical ID is accepted only
with this explicit link and an exact target display-name match; a non-null
conflicting logical ID still stops the check. The check does not authenticate
the link or artifact producer and cannot approve a deployment or prove a shell
is absent. Keep the link with the protected, reviewed creation or adoption
evidence once that evidence workflow is implemented.
`assets/schemas/managed-item-link.schema.json` describes the link's structural
shape; the Python check also validates its snapshot and target relationships.
To derive the link fields for a separately selected target item, use
`managed_item_link.py plan --contract <target.json> --managed-contract
<managed.json> --artifact <snapshot.zip> --digest <sha256> --item-path
<managed-path> --item-id <target-item-uuid>`. `save-plan` with an explicit
`--output <new-link.json>` writes the same non-secret link. This is an offline
candidate: the supplied item ID, artifact origin, review and ownership evidence
must still be authenticated before it can support a protected deployment.
For inventory inspection, `lifecycle.py plan --inspect-target --inspect-items
--inspect-item-links <link-or-array.json> --artifact <snapshot.zip> --digest
<sha256>` accepts one such link or a nonempty array. A linked target with a
null logical ID is reported as `matched-link-unverified`, and release readiness
remains blocked until the provenance and ownership evidence are authenticated.

If the approved service-principal shell creation path returns the documented
`FeatureNotAvailable` response, stop and obtain explicit authorization for an
operator to create only the missing, approved shells. Re-read their identities
and bindings before proceeding. Other errors do not enable this fallback.
The lifecycle does not yet implement this creation or fallback workflow.

For an existing workspace, `fabric_workspace_role_apply.py` offers a separate
plan, explicit plan persistence, and confirmed apply for one selected direct
role assignment. The identity must include `principal_type`. A different
existing direct role stops the plan, and an unknown write or readback requires
manual inspection before any retry. The plan does not prove group-derived
access or authorize deployment. See the [role assignment API](https://learn.microsoft.com/en-us/rest/api/fabric/core/workspaces/add-workspace-role-assignment).

When `binding_mappings` are supplied, the target overlay renders a separate
`binding-parameters.yml` for that target class, scoped to each selected item's
definition file. UUID replacements are exact literal matches, not automatic
decoding. Review each source occurrence and confirm mapping coverage and target
permissions before a future deployment; the generated file does not perform
those checks or authorize writes. A missing mapping is not proof that no binding
needs replacement. An explicitly selected all-zero source UUID is accepted only
for a DataPipeline workspace mapping; review every occurrence because a zero
UUID can be a placeholder in other fields as well.
If mappings are removed from a target contract while its prior parameter file
still exists, overlay planning stops for explicit review of that file; it does
not silently retain or delete the old replacements.
To compare explicit mappings with a snapshot, run `lifecycle.py inspect-bindings
--repo <repo> --contract <target.json> --artifact <snapshot.zip> --digest
<trusted-sha256>`. A missing source value blocks the check and repeated
occurrences require review unless an explicit `expected_occurrences` count was
supplied in the reviewed mapping. Even a match does not prove that every binding was
enumerated, that the digest's provenance is trusted, or that target permissions
are sufficient. Supply the digest from independently authenticated evidence.
Embedded ID occurrences also require review; counting stops after 1,001 matches
and reports that the count was truncated.
An explicitly empty list reports `no-mappings-declared`; an omitted list remains
unknown. Neither result establishes binding coverage or authorizes deployment.
The generated file uses JSON syntax, which is valid YAML. Its item and file
filters follow the [fabric-cicd v1.4.0 parameterization reference](https://github.com/microsoft/fabric-cicd/blob/v1.4.0/docs/how_to/parameterization.md).
When implementing the protected runner, resolve the extracted repository path
before passing it to fabric-cicd and verify that every required filter actually
matches. A local check with the installed 1.3.0 library showed that an
unresolved Windows short path can cause a rule to be skipped while the library
still reports successful parameter validation. The reference 1.4.0 deployment
toolchain's parameter parser was exercised in an isolated environment with a
resolved path and retained one scoped rule. This local parser check does not
exercise deployment or verify binding coverage.

`lifecycle.py render-config --repo <repo> --contract <target.json> --artifact
<snapshot.zip> --digest <trusted-sha256> --extracted <extracted-directory>
--parameters <binding-parameters.yml>` prints a candidate `configuration`.
It compares every extracted file with the verified archive, requires the entire
declared managed scope, matches the selected workspace against the environment
map, checks source bindings and that the supplied parameter file matches the
contract, and sets
`unpublish.skip` to true. The extracted directory and parameter file must be
protected from concurrent untrusted changes for the entire operation and later
use. This is an unverified, non-authorizing preview: the protected runner,
target access, platform lock, approval and evidence remain separate requirements.
To review and create `config.yml` in an explicit existing directory outside the
extracted snapshot, use `config-plan` with those inputs and `--config-dir <dir>`.
Use `config-save-plan` with `--output <new-review.json>`, then `config-apply`
with `--reviewed <new-review.json>`. Replacing an existing config additionally
requires `--replace config.yml`. Plans bind the input contents, artifact digest,
repository and output directory; changed inputs stop application. The generated
configuration contains local absolute paths and is for that protected execution
context, not a portable repository default.
An isolated local parser check with fabric-cicd 1.4.0 confirmed that a generated
configuration selected the intended workspace and parameter file and kept
unpublishing disabled; it did not connect to Fabric or run deployment.

Example shape (replace every value with the adopter's reviewed IDs):

```json
{
  "kind": "workspace",
  "item_type": "Notebook",
  "item_path": "Example.Notebook",
  "source_id": "11111111-1111-4111-8111-111111111111",
  "target_id": "22222222-2222-4222-8222-222222222222"
}
```

`py -3 <skill-path>/scripts/target_plan.py plan <contract.json>` and the
equivalent `status` mode emit a minimal redacted, read-only input assessment.
These do not inspect live state and never report release readiness. To explicitly
save this assessment, use `save-plan <contract.json> --output <new-file>`;
existing files are never overwritten. Full lifecycle planning is not implemented.
