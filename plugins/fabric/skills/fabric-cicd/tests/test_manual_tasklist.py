import sys
import unittest
from pathlib import Path

from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from manual_evidence import required_checks
from manual_tasklist import build


class ManualTaskListTests(unittest.TestCase):
    def test_generated_tasks_match_evidence_ids_and_remain_pending(self):
        contract = valid()
        tasks = build(contract)
        self.assertEqual([item["id"] for item in tasks["checks"]], required_checks(contract))
        self.assertTrue(all(item["status"] == "pending" for item in tasks["checks"]))
        self.assertEqual(tasks["target_selector"], {"kind": "name", "value": "example"})
        self.assertFalse(tasks["verification_authenticated"])

    def test_secret_like_values_do_not_enter_task_list(self):
        contract = valid()
        contract["managed_items"][0]["path"] = "ghp_" + "a" * 24
        with self.assertRaises(ValueError):
            build(contract)


if __name__ == "__main__":
    unittest.main()
