import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from notebook_binding import assess


class NotebookBindingTests(unittest.TestCase):
    def test_binding_matches_and_rejects_mismatch_and_encoded_values(self):
        workspace = "00000000-0000-4000-8000-000000000001"
        lakehouse = "00000000-0000-4000-8000-000000000002"
        def source(ws, lh):
            metadata = {"dependencies": {"lakehouse": {"default_lakehouse": lh, "default_lakehouse_workspace_id": ws}}}
            return "# METADATA ********************\n" + "\n".join("# META " + line for line in json.dumps(metadata, indent=2).splitlines()) + "\n# CELL ********************\nx=1\n"
        self.assertEqual(assess(source(workspace, lakehouse), workspace, lakehouse)["status"], "matched-unverified")
        self.assertEqual(assess(source(workspace, lakehouse), workspace, "00000000-0000-4000-8000-000000000003")["status"], "mismatch")
        self.assertEqual(assess(source(workspace, lakehouse.replace("-", "%2D")), workspace, lakehouse)["status"], "matched-unverified")
        self.assertEqual(assess(source(workspace, lakehouse.replace("-", "%252D")), workspace, lakehouse)["status"], "unknown")
        self.assertEqual(assess(source(workspace, lakehouse.replace("-", "%2")), workspace, lakehouse)["status"], "unknown")
        self.assertEqual(assess(source(workspace, lakehouse) + source(workspace, lakehouse), workspace, lakehouse)["status"], "unknown")
        self.assertEqual(assess("# CELL\nx=1", workspace, lakehouse)["status"], "unknown")
        duplicate = '# META {"dependencies": {"lakehouse": {}, "lakehouse": {}}}'
        self.assertEqual(assess(duplicate, workspace, lakehouse)["status"], "unknown")

    def test_cli_missing_binding_is_not_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            notebook = root / "notebook-content.py"
            notebook.write_text("x = 1", encoding="utf-8")
            script = Path(__file__).parents[1] / "scripts" / "notebook_binding.py"
            result = subprocess.run([sys.executable, str(script), "--notebook", str(notebook), "--workspace-id", "00000000-0000-4000-8000-000000000001", "--lakehouse-id", "00000000-0000-4000-8000-000000000002"], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["status"], "unknown")
