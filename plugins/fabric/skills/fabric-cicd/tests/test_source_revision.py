import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import source_revision
from test_managed_items import valid_contract
from test_target_contract import valid


class SourceRevisionTests(unittest.TestCase):
    def test_requires_selected_commit_and_ancestry_without_writes(self):
        contract, managed = valid(), valid_contract()
        revision = contract["source"]["revision"]
        outputs = [SimpleNamespace(returncode=0, stdout=b"DEV\n"), SimpleNamespace(returncode=0, stdout=(revision + "\n").encode()), SimpleNamespace(returncode=0, stdout=b""), SimpleNamespace(returncode=0, stdout=b"")]
        with patch.object(source_revision.subprocess, "run", side_effect=outputs) as run:
            result = source_revision.inspect(Path("."), contract, managed)
        self.assertEqual(result["status"], "observed")
        self.assertFalse(result["repository_identity_verified"])
        self.assertFalse(result["release_authorized"])
        self.assertTrue(all(call.args[0][1] == "--no-optional-locks" for call in run.call_args_list))
        with patch.object(source_revision.subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout=b"secret-marker")):
            self.assertEqual(source_revision.inspect(Path("."), contract, managed)["status"], "unknown")

    def test_mismatched_branch_stops_before_git(self):
        contract, managed = valid(), valid_contract()
        contract["source"]["branch"] = "other"
        with patch.object(source_revision.subprocess, "run") as run:
            self.assertEqual(source_revision.inspect(Path("."), contract, managed)["status"], "unknown")
            run.assert_not_called()
