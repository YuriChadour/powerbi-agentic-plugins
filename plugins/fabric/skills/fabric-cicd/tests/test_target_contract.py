"""Target bootstrap input validation tests, no cloud access."""
import copy
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("target", Path(__file__).parents[1] / "scripts" / "validate_target_contract.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def valid():
    return {
        "version": 1,
        "source": {"repository": "example-repository", "source_root": "fabric", "branch": "DEV", "revision": "a" * 40},
        "target": {"class": "rehearsal", "workspace_name": "example", "capacity_id": "00000000-0000-4000-8000-000000000001", "lakehouse": {"name": "example"}},
        "managed_items": [{"path": "example.Notebook", "type": "Notebook", "dependencies": []}],
        "identities": [{"object_id": "00000000-0000-4000-8000-000000000002", "role": "Contributor"}],
        "deployment": {"organization": "org", "project": "project", "pipeline": "pipeline", "environment": "environment", "identity_reference": "connection", "write_guard": "ALLOW_FABRIC_UAT_WRITE"},
        "verification": {"runtime_selected": False},
        "evidence": {"location": "approved-location", "retention_days": 30},
        "timeout_seconds": 600,
    }


class TargetContractTests(unittest.TestCase):
    def test_valid_and_missing_capacity(self):
        self.assertEqual(module.validate(valid()), [])
        value = valid()
        del value["target"]["capacity_id"]
        self.assertTrue(module.validate(value))
        value["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000003"
        self.assertTrue(module.validate(value))
        del value["target"]["workspace_name"]
        self.assertEqual(module.validate(value), [])
        value = valid()
        value["target"]["workspace_id"] = None
        self.assertTrue(module.validate(value))

    def test_rejects_bad_source_guards_and_secret_fields(self):
        mutations = (
            lambda v: v["source"].update(revision="DEV"),
            lambda v: v["source"].update(source_root="../outside"),
            lambda v: v["deployment"].update(write_guard="ALLOW_FABRIC_PROD_WRITE"),
            lambda v: v["deployment"].update(client_secret="should-not-be-present"),
            lambda v: v["evidence"].update(retention_days=0),
            lambda v: v["verification"].update(runtime_selected="false"),
            lambda v: v["target"].update(**{"class": []}),
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                value = valid()
                mutation(value)
                self.assertTrue(module.validate(value))

    def test_dependencies_and_duplicate_principals(self):
        value = valid()
        value["managed_items"][0]["dependencies"] = ["missing"]
        self.assertTrue(module.validate(value))
        value = valid()
        value["managed_items"][0]["dependencies"] = ["example.Notebook"]
        self.assertTrue(module.validate(value))
        value = valid()
        value["identities"].append(copy.deepcopy(value["identities"][0]))
        self.assertTrue(module.validate(value))

    def test_optional_principal_type_is_validated(self):
        value = valid()
        value["identities"][0]["principal_type"] = "ServicePrincipal"
        self.assertEqual(module.validate(value), [])
        value["identities"][0]["principal_type"] = "Unknown"
        self.assertTrue(module.validate(value))

    def test_optional_approved_connections_are_validated(self):
        value = valid()
        value["connections"] = ["00000000-0000-4000-8000-000000000088"]
        self.assertEqual(module.validate(value), [])
        value["connections"].append(value["connections"][0])
        self.assertTrue(module.validate(value))

    def test_binding_mappings_require_explicit_approved_target_ids(self):
        value = valid()
        value["target"].pop("workspace_name")
        value["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000003"
        value["target"]["lakehouse"]["id"] = "00000000-0000-4000-8000-000000000004"
        value["connections"] = ["00000000-0000-4000-8000-000000000005"]
        value["binding_mappings"] = [
            {"kind": "workspace", "item_type": "Notebook", "item_path": "example.Notebook", "source_id": "00000000-0000-4000-8000-000000000010", "target_id": value["target"]["workspace_id"]},
            {"kind": "lakehouse", "item_type": "Notebook", "item_path": "example.Notebook", "source_id": "00000000-0000-4000-8000-000000000011", "target_id": value["target"]["lakehouse"]["id"]},
            {"kind": "connection", "item_type": "Notebook", "item_path": "example.Notebook", "source_id": "00000000-0000-4000-8000-000000000012", "target_id": value["connections"][0]},
        ]
        self.assertEqual(module.validate(value), [])
        wrong = copy.deepcopy(value)
        wrong["binding_mappings"][0]["target_id"] = value["connections"][0]
        self.assertTrue(module.validate(wrong))
        wrong = copy.deepcopy(value)
        wrong["binding_mappings"][2]["target_id"] = "00000000-0000-4000-8000-000000000099"
        self.assertTrue(module.validate(wrong))
        wrong = copy.deepcopy(value)
        wrong["connections"] = ["-" * 36]
        self.assertTrue(module.validate(wrong))
        wrong = copy.deepcopy(value)
        wrong["binding_mappings"].append(copy.deepcopy(wrong["binding_mappings"][0]))
        self.assertTrue(module.validate(wrong))
        wrong = copy.deepcopy(value)
        wrong["binding_mappings"][0]["expected_occurrences"] = 0
        self.assertTrue(module.validate(wrong))
        wrong = copy.deepcopy(value)
        wrong["managed_items"].append({"path": "Example.Notebook", "type": "Notebook", "dependencies": []})
        self.assertTrue(module.validate(wrong))
        wrong = copy.deepcopy(value)
        wrong["managed_items"][0]["path"] = "example*.Notebook"
        for mapping in wrong["binding_mappings"]:
            mapping["item_path"] = "example*.Notebook"
        self.assertTrue(module.validate(wrong))
        pipeline = copy.deepcopy(value)
        pipeline["managed_items"].append({"path": "example.DataPipeline", "type": "DataPipeline", "dependencies": []})
        pipeline["binding_mappings"].append({"kind": "workspace", "item_type": "DataPipeline", "item_path": "example.DataPipeline", "source_id": "00000000-0000-0000-0000-000000000000", "target_id": pipeline["target"]["workspace_id"]})
        self.assertEqual(module.validate(pipeline), [])
        pipeline["binding_mappings"][-1]["kind"] = "connection"
        self.assertTrue(module.validate(pipeline))


if __name__ == "__main__":
    unittest.main()
