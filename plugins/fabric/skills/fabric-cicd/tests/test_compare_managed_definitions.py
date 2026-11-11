import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from compare_managed_definitions import compare


class ManagedDefinitionComparisonTests(unittest.TestCase):
    def test_changed_missing_and_residual_do_not_delete_unmanaged(self):
        expected = {"a.Notebook": "a" * 64, "b.Lakehouse": "b" * 64}
        observed = {"a.Notebook": "c" * 64, "old.Notebook": "d" * 64, "unmanaged.Notebook": "e" * 64}
        result = compare(expected, observed, ["a.Notebook", "b.Lakehouse", "old.Notebook"])
        self.assertEqual(result["changed"], ["a.Notebook"])
        self.assertEqual(result["missing"], ["b.Lakehouse"])
        self.assertEqual(result["residual_managed"], ["old.Notebook"])
        self.assertEqual(result["unmanaged_count"], 1)
        self.assertFalse(result["deletions_authorized"])

    def test_incomplete_ownership_and_case_aliases_fail(self):
        with self.assertRaises(ValueError):
            compare({"a.Notebook": "a" * 64}, {}, [])
        with self.assertRaises(ValueError):
            compare({"a.Notebook": "a" * 64}, {"A.Notebook": "a" * 64}, ["a.Notebook"])
        self.assertEqual(compare({"a.Notebook": "a" * 64}, {"a.Notebook": "a" * 64}, ["a.Notebook"])["status"], "matched-unverified")
