import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from validate_item_files import validate, validate_metadata, validate_definition
import json


class ItemFilesTests(unittest.TestCase):
    def test_supported_item_types_require_definition_and_git_metadata(self):
        for kind, content in (("Lakehouse", "lakehouse.metadata.json"), ("Notebook", "notebook-content.py"), ("DataPipeline", "pipeline-content.json")):
            with self.subTest(kind=kind):
                self.assertEqual(validate(kind, {content, ".platform"}), [])
                self.assertEqual(validate(kind, {content, "item.metadata.json", "item.config.json"}), [])
                self.assertTrue(validate(kind, {".platform"}))
                self.assertTrue(validate(kind, {content}))
                self.assertTrue(validate(kind, {content, ".platform", "item.metadata.json"}))

    def test_git_metadata_identity_and_legacy_format(self):
        identifier = "00000000-0000-4000-8000-000000000001"
        metadata = {"type": "Notebook", "displayName": "Example"}
        config = {"logicalId": identifier}
        platform = json.dumps({"metadata": metadata, "config": config}).encode()
        self.assertEqual(validate_metadata("Notebook", identifier, {".platform": platform}), [])
        self.assertTrue(validate_metadata("Notebook", identifier, {".platform": b'{"metadata":{},"metadata":{},"config":{}}'}))
        self.assertTrue(validate_definition("Lakehouse", b'{"properties":{},"properties":{}}'))
        self.assertTrue(validate_definition("Lakehouse", b'{"properties":{"x":NaN}}'))
        self.assertEqual(validate_metadata("Notebook", identifier, {"item.metadata.json": json.dumps(metadata).encode(), "item.config.json": json.dumps(config).encode()}), [])
        self.assertTrue(validate_metadata("Lakehouse", identifier, {".platform": platform}))
        self.assertTrue(validate_metadata("Notebook", "00000000-0000-4000-8000-000000000002", {".platform": platform}))

    def test_basic_definition_structure(self):
        self.assertEqual(validate_definition("Lakehouse", b'{}'), [])
        self.assertTrue(validate_definition("Lakehouse", b'[]'))
        self.assertEqual(validate_definition("DataPipeline", b'{"properties": {"activities": []}}'), [])
        self.assertTrue(validate_definition("DataPipeline", b'{}'))
        self.assertTrue(validate_definition("DataPipeline", b'{"properties": {"activities": [{"name": "x"}]}}'))
