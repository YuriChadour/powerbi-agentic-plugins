# Azure DevOps manual configuration and recovery

Use this procedure if automatic configuration is unavailable or you decline a
proposed Azure DevOps change. Keep the reviewed repository plan and existing
files intact. Do not create or change any remote resource until its owner has
reviewed the target organization, project, repository, branch, resource and
intended permissions.

1. In the selected repository, register the reviewed Fabric validation YAML as
   a build pipeline. Configure build validation only for the approved branches
   and the Fabric-specific path filters generated in `cicd/validation-policy.md`.
   Inspect existing policies before changing them. Do not add Azure Boards
   policies or alter Power BI policies unless explicitly requested.
   Path-filtered PR validation does not restrict the files a permitted direct
   branch push can modify. Inspect branch permissions and bypass rights with
   the repository owner; if the desired Fabric-only direct-push boundary cannot
   be enforced, report that limitation rather than presenting the PR path filter
   or local branch guard as enforcement.
2. Have the resource owners create or identify the approved TEST and PROD
   environments, target-specific deployment identities and service connections.
   Configure approvals and checks using the organization's protected-resource
   process, including an exclusive lock on the protected environment. Keep
   deployment and its final verification in the stage covered by that lock.
   Configure `lockBehavior: sequential` when every queued deployment must be
   processed; the default `runLatest` can cancel older waiting runs. Confirm
   that every pipeline targeting the workspace consumes the same protected
   resource. The Azure DevOps lock does not prevent direct Fabric changes or
   writes through another pipeline that does not use that resource.
   The DEV workspace is not a release target.
3. Have the owners configure the approved agent-pool permissions, variable
   groups and Key Vault references. Enter secret values only in the protected
   system. The pull-request validation pipeline must not receive deployment
   identities, protected variable groups or service connections.
   `templates/key-vault-preflight.example.yml` is a separate protected-job
   example that accepts one explicit secret name and does not run as a pre-job.
   Match its service connection to the approved vault identity before use;
   the retrieved secret becomes a variable available to later steps in that job.
   The example is not included in the secretless validation pipeline and has not
   been exercised against a live vault.
4. Record non-secret resource references in the approved contract. Re-run
   read-only discovery and compare permissions, checks, target IDs and pipeline
   access before attempting deployment. A locally supplied inventory is not
   proof that a resource or approval exists.
5. If a partial operation fails, retain the redacted plan and result, identify
   changes already made with the resource owner, and create a new reviewed plan.
   Do not remove existing policies, reset resources, retry with broader
   permissions, or print protected values to recover automatically.

The lifecycle's Azure DevOps discovery and automatic configuration are still
under development. This procedure does not claim that a resource is ready or
authorize a deployment.

Azure DevOps exclusive-lock reference:
https://learn.microsoft.com/en-us/azure/devops/pipelines/process/approvals?view=azure-devops#exclusive-lock

Azure Repos branch permissions and policy-bypass behavior:
https://learn.microsoft.com/en-us/azure/devops/repos/git/branch-permissions
