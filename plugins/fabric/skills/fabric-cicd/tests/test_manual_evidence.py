import sys
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from manual_evidence import assess, required_checks
from test_target_contract import valid


class ManualEvidenceTests(unittest.TestCase):
    def test_results_are_separate_complete_and_bound_to_target_and_digest(self):
        contract = valid()
        target = "00000000-0000-4000-8000-000000000099"
        digest = "a" * 64
        checks = required_checks(contract)
        evidence = {"version": 1, "target_id": target, "artifact_sha256": digest, "deployment_run": "run-1", "reviewer": "reviewer", "recorded_at": "2029-01-01T00:00:00Z", "results": {key: "pending" for key in checks}}
        self.assertEqual(assess(contract, evidence, target_id=target, artifact_digest=digest)["status"], "pending")
        evidence["results"] = {key: "passed" for key in checks}
        result = assess(contract, evidence, target_id=target, artifact_digest=digest)
        self.assertEqual(result["status"], "complete-unverified")
        self.assertFalse(result["verification_authenticated"])
        self.assertEqual(assess(contract, evidence, target_id=target, artifact_digest="b" * 64)["status"], "invalid")
        evidence["results"].pop(checks[0])
        self.assertEqual(assess(contract, evidence, target_id=target, artifact_digest=digest)["status"], "invalid")

    def test_cli_pending_is_not_success_and_never_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract, record = root / "contract.json", root / "evidence.json"
            target = "00000000-0000-4000-8000-000000000099"
            digest = "a" * 64
            data = valid()
            contract.write_text(json.dumps(data), encoding="utf-8")
            evidence = {"version": 1, "target_id": target, "artifact_sha256": digest, "deployment_run": "run-1", "reviewer": "reviewer", "recorded_at": "2029-01-01T00:00:00Z", "results": {key: "pending" for key in required_checks(data)}}
            record.write_text(json.dumps(evidence), encoding="utf-8")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            script = Path(__file__).parents[1] / "scripts" / "manual_evidence.py"
            result = subprocess.run([sys.executable, str(script), "--contract", str(contract), "--evidence", str(record), "--target-id", target, "--artifact-digest", digest], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["status"], "pending")
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
