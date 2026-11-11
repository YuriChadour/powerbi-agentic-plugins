import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from validate_powerbi import inspect


class PowerBiSourceTests(unittest.TestCase):
    def test_only_approved_mapping_is_checked_and_never_authorizes_deployment(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            folder = repo / "pbi" / "Example.Report"
            folder.mkdir(parents=True)
            (folder / "definition.pbir").write_text('{}', encoding="utf-8")
            mapping = {"approved": True, "mappings": [{"name": "example", "source": "pbi/Example.Report", "workspace_id": "12345678-1234-1234-1234-123456789abc"}]}
            result = inspect(repo, mapping)
            self.assertEqual(result["status"], "checked-unverified")
            self.assertFalse(result["deployment_authorized"])
            mapping_file = repo / "mapping.json"
            mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
            command = [sys.executable, str(Path(__file__).parents[1] / "scripts" / "lifecycle.py"), "validate-pbi", "--repo", str(repo), "--pbi-mapping", str(mapping_file)]
            outcome = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(outcome.returncode, 0, outcome.stderr)
            self.assertEqual(json.loads(outcome.stdout), result)
            plan_command = [sys.executable, str(Path(__file__).parents[1] / "scripts" / "lifecycle.py"), "pbi-plan", "--repo", str(repo), "--pbi-mapping", str(mapping_file)]
            before = {path.relative_to(repo): path.read_bytes() for path in repo.rglob("*") if path.is_file()}
            independent = subprocess.run(plan_command, capture_output=True, text=True)
            self.assertEqual(independent.returncode, 0, independent.stderr)
            self.assertEqual(json.loads(independent.stdout)["fabric_release_verified"], "not-declared")
            self.assertEqual(before, {path.relative_to(repo): path.read_bytes() for path in repo.rglob("*") if path.is_file()})
            mapping["mappings"][0]["fabric_prerequisites"] = ["fabric-release"]
            mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
            self.assertNotEqual(subprocess.run(plan_command, capture_output=True).returncode, 0)
            graph_file = repo / "graph.json"
            graph_file.write_text(json.dumps([{"name": "fabric-release", "domain": "fabric"}, {"name": "example", "domain": "power-bi", "depends_on": ["fabric-release"]}]), encoding="utf-8")
            mixed = subprocess.run([*plan_command, "--release-graph", str(graph_file)], capture_output=True, text=True)
            self.assertEqual(mixed.returncode, 0, mixed.stderr)
            self.assertIs(json.loads(mixed.stdout)["fabric_release_verified"], False)
            mapping["mappings"][0].pop("fabric_prerequisites")
            mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
            graph_only = subprocess.run([*plan_command, "--release-graph", str(graph_file)], capture_output=True, text=True)
            self.assertEqual(graph_only.returncode, 0, graph_only.stderr)
            self.assertIs(json.loads(graph_only.stdout)["fabric_release_verified"], False)
            mapping["approved"] = False
            self.assertEqual(inspect(repo, mapping)["status"], "invalid")
            mapping["approved"] = True
            mapping["mappings"][0]["source"] = "."
            self.assertEqual(inspect(repo, mapping)["status"], "invalid")
            mapping["mappings"][0]["source"] = "pbi/Example.Report"
            metadata = folder / ".platform"
            metadata.write_text('{invalid', encoding="utf-8")
            self.assertEqual(inspect(repo, mapping)["status"], "invalid")
            metadata.unlink()
            (folder / "definition.pbir").write_text('{invalid', encoding="utf-8")
            self.assertEqual(inspect(repo, mapping)["status"], "invalid")
            (folder / "definition.pbir").write_text('{"password":"never-print-this"}', encoding="utf-8")
            failure = inspect(repo, mapping)
            self.assertEqual(failure["status"], "invalid")
            self.assertNotIn("never-print-this", json.dumps(failure))

    def test_missing_mapping_source_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            mapping = {"approved": True, "mappings": [{"name": "example", "source": "pbi/missing", "workspace_id": "12345678-1234-1234-1234-123456789abc"}]}
            self.assertEqual(inspect(Path(tmp), mapping)["status"], "invalid")

    def test_rejects_symlinked_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo, outside = base / "repo", base / "outside"
            repo.mkdir()
            outside.mkdir()
            (outside / "definition.pbir").write_text("{}", encoding="utf-8")
            try:
                (repo / "pbi").symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("Creating symbolic links is unavailable on this machine")
            mapping = {"approved": True, "mappings": [{"name": "example", "source": "pbi", "workspace_id": "12345678-1234-1234-1234-123456789abc"}]}
            self.assertEqual(inspect(repo, mapping)["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
