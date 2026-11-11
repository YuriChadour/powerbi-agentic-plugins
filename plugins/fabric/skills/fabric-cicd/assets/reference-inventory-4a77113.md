# Analytics Reporting later reference inventory

Snapshot: commit `4a77113ec051907c3e10e6da9d4a89e62bfb58ea`. Each row refers to that exact tracked file. The 40 paths below were checked against `git ls-tree -r --name-only` for this snapshot. This supplements the historical inventory in `reference-inventory.md`.

Dependencies list principal observed consumers and inputs, not a complete transitive dependency audit. Modifications and tests below are planned dispositions, not claims that porting or testing has occurred. The reference's checked-off rehearsal and manual-verification tasks are reported by that project; its live evidence has not been independently verified here. Source credentials, identifiers, operational data and item names are not reusable defaults.

| Reference file | Principal dependencies or inputs | Planned disposition and modifications | Required verification |
| --- | --- | --- | --- |
| `cicd/README.md` | reference setup and pipelines | Adapt generic instructions and remove project-specific details | Review against generated setup and recovery flow |
| `cicd/auth_check.py` | azure.identity, Fabric API | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/branch-policies.md` | Azure DevOps policies | Adapt generic instructions and remove project-specific details | Review against generated setup and recovery flow |
| `cicd/build_release.py` | release_contract.py, PyYAML, source manifest | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/compare_release.py` | release_contract.py, release archives | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/config.yml` | fabric-cicd configuration | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/create_uat.ps1` | Python launcher, uat_bootstrap.py | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/deploy_artifact.py` | release_contract.py, deploy_runner.py, release artifact | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/deploy_runner.py` | azure.identity, requests, PyYAML, fabric-cicd | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/dev_drift_gate.py` | PyYAML, managed-items.yml, Git | Exclude mandatory drift gate; document rationale | Verify no mandatory gate generated |
| `cicd/fabric-prod.yml` | validation-steps.yml, build_release.py, lock, auth_check.py, deploy_artifact.py, record_release.py | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/fabric-test.yml` | validation-steps.yml, build_release.py, lock, auth_check.py, deploy_artifact.py, record_release.py | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/fabric-uat.yml` | validation-steps.yml, build_release.py, validate_config.py, lock, auth_check.py, deploy_artifact.py, record_release.py | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/fabric-validation.yml` | validation-steps.yml | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/keyvault-connectivity-test.yml` | Azure DevOps protected resources and Key Vault | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/managed-items.yml` | Fabric source and workspace mappings | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/parameter.yml` | fabric-cicd parameterization | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |
| `cicd/pbi-assets.yml` | Power BI source and workspace mappings | Parameterize only for explicitly approved Power BI scope | Verify opt-in and independent credentials |
| `cicd/post_deploy_check.py` | release artifact and deployed metadata | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/powerbi-prod.yml` | pbi-assets.yml, protected Power BI resources | Parameterize only for explicitly approved Power BI scope | Verify opt-in and independent credentials |
| `cicd/powerbi-validation-steps.yml` | validate_powerbi.py | Parameterize only for explicitly approved Power BI scope | Verify opt-in and independent credentials |
| `cicd/powerbi-validation.yml` | powerbi-validation-steps.yml | Parameterize only for explicitly approved Power BI scope | Verify opt-in and independent credentials |
| `cicd/record_release.py` | release artifact and protected run metadata | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/release_contract.py` | release artifact and metadata | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/requirements-fabric-cicd.lock` | pinned Python packages | Review and pin compatible dependency inputs | A separate Windows/Python 3.11 reference resolution with hashes was installed in an isolated environment with hash checking; other platforms and deployment use remain unverified |
| `cicd/requirements-fabric-cicd.txt` | Python dependency resolver | Review and pin compatible dependency inputs | Resolve and verify reproducible lock |
| `cicd/run_uat_runtime.py` | uat_bootstrap.py, protected identity, target contract | Assess only for explicitly selected optional runtime checks | Verify disabled by default and separately evidenced |
| `cicd/schemas/uat-contract.schema.json` | UAT bootstrap contract producers and consumers | Target-neutral input schema and Python validation; coordinated bootstrap remains incomplete | Positive and negative target-contract fixtures; no reference defaults |
| `cicd/schemas/uat-evidence.schema.json` | UAT bootstrap contract producers and consumers | Separate target-neutral manual evidence schema and validator; provenance remains unverified | Positive, pending, negative and redaction fixtures |
| `cicd/schemas/uat-plan.schema.json` | UAT bootstrap contract producers and consumers | Target-neutral schema for the existing redacted target plan; not a coordinated apply plan | Validate emitted and invalid target-plan shapes |
| `cicd/schemas/uat-result.schema.json` | UAT bootstrap contract producers and consumers | Target-neutral schema for the existing unverified audit record; coordinated result remains incomplete | Validate emitted audit shape and reject authorization claims |
| `cicd/schemas/uat-tasklist.schema.json` | UAT bootstrap contract producers and consumers | Target-neutral pending task-list schema and generator; evidence is separate | Validate emitted tasks, pending status, stable evidence IDs and secret-like input rejection |
| `cicd/secret_scan.py` | source files and synthetic fixtures | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/test_uat_bootstrap.py` | uat_bootstrap.py, deploy_artifact.py, unittest fixtures | Adapt fixtures to target-neutral contracts | Run adapted isolation and failure tests |
| `cicd/uat_bootstrap.py` | requests, fab, Git, Azure DevOps, UAT schemas and pipeline | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/validate.py` | validate_notebooks.py, managed-items.yml | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/validate_config.py` | fabric_cicd, config.yml | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/validate_notebooks.py` | PyYAML, managed-items.yml, notebook source | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/validate_powerbi.py` | Power BI source assets | Assess dependencies and generalize before inclusion | Unit tests for target safety and failure paths |
| `cicd/validation-steps.yml` | lock, validate_config.py, secret_scan.py, validate.py | Parameterize scope, paths and protected resource references | Render offline and validate cross-file references |

