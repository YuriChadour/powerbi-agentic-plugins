# Adopting the Fabric CI/CD lifecycle

This guide describes the available offline checks and the intended protected
workflow. Coordinated workspace creation, protected deployment, promotion and
automatic rollback are still under development. A passing offline check does
not establish cloud permissions or release readiness.

## Prepare and review

1. Select the repository, work area, work type and ticket. Use the existing
   branch guard for the selected scope; direct DEV authoring is limited to
   explicitly scoped Fabric data engineering.
2. Supply the managed workspace and item mapping, including dependencies,
   source branch and recorded initial synchronization. Use the managed-items
   template as a field reference; do not copy identities, workspace IDs or
   item names from another tenant. Supply a separate target contract for each
   intended TEST, PROD or isolated rehearsal target.
3. Use lifecycle `starter-plan`, `validation-plan`, `overlay-plan` and `plan`
   as applicable. These show local diffs or read-only assessments. Save each
   review only through its explicit `*-save-plan` mode and output path. Apply
   a reviewed local plan with its corresponding `*-apply` mode; approve each
   existing-file replacement explicitly. Do not treat a local apply as cloud
   setup or deployment.
4. Run lifecycle `validate` and, when appropriate, `inspect-bindings` against
   the exact selected source snapshot. The checks are secretless and do not
   execute workloads. Review missing or repeated binding occurrences and use
   an independently authenticated artifact digest.

## Fabric workspaces

Review the existing DEV Git connection, branch, directory and initial baseline
before release. Identify distinct DEV, TEST and PROD workspace IDs, target
capacity when creating a rehearsal, schema-enabled Lakehouse, approved
identities and connection destinations. Resolve actual workspace IDs before
checking for aliases. Use the Fabric platform specialist for workspace, role,
Lakehouse and connection operations. Cloud changes require the approved target,
scope and protected resource setup; the current offline starter does not create
or modify these resources. Keep schedules disabled and select any data-writing
runtime checks separately.

## Power BI workspaces

Approve `pbi-assets.yml` only for the Power BI sources and workspace IDs
actually in scope. Use `pbi-plan` and `validate-pbi` for the separate Power BI
path; no Fabric Git connection is required when no Fabric prerequisite is
declared. Where there is a prerequisite, provide a release graph and verify the
Fabric release separately. Use separate workspace permissions and credentials;
the Power BI specialist owns report and semantic-model operations. Power BI
pipeline generation is validation-only so far, and no Power BI deployment is
authorized by folder presence or by an offline check.

## Protected setup, recovery and evidence

Review Azure DevOps changes with the resource owners and use
`azure-devops-manual.md` if automatic setup is unavailable or declined. TEST and
PROD use distinct protected resources, target-specific guards and an exclusive
lock through final verification. Keep secrets in protected resources, not in
contracts, commands or evidence. Record deployment and manual verification
separately in the approved evidence location and retain them for the selected
period.

For rollback, use `recovery.md` to inspect a retained known-good candidate,
then obtain normal protected approval and a fresh target preflight before any
future redeployment. Report residual managed items and preserve unrelated
items. Delta data recovery is a separately reviewed operation with its own
scope, recovery point and evidence.
