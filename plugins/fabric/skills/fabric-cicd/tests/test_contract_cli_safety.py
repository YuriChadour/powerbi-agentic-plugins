import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).parents[1] / "scripts"


class ContractCliSafetyTests(unittest.TestCase):
    def test_standalone_contract_validators_reject_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "contract.json"
            source.write_text('{"approved": false, "approved": true}', encoding="utf-8")
            for script, extra in (("validate_target_contract.py", []),
                                  ("validate_pbi_mapping.py", []),
                                  ("validate_managed_items.py", ["--repo", tmp])):
                with self.subTest(script=script):
                    run = subprocess.run([sys.executable, str(SCRIPTS / script), str(source), *extra],
                                         capture_output=True, text=True, timeout=30)
                    self.assertNotEqual(run.returncode, 0)
                    self.assertNotIn("Traceback", run.stderr)

    def test_ambiguous_or_nonfinite_contract_is_rejected_before_inspection(self):
        commands = (
            ("write_guard.py", []),
            ("protected_identity.py", []),
            ("key_vault_preflight.py", ["--vault", "example-vault", "--secret-name", "example"]),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.json"
            managed = root / "managed.json"
            for content, bad_path in ((content, path) for content in ('{"target": {}, "target": {}}', '{"value": NaN}') for path in (target, managed)):
                target.write_text("{}", encoding="utf-8")
                managed.write_text("{}", encoding="utf-8")
                bad_path.write_text(content, encoding="utf-8")
                for script, extra in commands:
                    with self.subTest(content=content, script=script):
                        run = subprocess.run(
                            [sys.executable, str(SCRIPTS / script), "--contract", str(target),
                             "--managed-contract", str(managed), "--workspace-id",
                             "00000000-0000-4000-8000-000000000001", *extra],
                            capture_output=True, text=True, timeout=30,
                        )
                        self.assertNotEqual(run.returncode, 0)
                        self.assertNotIn("Traceback", run.stderr)
                        self.assertNotIn(content, run.stderr)


if __name__ == "__main__":
    unittest.main()
