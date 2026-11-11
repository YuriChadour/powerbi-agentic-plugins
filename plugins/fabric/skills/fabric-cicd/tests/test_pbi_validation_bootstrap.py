import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).parents[1]
SCRIPT = SKILL / "scripts" / "pbi_validation_bootstrap.py"


class PowerBiValidationBootstrapTests(unittest.TestCase):
    def test_opt_in_and_generated_pipeline_run_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            repo = base / "repo"
            (repo / "cicd").mkdir(parents=True)
            source = repo / "pbi" / "Example.Report"
            source.mkdir(parents=True)
            (source / "definition.pbir").write_text("{}", encoding="utf-8")
            mapping = repo / "cicd" / "pbi-assets.yml"
            config = {"approved": False, "mappings": [{"name": "example", "source": "pbi/Example.Report", "workspace_id": "12345678-1234-1234-1234-123456789abc"}]}
            common = [sys.executable, str(SCRIPT)]
            args = ["--repo", str(repo), "--agent-image", "ubuntu-22.04", "--python-version", "3.11.4"]
            self.assertNotEqual(subprocess.run(common + ["plan", *args], capture_output=True).returncode, 0)
            self.assertEqual(list((repo / "cicd").iterdir()), [])
            mapping.write_text(json.dumps(config), encoding="utf-8")
            self.assertNotEqual(subprocess.run(common + ["plan", *args], capture_output=True).returncode, 0)
            self.assertFalse((repo / "cicd" / "powerbi-validation.yml").exists())
            config["approved"] = True
            mapping.write_text(json.dumps(config), encoding="utf-8")
            review = base / "review.json"
            self.assertEqual(subprocess.run(common + ["save-plan", *args, "--output", str(review)], capture_output=True).returncode, 0)
            mapping.write_text(json.dumps(config) + "\n", encoding="utf-8")
            self.assertNotEqual(subprocess.run(common + ["apply", *args, "--reviewed", str(review)], capture_output=True).returncode, 0)
            self.assertFalse((repo / "cicd" / "powerbi-validation.yml").exists())
            mapping.write_text(json.dumps(config), encoding="utf-8")
            lifecycle = [sys.executable, str(SKILL / "scripts" / "lifecycle.py")]
            applied = subprocess.run(lifecycle + ["pbi-validation-apply", *args, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            result = subprocess.run([sys.executable, str(repo / "cicd" / "powerbi" / "validate_powerbi.py"), "--repo", str(repo), "--mapping", str(mapping)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "checked-unverified")
            self.assertTrue((repo / "cicd" / "powerbi" / "strict_json.py").is_file())
            (source / "definition.pbir").write_text('{"version": 1, "version": 2}', encoding="utf-8")
            self.assertNotEqual(subprocess.run([sys.executable, str(repo / "cicd" / "powerbi" / "validate_powerbi.py"), "--repo", str(repo), "--mapping", str(mapping)], capture_output=True).returncode, 0)
            (source / "definition.pbir").write_text('{}', encoding="utf-8")
            yaml = (repo / "cicd" / "powerbi-validation.yml").read_text(encoding="utf-8")
            self.assertNotIn("serviceConnection", yaml)
            self.assertNotIn("FABRIC_APP_SECRET", yaml)
            plan = subprocess.run(common + ["plan", *args], capture_output=True, text=True)
            self.assertTrue(all(item["action"] == "unchanged" for item in json.loads(plan.stdout)["changes"]))


if __name__ == "__main__":
    unittest.main()
