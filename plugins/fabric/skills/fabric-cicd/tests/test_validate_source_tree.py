import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from test_managed_items import valid_contract

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    spec = importlib.util.spec_from_file_location("source_tree", SCRIPTS / "validate_source_tree.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
finally:
    sys.path.remove(str(SCRIPTS))


class SourceTreeTests(unittest.TestCase):
    def test_checks_scope_and_rejects_invalid_source_and_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = valid_contract()
            contract["managed_items"][0]["path"] = "Example.Lakehouse"
            contract["managed_items"][1]["path"] = "Example.Notebook"
            contract["managed_items"][1]["dependencies"] = ["Example.Lakehouse"]
            lakehouse = root / "fabric" / "Example.Lakehouse"
            notebook = root / "fabric" / "Example.Notebook"
            lakehouse.mkdir(parents=True)
            notebook.mkdir()
            (lakehouse / "lakehouse.metadata.json").write_text("{}", encoding="utf-8")
            for folder, item in zip((lakehouse, notebook), contract["managed_items"]):
                (folder / ".platform").write_text(json.dumps({"metadata": {"type": item["type"], "displayName": folder.stem}, "config": {"logicalId": item["logical_id"]}}), encoding="utf-8")
            code = notebook / "notebook-content.py"
            code.write_text("x = 1", encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "valid")
            pipeline = root / "fabric" / "Example.DataPipeline"
            pipeline.mkdir()
            pipeline_item = {"path": "Example.DataPipeline", "type": "DataPipeline", "logical_id": "00000000-0000-4000-8000-000000000099", "dependencies": []}
            contract["managed_items"].append(pipeline_item)
            (pipeline / ".platform").write_text(json.dumps({"metadata": {"type": "DataPipeline", "displayName": "Example"}, "config": {"logicalId": pipeline_item["logical_id"]}}), encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")
            (pipeline / "pipeline-content.json").write_text('{"properties": {}}', encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "valid")
            contract["managed_items"].pop()
            original_metadata = (notebook / ".platform").read_text(encoding="utf-8")
            (notebook / ".platform").write_text("{}", encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")
            (notebook / ".platform").write_text(original_metadata, encoding="utf-8")
            code.write_text("x = (", encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")
            code.write_text("%%sql\nSELECT 1", encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")
            code.write_text('config = {"password":"not-a-real-secret"}', encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")
            code.write_text("x = 1", encoding="utf-8")
            (lakehouse / "lakehouse.metadata.json").write_text("{", encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")
            (lakehouse / "lakehouse.metadata.json").write_text("{}", encoding="utf-8")
            data = lakehouse / "Files"
            data.mkdir()
            (data / "data.json").write_text("{}", encoding="utf-8")
            self.assertEqual(module.validate_tree(root, contract)["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
