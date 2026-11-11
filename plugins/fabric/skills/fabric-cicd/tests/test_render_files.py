import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    spec = importlib.util.spec_from_file_location("render", SCRIPTS / "render_files.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
finally:
    sys.path.remove(str(SCRIPTS))


class RenderFilesTests(unittest.TestCase):
    def test_plan_is_read_only_and_apply_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "unrelated.txt").write_text("keep", encoding="utf-8")
            desired = {"cicd/example.yml": b"value: example\n"}
            before = sorted(p.relative_to(root) for p in root.rglob("*"))
            review = module.plan(root, desired)
            self.assertEqual(before, sorted(p.relative_to(root) for p in root.rglob("*")))
            self.assertEqual(review[0]["action"], "create")
            self.assertIn("+value: example", review[0]["diff"])
            self.assertEqual(module.apply(root, desired, review, set()), ["cicd/example.yml"])
            second = module.plan(root, desired)
            self.assertEqual(second[0]["action"], "unchanged")
            self.assertEqual(module.apply(root, desired, second, set()), [])
            self.assertEqual((root / "unrelated.txt").read_text(), "keep")

    def test_replacement_requires_approval_and_stale_plan_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "existing.yml"
            path.write_bytes(b"before\n")
            desired = {"existing.yml": b"after\n"}
            review = module.plan(root, desired)
            with self.assertRaises(ValueError):
                module.apply(root, desired, review, set())
            path.write_bytes(b"changed\n")
            with self.assertRaises(ValueError):
                module.apply(root, desired, review, {"existing.yml"})
            self.assertEqual(path.read_bytes(), b"changed\n")
            review = module.plan(root, desired)
            self.assertEqual(module.apply(root, desired, review, {"existing.yml"}), ["existing.yml"])

    def test_unsafe_paths_and_secrets_fail_before_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for desired in ({"../outside": b"x"}, {"A": b"x", "a": b"y"}, {"config.yml": b'password: "synthetic-secret"'}):
                with self.subTest(desired=desired), self.assertRaises(ValueError):
                    module.plan(root, desired)
            self.assertEqual(list(root.iterdir()), [])

    def test_symlink_output_parent_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            link = root / "linked"
            try:
                link.symlink_to(Path(outside), target_is_directory=True)
            except OSError:
                self.skipTest("Directory symlink creation is unavailable")
            with self.assertRaises(ValueError):
                module.plan(root, {"linked/output.yml": b"safe: true\n"})
            self.assertEqual(list(Path(outside).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
