"""Small valid declared Fabric snapshot for promotion and rollback tests."""
import json
from test_managed_items import valid_contract
from release_artifact import package


def make_snapshot(revision):
    contract = valid_contract()
    contract["managed_items"][0]["path"] = "Example.Lakehouse"
    contract["managed_items"][1]["path"] = "Example.Notebook"
    contract["managed_items"][1]["dependencies"] = ["Example.Lakehouse"]
    files = {"cicd/managed-items.yml": json.dumps(contract).encode(), "cicd/requirements-fabric-cicd.lock": b"example==1.0\n", "fabric/Example.Lakehouse/lakehouse.metadata.json": b"{}", "fabric/Example.Notebook/notebook-content.py": b"x = 1\n"}
    for item in contract["managed_items"]:
        path = "fabric/" + item["path"] + "/.platform"
        files[path] = json.dumps({"metadata": {"type": item["type"], "displayName": item["path"].rsplit(".", 1)[0]}, "config": {"logicalId": item["logical_id"]}}).encode()
    return package(files, revision)
