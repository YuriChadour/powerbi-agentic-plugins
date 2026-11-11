import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_branch_access import NAMESPACE, branch_token, inspect


class BranchAccessTests(unittest.TestCase):
    def setUp(self):
        self.project = "00000000-0000-4000-8000-000000000001"
        self.repository = "00000000-0000-4000-8000-000000000002"
        self.descriptor = "Microsoft.TeamFoundation.Identity;S-1-9-123"

    def test_branch_token_preserves_case_and_slash_hierarchy(self):
        token = branch_token(self.project, self.repository, "DEV/test")
        self.assertTrue(token.endswith("/refs/heads/440045005600/7400650073007400/"))
        self.assertNotEqual(token, branch_token(self.project, self.repository, "dev/test"))
        for branch in ("../bad", "-bad", "refs/heads/DEV", "bad name", "@{-1}"):
            with self.subTest(branch=branch), self.assertRaises(ValueError):
                branch_token(self.project, self.repository, branch)

    def test_acl_bits_are_distinct_and_never_authorize_direct_push(self):
        scope = branch_token(self.project, self.repository, "DEV")
        namespace = {"value": [{"namespaceId": NAMESPACE, "actions": [{"name": "GenericContribute", "bit": 4}, {"name": "PolicyExempt", "bit": 128}]}]}
        acl = {"value": [{"token": scope, "acesDictionary": {self.descriptor: {"descriptor": self.descriptor, "extendedInfo": {"effectiveAllow": 132, "effectiveDeny": 128}}}}]}
        def read(url, token):
            return namespace if "/securitynamespaces/" in url else acl
        result = inspect("org", self.project, self.repository, "DEV", self.descriptor, token_provider=lambda: "token", read=read)
        self.assertEqual(result["contribute"], "allowed")
        self.assertEqual(result["bypass_policies_when_pushing"], "denied")
        self.assertFalse(result["group_membership_verified"])
        self.assertFalse(result["direct_push_authorized"])
        self.assertNotIn(self.descriptor, str(result))
        del acl["value"][0]["acesDictionary"][self.descriptor]["extendedInfo"]
        self.assertEqual(inspect("org", self.project, self.repository, "DEV", self.descriptor, token_provider=lambda: "token", read=read)["status"], "unknown")

    def test_invalid_descriptor_stops_before_network(self):
        calls = []
        result = inspect("org", self.project, self.repository, "DEV", "identity,other", token_provider=lambda: "token", read=lambda *args: calls.append(args))
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(calls)
        result = inspect("org", self.project, self.repository, "DEV", "ghp_" + "a" * 24, token_provider=lambda: "token", read=lambda *args: calls.append(args))
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(calls)


if __name__ == "__main__":
    unittest.main()
