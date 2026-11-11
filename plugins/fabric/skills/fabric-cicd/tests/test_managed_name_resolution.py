import hashlib
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from managed_name_resolution import inspect
from snapshot_fixture import make_snapshot


class ManagedNameResolutionTests(unittest.TestCase):
    def setUp(self):
        self.artifact = make_snapshot("a" * 40)
        self.digest = hashlib.sha256(self.artifact).hexdigest()
        with zipfile.ZipFile(io.BytesIO(self.artifact)) as archive:
            self.managed = json.loads(archive.read("cicd/managed-items.yml"))
        self.target = valid()
        self.target["target"].pop("workspace_name")
        self.workspace = "00000000-0000-4000-8000-000000000099"
        self.target["target"]["workspace_id"] = self.workspace
        self.target["managed_items"] = [{key: item[key] for key in ("path", "type", "dependencies")} for item in self.managed["managed_items"]]
        self.item = {"id": "00000000-0000-4000-8000-000000000098", "workspaceId": self.workspace, "logicalId": None, "type": "Notebook", "displayName": "Example"}

    def inspect_items(self, page):
        return inspect(self.artifact, self.digest, self.target, self.managed, "Example.Notebook", read_page=lambda _: page)

    def test_exact_candidate_remains_unverified_and_no_match_is_not_absence(self):
        result = self.inspect_items({"value": [self.item]})
        self.assertEqual(result["status"], "candidate-unverified")
        self.assertEqual(result["item_id"], self.item["id"])
        self.assertEqual(result["logical_identity"], "unassigned")
        self.assertFalse(result["ownership_verified"])
        self.assertFalse(result["deployment_authorized"])
        result = self.inspect_items({"value": []})
        self.assertEqual(result["status"], "not-observed")
        self.assertFalse(result["absence_proven"])

    def test_conflicts_duplicate_names_and_incomplete_inventory_fail_closed(self):
        self.item["logicalId"] = self.managed["managed_items"][0]["logical_id"]
        self.assertEqual(self.inspect_items({"value": [self.item]})["status"], "conflict")
        self.item["logicalId"] = None
        other = dict(self.item, id="00000000-0000-4000-8000-000000000097", type="Lakehouse")
        self.assertEqual(self.inspect_items({"value": [self.item, other]})["status"], "ambiguous")
        self.assertEqual(self.inspect_items({"value": [], "continuationToken": "x", "continuationUri": "https://evil.invalid/v1/items?continuationToken=x"})["status"], "unknown")
        self.assertEqual(inspect(self.artifact, "b" * 64, self.target, self.managed, "Example.Notebook", read_page=lambda _: self.fail("Must not read"))["status"], "unknown")

    def test_pagination_is_complete_and_case_changes_require_review(self):
        self.item["logicalId"] = self.managed["managed_items"][1]["logical_id"]
        pages = iter(({"value": [], "continuationToken": "next"}, {"value": [self.item]}))
        report = inspect(self.artifact, self.digest, self.target, self.managed, "Example.Notebook", read_page=lambda _: next(pages))
        self.assertEqual(report["status"], "candidate-unverified")
        self.assertEqual(report["logical_identity"], "matched-unverified")
        self.item["displayName"] = "example"
        self.assertEqual(self.inspect_items({"value": [self.item]})["status"], "conflict")


if __name__ == "__main__":
    unittest.main()
