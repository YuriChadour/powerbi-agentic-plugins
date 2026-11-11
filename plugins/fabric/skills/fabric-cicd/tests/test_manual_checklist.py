import sys
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from manual_checklist import checklist, output_path
from manual_evidence import required_checks
from test_target_contract import valid


class ManualChecklistTests(unittest.TestCase):
    def test_separate_target_paths_and_pending_results(self):
        text = checklist(valid())
        self.assertIn("Status: PENDING", text)
        self.assertIn("separate authorization", text)
        for check_id in required_checks(valid()):
            self.assertIn("`" + check_id + "`", text)
        self.assertNotEqual(output_path("test"), output_path("rehearsal"))
        with self.assertRaises(ValueError):
            output_path("../prod")

    def test_invalid_contract_cannot_generate_a_checklist(self):
        with self.assertRaises(ValueError):
            checklist({})

    def test_reviewed_generation_is_isolated_and_rejects_stale_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            contract = root / "target.json"
            contract.write_text(json.dumps(valid()), encoding="utf-8")
            script = Path(__file__).parents[1] / "scripts" / "manual_checklist.py"
            base = [sys.executable, str(script), str(contract), "--repo", str(repo), "--target-key", "rehearsal"]
            review = root / "review.json"
            result = subprocess.run(base, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(repo.iterdir()), [])
            result = subprocess.run([*base, "--save-plan", str(review)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            contract.write_text(json.dumps(valid()) + "\n", encoding="utf-8")
            result = subprocess.run([*base, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(repo.iterdir()), [])
            contract.write_text(json.dumps(valid()), encoding="utf-8")
            result = subprocess.run([*base, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            destination = repo / "cicd" / "targets" / "rehearsal" / "manual-verification.md"
            self.assertIn("Status: PENDING", destination.read_text(encoding="utf-8"))
            other = repo / "cicd" / "targets" / "test" / "manual-verification.md"
            self.assertFalse(other.exists())
            result = subprocess.run(base, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["changes"][0]["action"], "unchanged")
