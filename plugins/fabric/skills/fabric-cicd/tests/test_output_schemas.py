import json
import sys
import unittest
from pathlib import Path

from test_target_contract import valid
from test_managed_items import valid_contract

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from deployment_audit import assemble
from target_plan import plan
from manual_tasklist import build as build_tasks

try:
    import jsonschema
except ImportError:
    jsonschema = None

SCHEMAS = Path(__file__).parents[1] / "assets" / "schemas"


@unittest.skipUnless(jsonschema, "jsonschema is required only for optional schema validation")
class OutputSchemaTests(unittest.TestCase):
    def schema(self, name):
        schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        return jsonschema.Draft202012Validator(schema)

    def test_target_plan_schema_accepts_real_success_and_invalid_reports(self):
        validator = self.schema("target-plan.schema.json")
        validator.validate(plan(valid()))
        validator.validate(plan({}))
        with self.assertRaises(jsonschema.ValidationError):
            validator.validate(dict(plan(valid()), retention_days=0))

    def test_audit_schema_matches_real_unverified_record(self):
        contract, managed = valid(), valid_contract()
        managed["managed_items"] = [dict(managed["managed_items"][1], path="example.Notebook", dependencies=[])]
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
        checks = {key: "passed" for key in ("lakehouse", "endpoint", "identities", "connections", "policy", "schedules")}
        items = {"example.Notebook": {key: "passed" for key in ("definition", "dependencies", "bindings")}}
        report = assemble(contract, managed, contract["target"]["workspace_id"], "a" * 64, "123", "2030-01-01T00:00:00Z", checks, items, "not-selected")
        validator = self.schema("deployment-audit.schema.json")
        validator.validate(report)
        with self.assertRaises(jsonschema.ValidationError):
            validator.validate(dict(report, deployment_authorized=True))

    def test_tasklist_schema_requires_pending_core_checks(self):
        validator = self.schema("manual-tasklist.schema.json")
        tasks = build_tasks(valid())
        validator.validate(tasks)
        changed = dict(tasks, checks=[dict(entry) for entry in tasks["checks"]])
        changed["checks"][0]["status"] = "passed"
        with self.assertRaises(jsonschema.ValidationError):
            validator.validate(changed)
        missing = dict(tasks, checks=[entry for entry in tasks["checks"] if entry["id"] != "schedules"])
        with self.assertRaises(jsonschema.ValidationError):
            validator.validate(missing)


if __name__ == "__main__":
    unittest.main()
