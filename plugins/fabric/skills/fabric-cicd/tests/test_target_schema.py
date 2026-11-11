import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

from test_target_contract import module as validator, valid

SCHEMA = Path(__file__).parents[1] / "assets" / "schemas" / "target-contract.schema.json"
HAVE_JSONSCHEMA = importlib.util.find_spec("jsonschema") is not None


@unittest.skipUnless(HAVE_JSONSCHEMA, "jsonschema is needed only to test the optional structural schema")
class TargetSchemaTests(unittest.TestCase):
    def test_manual_evidence_schema_does_not_claim_authentication(self):
        import jsonschema
        scripts = Path(__file__).parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        try:
            from manual_evidence import assess, required_checks
        finally:
            sys.path.remove(str(scripts))
        contract = valid()
        target = "00000000-0000-4000-8000-000000000099"
        digest = "a" * 64
        evidence = {"version": 1, "target_id": target, "artifact_sha256": digest, "deployment_run": "run", "reviewer": "reviewer", "recorded_at": "2029-01-01T00:00:00Z", "results": {name: "passed" for name in required_checks(contract)}}
        schema = json.loads((SCHEMA.parent / "manual-evidence.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(evidence, schema, format_checker=jsonschema.FormatChecker())
        self.assertEqual(assess(contract, evidence, target_id=target, artifact_digest=digest)["status"], "complete-unverified")
        evidence["results"]["unexpected"] = "passed"
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(evidence, schema)

    def test_structure_and_python_cross_field_validation(self):
        import jsonschema
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(valid(), schema)
        for mutate in (
            lambda value: value["target"].update(workspace_id=None),
            lambda value: value["deployment"].update(client_secret="not-allowed"),
            lambda value: value["verification"].update(runtime_selected="yes"),
        ):
            value = copy.deepcopy(valid())
            mutate(value)
            with self.subTest(value=value), self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(value, schema)
            self.assertTrue(validator.validate(value))
        structurally_valid = valid()
        structurally_valid["target"]["capacity_id"] = "not-a-uuid"
        jsonschema.validate(structurally_valid, schema)
        self.assertTrue(validator.validate(structurally_valid))
