import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import key_vault_preflight as module
import test_protected_identity as fixtures


class KeyVaultPreflightTests(unittest.TestCase):
    def test_only_designated_identity_can_test_without_returning_secret(self):
        contract, managed, workspace, env = fixtures.ProtectedIdentityTests().inputs()
        contract["deployment"]["key_vault"] = {"name": "example-vault", "secret_name": "approved-secret"}
        credential = Mock()
        credential.get_token.return_value = SimpleNamespace(token="private-token-marker")
        reader = Mock(return_value=True)
        result = module.inspect(contract, managed, workspace, "example-vault", "approved-secret", environment=env, credential_factory=Mock(return_value=credential), read_secret=reader)
        self.assertEqual(result["status"], "retrievable-unverified")
        self.assertFalse(result["secret_value_returned"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("private", json.dumps(result))
        credential.get_token.assert_called_once_with("https://vault.azure.net/.default")
        credential.close.assert_called_once()
        self.assertEqual(reader.call_count, 1)

    def test_failures_are_redacted_and_do_not_fallback(self):
        contract, managed, workspace, env = fixtures.ProtectedIdentityTests().inputs()
        contract["deployment"]["key_vault"] = {"name": "example-vault", "secret_name": "approved-secret"}
        factory, reader = Mock(), Mock()
        result = module.inspect(contract, managed, workspace, "example-vault", "approved-secret", environment={"AZURE_CLIENT_SECRET": "secret-marker"}, credential_factory=factory, read_secret=reader)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("secret-marker", json.dumps(result))
        factory.assert_not_called()
        reader.assert_not_called()
        self.assertEqual(module.inspect(contract, managed, workspace, "evil.example", "secret", environment=env, credential_factory=factory, read_secret=reader)["status"], "blocked")
        self.assertEqual(module.inspect(contract, managed, workspace, "other-vault", "approved-secret", environment=env, credential_factory=factory, read_secret=reader)["status"], "blocked")

    def test_http_secret_value_is_reduced_to_boolean(self):
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"value": "private-marker", "attributes": {"enabled": true}}'
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch.object(module.urllib.request, "build_opener", return_value=opener):
            self.assertIs(module._read_secret("token", "example-vault", "approved-secret"), True)
            self.assertTrue(opener.open.call_args.args[0].full_url.startswith("https://example-vault.vault.azure.net/"))
        with self.assertRaises(ValueError):
            module._read_secret("token", "evil.example", "secret")
