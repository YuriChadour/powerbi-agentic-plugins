import json
import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from managed_inventory import inspect
import lifecycle
from test_managed_items import valid_contract
from test_target_contract import valid
from snapshot_fixture import make_snapshot


class ManagedInventoryTests(unittest.TestCase):
    def test_matches_logical_identity_without_claiming_absence(self):
        manifest = valid_contract()
        workspace = "00000000-0000-4000-8000-000000000099"
        item = {"id": "00000000-0000-4000-8000-000000000098", "workspaceId": workspace, "logicalId": manifest["managed_items"][0]["logical_id"], "type": manifest["managed_items"][0]["type"], "displayName": "private-marker"}
        result = inspect(workspace, manifest, lambda _: {"value": [item]})
        self.assertEqual(result["managed_items"][0]["status"], "matched")
        self.assertEqual(result["managed_items"][0]["item_id"], item["id"])
        self.assertEqual(result["managed_items"][1]["status"], "not-observed")
        self.assertFalse(result["absence_proven"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("private-marker", json.dumps(result))
        item["type"] = "Notebook" if item["type"] != "Notebook" else "Lakehouse"
        self.assertEqual(inspect(workspace, manifest, lambda _: {"value": [item]})["managed_items"][0]["status"], "mismatch")

    def test_duplicate_and_unsafe_pagination_fail_closed(self):
        manifest = valid_contract()
        workspace = "00000000-0000-4000-8000-000000000099"
        item = {"id": "00000000-0000-4000-8000-000000000098", "workspaceId": workspace, "logicalId": manifest["managed_items"][0]["logical_id"], "type": manifest["managed_items"][0]["type"]}
        self.assertEqual(inspect(workspace, manifest, lambda _: {"value": [item, item]})["status"], "unknown")
        page = {"value": [], "continuationToken": "abc", "continuationUri": "https://attacker.invalid/v1/items?continuationToken=abc"}
        self.assertEqual(inspect(workspace, manifest, lambda _: page)["status"], "unknown")
        pages = iter(({"value": [], "continuationToken": "abc"}, {"value": [item]}))
        self.assertEqual(inspect(workspace, manifest, lambda _: next(pages))["status"], "observed")

    def test_null_target_logical_id_does_not_prove_item_absence(self):
        manifest = valid_contract()
        workspace = "00000000-0000-4000-8000-000000000099"
        item = {"id": "00000000-0000-4000-8000-000000000098", "workspaceId": workspace, "logicalId": None, "type": manifest["managed_items"][0]["type"]}
        result = inspect(workspace, manifest, lambda _: {"value": [item]})
        self.assertEqual(result["managed_items"][0]["status"], "not-observed")
        self.assertFalse(result["absence_proven"])
        self.assertFalse(result["deployment_authorized"])

    def test_explicit_snapshot_link_matches_null_logical_id_only_as_unverified(self):
        artifact = make_snapshot("a" * 40)
        digest = hashlib.sha256(artifact).hexdigest()
        with zipfile.ZipFile(io.BytesIO(artifact)) as archive:
            managed = json.loads(archive.read("cicd/managed-items.yml"))
        target = valid()
        target["managed_items"] = [{key: item[key] for key in ("path", "type", "dependencies")} for item in managed["managed_items"]]
        target["target"].pop("workspace_name")
        workspace, item_id = "00000000-0000-4000-8000-000000000099", "00000000-0000-4000-8000-000000000098"
        target["target"]["workspace_id"] = workspace
        source = managed["managed_items"][1]
        link = {"version": 1, "workspace_id": workspace, "item_id": item_id, "item_path": source["path"], "source_logical_id": source["logical_id"], "item_type": source["type"], "display_name": "Example", "source_revision": "a" * 40, "artifact_sha256": digest}
        observed = {"id": item_id, "workspaceId": workspace, "logicalId": None, "type": "Notebook", "displayName": "Example"}
        options = {"target": target, "links": [link], "artifact": artifact, "digest": digest}
        result = inspect(workspace, managed, lambda _: {"value": [observed]}, **options)
        self.assertEqual(result["managed_items"][1]["status"], "matched-link-unverified")
        self.assertFalse(result["link_provenance_verified"])
        self.assertFalse(result["absence_proven"])
        with tempfile.TemporaryDirectory() as tmp, patch.object(lifecycle, "resolve_id", return_value={"status": "existing", "workspace_id": workspace}):
            calls = []
            def reader(actual_workspace, actual_managed, **kwargs):
                calls.append(kwargs)
                return inspect(actual_workspace, actual_managed, lambda _: {"value": [observed]}, **kwargs)
            report = lifecycle.assess(Path(tmp), target, managed, inspect_target=True, inspect_items=True, item_reader=reader, item_links=[link], item_artifact=artifact, item_digest=digest)
            self.assertEqual(report["managed_item_assessment"]["managed_items"][1]["status"], "matched-link-unverified")
            self.assertIn("managed_item_matches", report["release_readiness"]["unverified_requirements"])
            self.assertFalse(report["release_readiness"]["deployment_authorized"])
            self.assertEqual(len(calls), 1)
            blocked = lifecycle.assess(Path(tmp), target, managed, item_links=[link], item_artifact=artifact, item_digest=digest)
            self.assertEqual(blocked["status"], "blocked")
        observed["displayName"] = "wrong"
        self.assertEqual(inspect(workspace, managed, lambda _: {"value": [observed]}, **options)["managed_items"][1]["status"], "mismatch")
        observed["displayName"] = "Example"
        observed["logicalId"] = managed["managed_items"][0]["logical_id"]
        self.assertEqual(inspect(workspace, managed, lambda _: {"value": [observed]}, **options)["status"], "unknown")
        options["links"] = [dict(link, artifact_sha256="b" * 64)]
        self.assertEqual(inspect(workspace, managed, lambda _: self.fail("Must not read"), **options)["status"], "invalid")
