# Power BI mapping contract

`pbi-assets.yml` is a separate opt-in contract. Its starter is JSON-formatted
YAML so the validator needs only the Python standard library. Folder discovery
alone never enables generation or deployment. To opt in, explicitly approve a
nonempty list of source-to-workspace mappings, each with a unique `name`, a
repository-relative `source`, a nonzero workspace UUID in `workspace_id`, and
an optional list of named `fabric_prerequisites`. No credentials belong here.

Validate a completed mapping with:

```powershell
py -3 <skill-path>/scripts/validate_pbi_mapping.py <repo>/cicd/pbi-assets.yml
```

The validator checks the contract only; it does not deploy, establish a Fabric
prerequisite, verify access or authorize any external operation. An absent or
unapproved mapping must not enable Power BI assets. For cross-domain validation,
provide a JSON array of release nodes with unique `name`, `domain` (`fabric` or
`power-bi`) and optional `depends_on` names. Each mapping name must match its
Power BI node, and each declared Fabric prerequisite must appear as an explicit
edge on that node. Validate both files without credentials:

```powershell
py -3 <skill-path>/scripts/validate_dependencies.py <repo>/cicd/pbi-assets.yml <repo>/cicd/release-graph.json
```

Validation detects missing nodes, incorrect domains, missing edges and cycles;
it does not execute releases or verify their results. Pipeline enforcement and
generation remain pending lifecycle tasks.

`lifecycle.py pbi-plan --repo <repo> --pbi-mapping <mapping>` assesses an
independent Power BI scope without a Fabric target or Git connection. When a
mapping declares Fabric prerequisites, provide `--release-graph <graph.json>`;
the plan validates the graph but does not establish that Fabric was released.

With an approved mapping, `py -3 <skill-path>/scripts/lifecycle.py validate-pbi
--repo <repo> --pbi-mapping <repo>/cicd/pbi-assets.yml` checks mapped text
sources for UTF-8, JSON syntax and credential-like content. It does not validate
PBIR schemas, TMDL semantics, external dependencies or deployment readiness.
Binary and other non-text resources are outside this check. A passing result is
`checked-unverified`, not approval to deploy.

With `cicd/pbi-assets.yml` approved, use `py -3 <skill-path>/scripts/pbi_validation_bootstrap.py
plan --repo <repo> --agent-image <image>
--python-version <major.minor.patch>` to review separate validation assets.
Save the review with `save-plan --output <new-file>`, then use `apply --reviewed
<file>` with the same inputs; each replacement requires `--replace <path>`.
This creates no branch policy and no Power BI release or deployment pipeline.
The same review workflow is available through `lifecycle.py` as
`pbi-validation-plan`, `pbi-validation-save-plan`, and `pbi-validation-apply`.
