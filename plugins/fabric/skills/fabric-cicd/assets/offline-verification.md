# Offline verification and limits

The Fabric lifecycle unit suite exercises synthetic contracts, source trees,
target mappings, reviewed file plans, release-candidate integrity, guard
failures, manual evidence, permission plans and mocked service responses. It
includes temporary Git repositories with deliberately selected revisions and a
detached checkout. These fixtures do not prove tenant configuration or live
deployment behavior.

The last completed full offline run passed 241 tests with seven
environment-dependent skips. The five skipped optional schema checks were run
separately with `jsonschema` in an isolated environment; the other two skips
require Windows symlink creation privileges. YAML checks also passed with
PyYAML. Focused follow-up tests also cover duplicate contract keys in target
planning, protected identity and Key Vault entry points, and independent
Power BI validation and explicit source-to-target link generation. Re-run the
complete suite after further implementation changes:

```powershell
py -3.11 -m unittest discover -s plugins/fabric/skills/fabric-cicd/tests
```

The Windows/Python 3.11 reference dependency lock was installed in a temporary
environment using hash verification. This does not verify another operating
system, a hosted agent, Fabric connectivity or the transitive compatibility of
future lock updates.

Azure DevOps protected-resource connectivity, live TEST/PROD promotion,
authenticated evidence retention, protected rollback and the completed
deployment runner are **unverified**. The narrowly scoped permission writer
has been exercised with simulated responses only. No cloud writes or live
Fabric runs were performed as part of this offline verification.

The source-artifact download helper was exercised with simulated Azure DevOps
metadata and download responses. Its accepted outer ZIP shape, signed URL host
and expiry checks, digest and source validation, and no-overwrite output behavior
have not yet been verified against a live Azure DevOps artifact.
The source-snapshot queue, rehearsal workspace creation, and direct role
assignment adapters have only been exercised with simulated service responses;
their protected access, live side effects and recovery remain unverified.
After that full run, focused tests also covered snapshot-bound null-logical-ID
inventory links, collision inspection and the lifecycle item entry points.

Codex and Copilot installation and invocation tests are still pending for the
finished skills. An existing Codex `fabric-cli` skill is not listed in the
current installer-owned manifest, so a forced full Fabric plugin installation
must not overwrite it. Test in a safely isolated profile or use a supported
installation path that preserves the existing skill.
