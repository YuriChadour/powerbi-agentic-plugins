import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_build as module


class BuildProvenanceTests(unittest.TestCase):
    def test_build_identity_and_revision_are_compared_without_authorizing_release(self):
        requirement = {"build_id": 14, "definition_id": 6, "repository_id": "00000000-0000-4000-8000-000000000001", "branch": "refs/heads/DEV", "revision": "a" * 40}
        body = {"id": 14, "definition": {"id": 6}, "repository": {"id": requirement["repository_id"], "type": "TfsGit", "url": "private-marker"}, "sourceBranch": "refs/heads/DEV", "sourceVersion": "a" * 40, "status": "completed", "result": "succeeded"}
        def inspect():
            return module.inspect("example", "project", requirement, token_provider=lambda: "secret-marker", read=lambda *_: body)
        result = inspect()
        self.assertEqual(result["status"], "matched-unverified")
        self.assertEqual(result["source_repository_match"], "not-inspected")
        self.assertFalse(result["artifact_provenance_verified"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("marker", json.dumps(result))
        source = {"provider": "AzureDevOps", "organization": "example", "project": "source-project", "repository": "source-repo"}
        repo = {"id": requirement["repository_id"], "name": "source-repo", "project": {"name": "source-project"}, "remoteUrl": "private-marker"}
        linked = module.inspect("example", "project", requirement, source_repository=source, token_provider=lambda: "secret-marker", read=lambda *_: body, read_repository=lambda *_: repo)
        self.assertEqual(linked["source_repository_match"], "matched-unverified")
        self.assertNotIn("marker", json.dumps(linked))
        other_org = dict(source, organization="another-org")
        linked = module.inspect("example", "project", requirement, source_repository=other_org, token_provider=lambda: "secret-marker", read=lambda *_: body, read_repository=lambda *_: repo)
        self.assertEqual(linked["source_repository_match"], "unknown")
        repo["name"] = "wrong"
        linked = module.inspect("example", "project", requirement, source_repository=source, token_provider=lambda: "secret-marker", read=lambda *_: body, read_repository=lambda *_: repo)
        self.assertEqual(linked["source_repository_match"], "mismatch")
        body["sourceVersion"] = "b" * 40
        self.assertEqual(inspect()["status"], "mismatch")
        body["sourceVersion"] = "a" * 40
        body["result"] = "failed"
        self.assertEqual(inspect()["status"], "mismatch")
        def unavailable():
            raise RuntimeError("secret-marker")
        failure = module.inspect("example", "project", requirement, token_provider=unavailable)
        self.assertEqual(failure["status"], "unknown")
        self.assertNotIn("secret-marker", json.dumps(failure))

    def test_invalid_identity_and_untrusted_host_fail_closed(self):
        self.assertEqual(module.inspect("example", "project", {})["status"], "invalid")
        with patch.object(module.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                module._read("https://attacker.invalid/_apis/build/builds/14?api-version=7.1", "secret")
            with self.assertRaises(ValueError):
                module._read_repository("https://attacker.invalid/_apis/git/repositories/00000000-0000-4000-8000-000000000001?api-version=7.1", "secret")
            opener.assert_not_called()
