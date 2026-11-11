# Fabric managed-item contract

The `managed-items.yml` starter is JSON-formatted YAML. Supply explicit, distinct
workspace IDs and non-secret protected-resource references. Set the DEV Git
workspace, provider, repository coordinates, branch and repository-relative directory to the approved connection;
the initial sync must record its direction, successful result and full revision.
For GitHub, `repository` contains `provider`, `repository` and `owner`. For
Azure DevOps, it contains `provider`, `repository`, `organization` and `project`.
Choose each managed item explicitly, with a repository-relative path, type,
unique logical UUID and dependencies expressed as other managed item paths.
Preserve the required exclusions. The starter is deliberately incomplete.

Run `py -3 <skill-path>/scripts/validate_managed_items.py <repo>/cicd/managed-items.yml --repo <repo>`.
The validator checks structure, internal consistency, and the recorded revision's
ancestry on the local DEV branch without fetching or using network access. Add
`--verify-live` to read the DEV Git connection with an explicitly supplied `FABRIC_READ_TOKEN` and
compare the provider, repository, branch, directory and sync head against the
contract and local Git. It requires workspace access and does not establish the
historical sync direction; retain that separately recorded evidence. Without that
option, the actual workspace connection and sync remain unverified.
Neither mode verifies deployment permissions,
item-type support, source content, or authorize deployment; those are separate
preflight checks. Do not put credentials or tokens in this file.

The live check reads Fabric's [Get Git Connection API](https://learn.microsoft.com/en-us/rest/api/fabric/core/git/get-connection),
which exposes the current synchronization head; it does not establish the
historical direction or result of the initial synchronization.
