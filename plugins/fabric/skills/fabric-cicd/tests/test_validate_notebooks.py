import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("notebooks", Path(__file__).parents[1] / "scripts" / "validate_notebooks.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class NotebookTests(unittest.TestCase):
    def test_python_cells_and_run_magic_are_checked(self):
        source = '# CELL ********************\n%run "Common"\n# CELL ********************\nx = 1\n'
        self.assertEqual(module.validate_source(source), {"errors": [], "unverified_cells": []})
        self.assertTrue(module.validate_source("# CELL ********************\nx = (\n")["errors"])
        self.assertTrue(module.validate_source("# CELL ********************\n%run unquoted\n")["errors"])
        self.assertTrue(module.validate_source("# CELL ********************\n!echo secret\n")["errors"])

    def test_sql_cell_is_reported_unverified_not_accepted_as_python(self):
        result = module.validate_source("# CELL ********************\n%%sql\nSELECT * FROM t\n")
        self.assertFalse(result["errors"])
        self.assertEqual(len(result["unverified_cells"]), 1)


if __name__ == "__main__":
    unittest.main()
