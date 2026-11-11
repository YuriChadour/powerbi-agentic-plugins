# Manual verification evidence

The checklist is generated from the target contract. Each checklist row has a
stable check ID, including one ID for each selected managed item. Keep the
checklist pending until an operator performs and records the checks. Do not
place results, credentials, access tokens or data rows in the checklist.
The target overlay also generates `manual-tasklist.json`, a structured pending
task list with the same IDs and selected target. Its optional schema is
`assets/schemas/manual-tasklist.schema.json`. It is a checklist contract, not
an evidence record; actual outcomes belong in the separate evidence file.

Store a separate record in the approved evidence location, subject to the
approved retention period. The target overlay also generates a pending
`manual-evidence-template.json`; it is not evidence. Copy it to the approved
location after deployment and fill in the recorded facts. The record shape is:

```json
{
  "version": 1,
  "target_id": "<resolved-workspace-uuid>",
  "artifact_sha256": "<trusted-64-character-lowercase-digest>",
  "deployment_run": "<protected-deployment-run-id>",
  "reviewer": "<reviewer-reference>",
  "recorded_at": "<ISO-8601-time-with-time-zone>",
  "results": {
    "workspace": "pending",
    "lakehouse": "pending",
    "bindings": "pending",
    "schedules": "pending",
    "<each-item-check-id-from-checklist>": "pending"
  }
}
```

Replace the illustrative item entry with **every** item check ID in the
generated checklist. Each outcome is `pending`, `passed` or `failed`.
The optional `assets/schemas/manual-evidence.schema.json` describes the recorded
file's structure for integrations. The blank generated template intentionally
does not pass that recorded-evidence schema until its fields are filled; schema
validation alone cannot check the target-specific set of item IDs.
`scripts/manual_evidence.py` contains an offline comparison helper that checks
the exact set of results and binds them to a caller-supplied resolved target
and artifact digest. It returns `complete-unverified` for a complete record;
it does not authenticate the reviewer, target, deployment run or storage, or
establish promotion eligibility. Those checks remain the responsibility of
the protected deployment and evidence system.

To inspect an existing record without modifying it:

```powershell
py -3 <skill-path>/scripts/manual_evidence.py --contract <target.json> --evidence <record.json> --target-id <resolved-workspace-uuid> --artifact-digest <trusted-digest>
```

Exit code 0 means only that the supplied results are complete and internally
consistent. It does not establish authenticated verification or authorize
promotion.

`scripts/deployment_audit.py` separately assembles item-level definition,
dependency and binding outcomes with target-level readiness and policy checks.
The helper reports failed or pending checks and rejects runtime results unless
runtime verification was explicitly selected. Its output remains unverified:
it does not authenticate observations, write to the evidence store or authorize
a later stage. Protected execution and retention are still required.
Its `--results` JSON contains `checks` for `lakehouse`, `endpoint`, `identities`,
`connections`, `policy` and `schedules`; `items` maps every selected managed
path to `definition`, `dependencies` and `bindings`; `runtime` is
`not-selected` unless the contract explicitly selects runtime verification.
Each check uses `passed`, `failed`, `pending` or `unknown`. Supply the target
and managed contracts, workspace ID, digest, numeric run ID and recording time
as the command's other arguments. The command prints a redacted report; it does
not save it to or authenticate an evidence location.
