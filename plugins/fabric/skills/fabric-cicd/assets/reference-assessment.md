# Read-only reference assessment

At Analytics Reporting commit `4a77113ec051907c3e10e6da9d4a89e62bfb58ea`,
the lifecycle `plan` mode was run against the reference repository with a
synthetic target contract. It classified the repository as a mixed-scope
candidate and reported 40 existing `cicd/` files. The reported paths matched
`git ls-files cicd`, and the reference repository's Git status was identical
before and after the assessment. No replacement or external operation was
proposed or performed.

The synthetic target did not establish actual workspace IDs, approved scope,
live Fabric Git state, protected-resource access, deployment readiness or
permission to change the reference repository. The per-file snapshot inventory
is in `reference-inventory-4a77113.md`.

`templates/requirements-fabric-cicd.reference.txt` preserves the snapshot's
three direct version pins for review. They are not a complete transitive lock
and are not installed or selected automatically. Resolve and review the chosen
toolchain before using it for a protected deployment.

For one concrete reference platform, the adjacent
`requirements-fabric-cicd.python311-windows.reference.lock` resolves the pins
and transitive requirements with SHA-256 distribution hashes. Installation with
hash checking passed in an isolated Windows Python 3.11 environment. This is not
evidence of compatibility with another agent platform or of release readiness,
and the lock is not selected automatically.
