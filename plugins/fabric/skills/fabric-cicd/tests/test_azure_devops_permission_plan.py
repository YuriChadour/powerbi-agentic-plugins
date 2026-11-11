import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_permission_plan as module
from azure_devops_permission_plan import plan


class PipelinePermissionPlanTests(unittest.TestCase):
    def test_reports_exact_selected_change_and_never_writes(self):
        requirement = [{"resource_type": "environment", "resource_id": "12", "pipeline_id": 34}]
        def reader(org, project, selected):
            return {"status": "observed", "resources": [{"requirement_index": 1, "status": "observed", "explicit_pipeline_access": "not-authorized", "open_access": False}]}
        report = plan("org", "project", "fabric", requirement, reader=reader)
        self.assertEqual(report["changes"][0]["action"], "authorize-selected-pipeline")
        self.assertEqual(report["changes"][0]["pipeline_id"], 34)
        self.assertFalse(report["resource_ownership_verified"])
        self.assertFalse(report["external_writes"])
        self.assertFalse(report["deployment_authorized"])
        def already(org, project, selected):
            return {"status": "observed", "resources": [{"requirement_index": 1, "status": "observed", "explicit_pipeline_access": "authorized", "open_access": False}]}
        self.assertEqual(plan("org", "project", "fabric", requirement, reader=already)["changes"][0]["action"], "unchanged")

    def test_open_or_unknown_access_blocks_planning(self):
        requirement = [{"resource_type": "endpoint", "resource_id": "123", "pipeline_id": 4}]
        for access in (True, "unknown"):
            with self.subTest(access=access):
                reader = lambda *args: {"status": "observed", "resources": [{"requirement_index": 1, "status": "observed", "explicit_pipeline_access": "authorized", "open_access": access}]}
                self.assertEqual(plan("org", "project", "fabric", requirement, reader=reader)["status"], "blocked")
        self.assertEqual(plan("org", "project", "mixed", requirement)["status"], "invalid")
        self.assertEqual(plan("org", "project", "fabric", requirement, reader=lambda *args: (_ for _ in ()).throw(RuntimeError("private-marker")))["status"], "unknown")

    def test_plan_is_read_only_and_save_requires_new_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            requirements = root / "requirements.json"
            requirements.write_text(json.dumps([{"resource_type": "environment", "resource_id": "12", "pipeline_id": 34}]), encoding="utf-8")
            output = root / "review.json"
            common = ["--organization", "org", "--project", "project", "--scope", "fabric", "--requirements", str(requirements)]
            report = {"status": "planned-unverified", "external_writes": False}
            with patch.object(module, "plan", return_value=report), patch.object(sys, "argv", ["tool", "plan", *common]), patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(module.main(), 0)
            self.assertFalse(output.exists())
            with patch.object(module, "plan", return_value=report), patch.object(sys, "argv", ["tool", "save-plan", *common, "--output", str(output)]), patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(module.main(), 0)
                self.assertTrue(output.exists())
                with patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit):
                    module.main()


if __name__ == "__main__":
    unittest.main()
