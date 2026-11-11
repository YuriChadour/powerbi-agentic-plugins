import hashlib
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from release_artifact import RESERVED, package
from validate_snapshot import inspect
from snapshot_fixture import make_snapshot


class SnapshotValidationTests(unittest.TestCase):
    def test_integrity_alone_does_not_allow_extra_or_incomplete_scope(self):
        revision = "a" * 40
        data = make_snapshot(revision)
        self.assertEqual(inspect(data, hashlib.sha256(data).hexdigest())["scope_validation"], "passed")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = {name: archive.read(name) for name in archive.namelist() if name not in RESERVED}
        lock = Path(__file__).parents[1] / "assets" / "templates" / "requirements-fabric-cicd.python311-windows.reference.lock"
        files["cicd/requirements-fabric-cicd.lock"] = lock.read_bytes()
        hashed = package(files, revision)
        self.assertEqual(inspect(hashed, hashlib.sha256(hashed).hexdigest())["scope_validation"], "passed")
        files["fabric/Example.Lakehouse/lakehouse.metadata.json"] = b'{"properties":{},"properties":{}}'
        ambiguous = package(files, revision)
        with self.assertRaises(ValueError):
            inspect(ambiguous, hashlib.sha256(ambiguous).hexdigest())
        files["fabric/Example.Lakehouse/lakehouse.metadata.json"] = b"{}"
        files["fabric/Example.Lakehouse/Files/row.json"] = b"{}"
        unsafe = package(files, revision)
        with self.assertRaises(ValueError):
            inspect(unsafe, hashlib.sha256(unsafe).hexdigest())
        del files["fabric/Example.Lakehouse/Files/row.json"]
        files["unmanaged.txt"] = b"unselected"
        unsafe = package(files, revision)
        with self.assertRaises(ValueError):
            inspect(unsafe, hashlib.sha256(unsafe).hexdigest())
        del files["unmanaged.txt"]
        files["cicd/requirements-fabric-cicd.lock"] = b"example>=1\n"
        unsafe = package(files, revision)
        with self.assertRaises(ValueError):
            inspect(unsafe, hashlib.sha256(unsafe).hexdigest())
        files["cicd/requirements-fabric-cicd.lock"] = b"example==1.0\n"
        files["cicd/source-managed-items.yml"] = files["cicd/managed-items.yml"]
        files["cicd/source-selection.json"] = b'{"version":1,"source_manifest_sha256":"' + b"0" * 64 + b'"}'
        unsafe = package(files, revision)
        with self.assertRaises(ValueError):
            inspect(unsafe, hashlib.sha256(unsafe).hexdigest())
        source_manifest = files["cicd/source-managed-items.yml"]
        files["cicd/source-selection.json"] = json.dumps({"version": 1, "source_manifest_sha256": hashlib.sha256(source_manifest).hexdigest()}).encode()
        forged = json.loads(files["cicd/managed-items.yml"])
        forged["protected_resources"]["test"]["environment"] = "different-environment"
        files["cicd/managed-items.yml"] = json.dumps(forged).encode()
        unsafe = package(files, revision)
        with self.assertRaises(ValueError):
            inspect(unsafe, hashlib.sha256(unsafe).hexdigest())
