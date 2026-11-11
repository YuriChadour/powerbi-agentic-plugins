import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_artifact import inspect


class ArtifactMetadataTests(unittest.TestCase):
    def test_selected_artifact_is_read_without_claiming_provenance(self):
        calls = []
        def read(url, token):
            calls.append((url, token))
            return {"name": "fabric-source-snapshot", "signedContent": {"url": "secret-url-marker"}}
        result = inspect("example-org", "Project One", 7, 42, "fabric-source-snapshot", token_provider=lambda: "read-token-marker", read=read)
        self.assertEqual(result["status"], "observed-unverified")
        self.assertFalse(result["artifact_provenance_verified"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("marker", json.dumps(result))
        self.assertIn("/pipelines/7/runs/42/artifacts?", calls[0][0])
        self.assertNotIn("signedContent", calls[0][0])

    def test_missing_mismatched_or_invalid_inputs_fail_closed(self):
        read = lambda url, token: {"name": "other"}
        self.assertEqual(inspect("org", "project", 7, 42, "fabric-source-snapshot", token_provider=lambda: "token", read=read)["status"], "unknown")
        self.assertEqual(inspect("org", "project", True, 42, "x", token_provider=lambda: "token", read=read)["status"], "invalid")
        self.assertEqual(inspect("org", "../project", 7, 42, "x", token_provider=lambda: "token", read=read)["status"], "invalid")
        self.assertEqual(inspect("org", "project", 7, 42, "x", token_provider=lambda: "", read=read)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
