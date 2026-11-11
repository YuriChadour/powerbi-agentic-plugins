import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("guard", Path(__file__).parents[1] / "scripts" / "target_guard.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TargetGuardTests(unittest.TestCase):
    def test_target_identity_and_aliases(self):
        values = {name: f"00000000-0000-4000-8000-00000000000{i}" for i, name in enumerate(("dev", "test", "prod"), 1)}
        other = "00000000-0000-4000-8000-000000000004"
        self.assertEqual(module.validate_target("test", values["test"], values), [])
        self.assertEqual(module.validate_target("prod", values["prod"], values), [])
        self.assertEqual(module.validate_target("rehearsal", other, values), [])
        self.assertTrue(module.validate_target("rehearsal", values["prod"], values))
        self.assertTrue(module.validate_target("prod", values["test"], values))
        self.assertTrue(module.validate_target("test", values["dev"], values))
        self.assertTrue(module.validate_target("test", "unknown", values))
        self.assertTrue(module.validate_target("test", values["test"], dict(values, prod=values["test"])))


if __name__ == "__main__":
    unittest.main()
