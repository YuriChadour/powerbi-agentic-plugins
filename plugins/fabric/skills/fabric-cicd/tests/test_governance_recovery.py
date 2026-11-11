import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "governance_recovery.py"


class GovernanceRecoveryTests(unittest.TestCase):
    def test_declined_or_unavailable_returns_guide_without_repository_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            existing = root / "existing.txt"
            existing.write_text("preserve", encoding="utf-8")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            for reason in ("declined", "unavailable"):
                result = subprocess.run([sys.executable, str(SCRIPT.resolve()), "--reason", reason], cwd=root, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("protected", result.stdout)
                self.assertIn("Re-run", result.stdout)
                self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
