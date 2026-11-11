import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import source_repository
from test_managed_items import valid_contract
from test_target_contract import valid


class SourceRepositoryTests(unittest.TestCase):
    def test_explicit_remote_matches_without_exposing_url(self):
        contract, managed = valid(), valid_contract()
        contract["source"]["repository"] = "owner/repo"
        result = SimpleNamespace(returncode=0, stdout="https://github.com/owner/repo.git\n")
        with patch.object(source_repository.subprocess, "run", return_value=result) as run:
            report = source_repository.inspect(Path("."), contract, managed, "origin")
        self.assertEqual(report["status"], "matched-unverified")
        self.assertFalse(report["release_authorized"])
        self.assertNotIn("github.com", json.dumps(report))
        self.assertEqual(run.call_args.args[0][1], "--no-optional-locks")

    def test_credentials_unknown_hosts_and_wrong_repositories_fail_closed(self):
        contract, managed = valid(), valid_contract()
        contract["source"]["repository"] = "repo"
        for url, expected in (("https://user:secret-marker@github.com/owner/repo.git", "unknown"), ("https://enterprise.invalid/owner/repo.git", "unknown"), ("https://github.com/other/repo.git", "mismatch")):
            with self.subTest(url=url), patch.object(source_repository.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=url + "\n")):
                report = source_repository.inspect(Path("."), contract, managed, "origin")
                self.assertEqual(report["status"], expected)
                self.assertNotIn("secret-marker", json.dumps(report))

    def test_azure_devops_https_and_ssh_are_supported(self):
        self.assertEqual(source_repository._identity("https://dev.azure.com/org/project/_git/repo"), ("AzureDevOps", ("org", "project", "repo")))
        self.assertEqual(source_repository._identity("git@ssh.dev.azure.com:v3/org/project/repo"), ("AzureDevOps", ("org", "project", "repo")))
        self.assertIsNone(source_repository._identity("https://dev.azure.com/org/project/_git/repo%2Fextra"))
