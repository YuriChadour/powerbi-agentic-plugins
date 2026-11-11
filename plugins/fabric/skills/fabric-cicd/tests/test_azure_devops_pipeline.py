import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_pipeline import inspect


class AzureDevOpsPipelineTests(unittest.TestCase):
    def test_selected_definition_and_repository_match_without_authorizing(self):
        repository_id = "00000000-0000-4000-8000-000000000001"
        mapping = {"provider": "AzureDevOps", "organization": "org", "project": "source", "repository": "repo"}
        definition = {"id": 7, "name": "fabric-release", "repository": {"id": repository_id, "type": "TfsGit"}, "process": {"yamlFilename": "/cicd/fabric-test.yml"}}
        repository = {"id": repository_id, "name": "repo", "project": {"name": "source", "id": "00000000-0000-4000-8000-000000000002"}}
        kwargs = {"token_provider": lambda: "token", "read": lambda url, token: definition, "read_repository": lambda url, token: repository}
        result = inspect("org", "project", 7, "fabric-release", mapping, **kwargs)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertFalse(result["deployment_authorized"])
        self.assertFalse(result["definition_protection_verified"])
        self.assertEqual(result["yaml_path"], "cicd/fabric-test.yml")
        self.assertEqual(inspect("org", "project", 7, "different", mapping, **kwargs)["status"], "mismatch")
        repository["name"] = "other"
        self.assertEqual(inspect("org", "project", 7, "fabric-release", mapping, **kwargs)["status"], "mismatch")

    def test_unavailable_or_other_provider_is_never_a_match(self):
        mapping = {"provider": "AzureDevOps", "organization": "org", "project": "source", "repository": "repo"}
        result = inspect("org", "project", 7, "pipeline", mapping, token_provider=lambda: "token", read=lambda *_: (_ for _ in ()).throw(RuntimeError("private-marker")))
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("private-marker", str(result))
        self.assertEqual(inspect("org", "project", 7, "pipeline", {"provider": "GitHub"})["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
