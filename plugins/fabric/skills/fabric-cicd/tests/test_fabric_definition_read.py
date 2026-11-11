import base64
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from test_managed_items import valid_contract
from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from fabric_definition_read import inspect
from snapshot_fixture import make_snapshot


class FabricDefinitionReadTests(unittest.TestCase):
    def test_null_logical_id_requires_explicit_snapshot_bound_link(self):
        source = make_snapshot("a" * 40)
        digest = hashlib.sha256(source).hexdigest()
        with zipfile.ZipFile(io.BytesIO(source)) as archive:
            managed = json.loads(archive.read("cicd/managed-items.yml"))
        contract = valid()
        contract["managed_items"] = [{key: value[key] for key in ("path", "type", "dependencies")} for value in managed["managed_items"]]
        contract["target"].pop("workspace_name")
        workspace = "00000000-0000-4000-8000-000000000099"
        item = "00000000-0000-4000-8000-000000000098"
        contract["target"]["workspace_id"] = workspace
        link = {"version": 1, "workspace_id": workspace, "item_id": item, "item_path": "Example.Notebook", "source_logical_id": managed["managed_items"][1]["logical_id"], "item_type": "Notebook", "display_name": "Example", "source_revision": "a" * 40, "artifact_sha256": digest}
        identity = {"id": item, "workspaceId": workspace, "logicalId": None, "type": "Notebook", "displayName": "Example"}
        response = {"definition": {"parts": [{"path": "notebook-content.py", "payloadType": "InlineBase64", "payload": base64.b64encode(b"x=1").decode()}]}}
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return 200, {}, identity if method == "GET" else response
        args = (contract, managed, workspace, item, "Example.Notebook", {"notebook-content.py": b"x=1"})
        opts = {"token_provider": lambda: "token", "request": request}
        self.assertEqual(inspect(*args, **opts)["status"], "unknown")
        result = inspect(*args, identity_link=link, artifact=source, artifact_digest=digest, **opts)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertFalse(result["identity_link_provenance_verified"])
        self.assertFalse(result["deployment_authorized"])
        calls.clear()
        bad = dict(link, item_id="00000000-0000-4000-8000-000000000097")
        self.assertEqual(inspect(*args, identity_link=bad, artifact=source, artifact_digest=digest, **opts)["status"], "unknown")
        self.assertFalse(calls)
        bad = dict(link, display_name="Other")
        self.assertEqual(inspect(*args, identity_link=bad, artifact=source, artifact_digest=digest, **opts)["status"], "unknown")
        self.assertFalse(calls)
        bad = dict(link, artifact_sha256="b" * 64)
        self.assertEqual(inspect(*args, identity_link=bad, artifact=source, artifact_digest=digest, **opts)["status"], "unknown")
        self.assertFalse(calls)
        bad = dict(link, source_logical_id=managed["managed_items"][0]["logical_id"])
        self.assertEqual(inspect(*args, identity_link=bad, artifact=source, artifact_digest=digest, **opts)["status"], "unknown")
        self.assertFalse(calls)
        identity["displayName"] = "Other"
        self.assertEqual(inspect(*args, identity_link=link, artifact=source, artifact_digest=digest, **opts)["status"], "unknown")
        identity["displayName"] = "Example"
        identity["logicalId"] = managed["managed_items"][0]["logical_id"]
        self.assertEqual(inspect(*args, identity_link=link, artifact=source, artifact_digest=digest, **opts)["status"], "unknown")
    def inputs(self):
        contract, managed = valid(), valid_contract()
        managed["managed_items"] = [dict(managed["managed_items"][1], path="example.Notebook", dependencies=[])]
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
        workspace = contract["target"]["workspace_id"]
        item = "00000000-0000-4000-8000-000000000098"
        identity = {"id": item, "workspaceId": workspace, "logicalId": managed["managed_items"][0]["logical_id"], "type": "Notebook"}
        response = {"definition": {"parts": [{"path": "notebook-content.py", "payloadType": "InlineBase64", "payload": base64.b64encode(b"x=1").decode()}]}}
        return contract, managed, workspace, item, identity, response

    def test_direct_read_compares_parts_and_hides_response(self):
        contract, managed, workspace, item, identity, response = self.inputs()
        def request(method, path, token):
            return (200, {}, identity if method == "GET" else response)
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=request)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertTrue(result["target_definition_read"])
        self.assertFalse(result["deployment_authorized"])
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=2"}, token_provider=lambda: "token", request=request)
        self.assertEqual(result["status"], "mismatch")
        identity["workspaceId"] = managed["workspaces"]["dev"]["id"]
        self.assertEqual(inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=request)["status"], "unknown")

    def test_long_running_operation_and_invalid_inputs(self):
        contract, managed, workspace, item, identity, response = self.inputs()
        operation = "00000000-0000-4000-8000-000000000097"
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            if path.endswith("getDefinition"):
                return 202, {"x-ms-operation-id": operation, "Retry-After": "1"}, {}
            if path == "operations/" + operation:
                return 200, {}, {"status": "Succeeded"}
            if path.endswith("/result"):
                return 200, {}, response
            return 200, {}, identity
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=request, monotonic=lambda: 0, sleep=lambda seconds: None)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertIn(("GET", "operations/" + operation + "/result"), calls)
        calls.clear()
        result = inspect(contract, managed, managed["workspaces"]["dev"]["id"], item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=request)
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(calls)
        contract["source"]["branch"] = "other"
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=request)
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(calls)
        contract["source"]["branch"] = managed["dev_git"]["branch"]
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"../unsafe": b"x=1"}, token_provider=lambda: "token", request=request)
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(calls)

    def test_failed_read_and_invalid_retry_do_not_expose_diagnostics(self):
        contract, managed, workspace, item, identity, response = self.inputs()
        def broken(method, path, token):
            if method == "GET":
                return 200, {}, identity
            raise RuntimeError("private-marker")
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=broken)
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("private-marker", str(result))
        def no_retry(method, path, token):
            return (200, {}, identity) if method == "GET" else (202, {"x-ms-operation-id": "00000000-0000-4000-8000-000000000097"}, {})
        result = inspect(contract, managed, workspace, item, "example.Notebook", {"notebook-content.py": b"x=1"}, token_provider=lambda: "token", request=no_retry, sleep=lambda _: self.fail("Must not poll"))
        self.assertEqual(result["status"], "unknown")

    def test_cli_rejects_duplicate_expected_parts(self):
        contract, managed, workspace, item, _, _ = self.inputs()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "target.json").write_text(json.dumps(contract), encoding="utf-8")
            (root / "managed.json").write_text(json.dumps(managed), encoding="utf-8")
            (root / "parts.json").write_text('{"a":"eA==","a":"eQ=="}', encoding="utf-8")
            script = Path(__file__).parents[1] / "scripts" / "fabric_definition_read.py"
            result = subprocess.run([sys.executable, str(script), "--contract", str(root / "target.json"), "--managed-contract", str(root / "managed.json"), "--workspace-id", workspace, "--item-id", item, "--item-path", "example.Notebook", "--expected-parts", str(root / "parts.json")], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("eA==", result.stderr)


if __name__ == "__main__":
    unittest.main()
