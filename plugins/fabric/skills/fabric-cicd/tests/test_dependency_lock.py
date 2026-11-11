import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from dependency_lock import inspect


class DependencyLockTests(unittest.TestCase):
    def test_exact_and_hashed_locks(self):
        self.assertEqual(inspect(b"example==1.0\n")["all_hashed"], False)
        lock = ("example==1.0 \\\n    --hash=sha256:" + "a" * 64 + "\n").encode()
        self.assertTrue(inspect(lock)["all_hashed"])
        reference = Path(__file__).parents[1] / "assets" / "templates" / "requirements-fabric-cicd.python311-windows.reference.lock"
        self.assertTrue(inspect(reference.read_bytes())["all_hashed"])

    def test_rejects_unpinned_mixed_and_executable_inputs(self):
        for value in (b"example>=1\n", b"-r other.txt\n", b"example==1\nexample==2\n", b"example==1 \\\n", ("example==1 \\\n --hash=sha256:" + "a" * 64 + "\nother==2\n").encode()):
            with self.subTest(value=value), self.assertRaises(ValueError):
                inspect(value)


if __name__ == "__main__":
    unittest.main()
