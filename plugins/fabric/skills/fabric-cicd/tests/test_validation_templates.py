import importlib.util
import unittest
from pathlib import Path

SKILL = Path(__file__).parents[1]
HAVE_YAML = importlib.util.find_spec("yaml") is not None


@unittest.skipUnless(HAVE_YAML, "PyYAML is required to validate Azure Pipelines examples")
class ValidationTemplateTests(unittest.TestCase):
    def test_path_scoped_policy_pipeline_has_no_protected_resources(self):
        import yaml
        templates = SKILL / "assets" / "templates"
        pipeline = yaml.safe_load((templates / "fabric-validation.yml").read_text(encoding="utf-8"))
        steps = yaml.safe_load((templates / "validation-steps.yml").read_text(encoding="utf-8"))
        self.assertEqual(pipeline["trigger"], "none")
        self.assertEqual(pipeline["pr"], "none")
        self.assertNotIn("variables", pipeline)
        self.assertNotIn("resources", pipeline)
        self.assertEqual(pipeline["steps"][0]["template"], "validation-steps.yml")
        self.assertEqual(steps["steps"][0], {"checkout": "self", "persistCredentials": False})
        self.assertEqual([step.get("task") for step in steps["steps"] if "task" in step], ["UsePythonVersion@0"])
        scripts = [step["script"] for step in steps["steps"] if "script" in step]
        self.assertEqual(len(scripts), 1)
        self.assertIn("validate_source_tree.py", scripts[0])
        self.assertTrue((SKILL / "scripts" / "validate_source_tree.py").is_file())
        self.assertTrue(all("env" not in step for step in steps["steps"]))

    def test_powerbi_validation_is_separate_and_credential_free(self):
        import yaml
        pipeline = yaml.safe_load((SKILL / "assets" / "templates" / "powerbi-validation.yml").read_text(encoding="utf-8"))
        self.assertEqual(pipeline["trigger"], "none")
        self.assertEqual(pipeline["pr"], "none")
        self.assertNotIn("variables", pipeline)
        self.assertNotIn("resources", pipeline)
        self.assertEqual(pipeline["steps"][0], {"checkout": "self", "persistCredentials": False})
        self.assertTrue(all("env" not in step for step in pipeline["steps"]))
        self.assertIn("cicd/pbi-assets.yml", pipeline["steps"][-1]["script"])

    def test_key_vault_example_requires_explicit_inputs_and_no_wildcard(self):
        import yaml
        path = SKILL / "assets" / "templates" / "key-vault-preflight.example.yml"
        example = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual({item["name"] for item in example["parameters"]}, {"serviceConnection", "vaultName", "secretName"})
        self.assertTrue(all("default" not in item for item in example["parameters"]))
        self.assertIn("^[A-Za-z0-9-]{1,127}$", example["steps"][0]["pwsh"])
        task = example["steps"][1]
        self.assertEqual(task["task"], "AzureKeyVault@2")
        self.assertEqual(task["inputs"]["SecretsFilter"], "${{ parameters.secretName }}")
        self.assertFalse(task["inputs"]["RunAsPreJob"])


if __name__ == "__main__":
    unittest.main()
