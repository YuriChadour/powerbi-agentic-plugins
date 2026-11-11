import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("deps", Path(__file__).parents[1] / "scripts" / "validate_dependencies.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class DependencyTests(unittest.TestCase):
    def test_valid_separate_domains(self):
        nodes = [{"name": "fabric-release", "domain": "fabric"}, {"name": "report", "domain": "power-bi", "depends_on": ["fabric-release"]}]
        self.assertEqual(module.validate_graph(nodes), [])

    def test_unknown_and_cycle_fail(self):
        self.assertTrue(module.validate_graph([{"name": "report", "domain": "power-bi", "depends_on": ["missing"]}]))
        self.assertTrue(module.validate_graph([{"name": "a", "domain": "power-bi", "depends_on": ["b"]}, {"name": "b", "domain": "power-bi", "depends_on": ["a"]}]))

    def test_credentials_are_rejected(self):
        self.assertTrue(module.validate_graph([{"name": "x", "domain": "fabric", "credentials": "not-allowed"}]))

    def test_bad_dependency_values_are_not_echoed(self):
        result = module.validate_graph([{"name": "secret-marker", "domain": "power-bi", "depends_on": ["secret-dependency"]}])
        self.assertTrue(result)
        self.assertNotIn("secret-", " ".join(result))

if __name__ == "__main__":
    unittest.main()

class CrossDomainTests(unittest.TestCase):
    def test_cli_rejects_duplicate_dependency_fields(self):
        import json
        import subprocess
        import sys
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            mapping = Path(tmp) / "mapping.json"
            graph = Path(tmp) / "graph.json"
            mapping.write_text(json.dumps({"approved": True, "mappings": [{"name": "r", "source": "pbi/report.pbip", "workspace_id": "11111111-1111-4111-8111-111111111111", "fabric_prerequisites": ["f"]}]}), encoding="utf-8")
            graph.write_text('[{"name":"f","domain":"fabric"},{"name":"r","domain":"power-bi","depends_on":["f"],"depends_on":[]}]', encoding="utf-8")
            result = subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts" / "validate_dependencies.py"), str(mapping), str(graph)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)

    def test_mapping_prerequisite_must_be_fabric(self):
        import sys
        scripts = str(Path(__file__).parents[1] / "scripts")
        sys.path.insert(0, scripts)
        try:
            mapping = {"approved": True, "mappings": [{"name": "r", "source": "pbi/report.pbip", "workspace_id": "11111111-1111-4111-8111-111111111111", "fabric_prerequisites": ["f"]}]}
            valid = [{"name": "f", "domain": "fabric"}, {"name": "r", "domain": "power-bi", "depends_on": ["f"]}]
            self.assertEqual(module.validate_cross_domain(mapping, valid), [])
            self.assertTrue(module.validate_cross_domain(mapping, [{"name": "f", "domain": "fabric"}, {"name": "r", "domain": "power-bi"}]))
            self.assertTrue(module.validate_cross_domain(mapping, [{"name": "f", "domain": "power-bi"}, {"name": "r", "domain": "power-bi", "depends_on": ["f"]}]))
            self.assertTrue(module.validate_cross_domain(mapping, [{"name": "f", "domain": "fabric", "depends_on": ["r"]}, {"name": "r", "domain": "power-bi", "depends_on": ["f"]}]))
        finally:
            sys.path.remove(scripts)
