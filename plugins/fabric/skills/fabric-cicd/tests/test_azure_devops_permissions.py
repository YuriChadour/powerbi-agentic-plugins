import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_permissions as module


class PipelinePermissionTests(unittest.TestCase):
    def test_explicit_and_open_access_are_separate_and_redacted(self):
        requirements = [{"resource_type": "variablegroup", "resource_id": "12", "pipeline_id": 7}]
        def read(url, token):
            self.assertTrue(url.startswith("https://dev.azure.com/org/My%20Project/"))
            return {"resource": {"type": "variablegroup", "id": "12"}, "allPipelines": {"authorized": True, "authorizedBy": "private-marker"}, "pipelines": [{"id": 7, "authorized": True, "authorizedBy": "private-marker"}]}
        result = module.inspect("org", "My Project", requirements, token_provider=lambda: "token-marker", read=read)
        self.assertEqual(result["resources"][0]["explicit_pipeline_access"], "authorized")
        self.assertIs(result["resources"][0]["open_access"], True)
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("marker", json.dumps(result))

    def test_missing_open_access_and_malformed_or_failed_reads_are_unknown(self):
        requirements = [{"resource_type": "environment", "resource_id": "12", "pipeline_id": 7}]
        result = module.inspect("org", "project", requirements, token_provider=lambda: "token", read=lambda *_: {"resource": {"type": "environment", "id": "12"}, "pipelines": []})
        self.assertEqual(result["resources"][0]["explicit_pipeline_access"], "not-observed")
        self.assertEqual(result["resources"][0]["open_access"], "unknown")
        bad = module.inspect("org", "project", requirements, token_provider=lambda: "token", read=lambda *_: {"resource": {"type": "environment", "id": "99"}, "pipelines": []})
        self.assertEqual(bad["resources"][0]["status"], "unknown")
        self.assertEqual(module.inspect("org", "\ud800", requirements)["status"], "invalid")
        with patch.object(module.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                module._read("https://attacker.invalid/_apis/pipelines/pipelinepermissions/environment/12?api-version=7.1-preview.1", "token")
            opener.assert_not_called()
