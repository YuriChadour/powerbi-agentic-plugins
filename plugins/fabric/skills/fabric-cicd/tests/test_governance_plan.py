import sys
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from governance_plan import compare


class GovernancePlanTests(unittest.TestCase):
    def test_missing_conflict_unknown_and_scope(self):
        required = [{"kind": "environment", "name": "fabric-test", "scope": "fabric", "configuration": {"approval": "required"}}]
        self.assertEqual(compare(required, [], [])['resources'][0]['status'], 'unknown')
        self.assertEqual(compare(required, [], ['environment'])['resources'][0]['status'], 'missing')
        observed = [dict(required[0], configuration={"approval": "disabled"})]
        self.assertEqual(compare(required, observed, ['environment'])['resources'][0]['status'], 'conflict')
        self.assertEqual(compare(required, required, ['environment'])['resources'][0]['status'], 'matched')
        self.assertEqual(compare(required, [dict(required[0], scope='power-bi')], ['environment'])['resources'][0]['status'], 'conflict')

    def test_secret_fields_and_duplicate_resources_rejected(self):
        resource = {"kind": "service_connection", "name": "test", "scope": "fabric", "configuration": {"client_secret": "hidden"}}
        with self.assertRaises(ValueError):
            compare([resource], [], [])
        resource['configuration'] = {}
        with self.assertRaises(ValueError):
            compare([resource, resource], [], [])

    def test_policy_path_filters_can_be_compared(self):
        policy = {"kind": "branch_policy", "name": "fabric-validation", "scope": "fabric", "configuration": {"paths": "/fabric/*;/cicd/fabric-validation.yml"}}
        self.assertEqual(compare([policy], [policy], ["branch_policy"])["resources"][0]["status"], "matched")

    def test_cli_only_reads_input_and_reports_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            required, inventory = root / "required.json", root / "inventory.json"
            required.write_text(json.dumps([{"kind": "environment", "name": "fabric-test", "scope": "fabric", "configuration": {}}]), encoding="utf-8")
            inventory.write_text(json.dumps({"resources": [], "complete_kinds": []}), encoding="utf-8")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            script = Path(__file__).parents[1] / "scripts" / "governance_plan.py"
            result = subprocess.run([sys.executable, str(script), str(required), str(inventory)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "planned-unverified")
            self.assertEqual(report["resources"][0]["status"], "unknown")
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
