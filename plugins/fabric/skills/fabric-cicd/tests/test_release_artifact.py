import importlib.util
import io
import unittest
import warnings
import zipfile
import hashlib
import tempfile
import sys
import json
from unittest.mock import patch
from pathlib import Path

scripts = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(scripts))
try:
    spec = importlib.util.spec_from_file_location("artifact", scripts / "release_artifact.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
finally:
    sys.path.remove(str(scripts))


class ReleaseArtifactTests(unittest.TestCase):
    def test_duplicate_hash_manifest_key_is_rejected(self):
        data = module.package({"fabric/example.json": b"{}"}, "a" * 40)
        with zipfile.ZipFile(io.BytesIO(data)) as source:
            contents = {name: source.read(name) for name in source.namelist()}
        hashes = json.loads(contents["content-hashes.json"])
        key = next(iter(hashes))
        duplicate = (json.dumps({key: hashes[key]})[:-1] + "," + contents["content-hashes.json"].decode()[1:]).encode()
        contents["content-hashes.json"] = duplicate
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for name, content in contents.items():
                archive.writestr(name, content)
        with self.assertRaises(ValueError):
            module.verify(output.getvalue())

    def test_cli_requires_digest_and_never_authorizes_deployment(self):
        with tempfile.TemporaryDirectory() as temp:
            artifact = Path(temp) / "artifact.zip"
            data = module.package({"fabric/example.json": b"{}"}, "a" * 40)
            artifact.write_bytes(data)
            argv = ["artifact", "verify", "--artifact", str(artifact), "--digest", hashlib.sha256(data).hexdigest()]
            with patch.object(sys, "argv", argv), patch("sys.stdout", new_callable=io.StringIO) as output:
                self.assertEqual(module.main(), 0)
                self.assertFalse(json.loads(output.getvalue())["deployment_authorized"])

    def test_extract_requires_trusted_digest_and_new_directory(self):
        data = module.package({"fabric/example.json": b"{}"}, "a" * 40)
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "artifact"
            with self.assertRaises(ValueError):
                module.extract_verified(data, None, target)
            with self.assertRaises(ValueError):
                module.extract_verified(data, "0" * 64, target)
            self.assertFalse(target.exists())
            result = module.extract_verified(data, digest, target)
            self.assertEqual(result["status"], "integrity-verified")
            self.assertFalse(result["deployment_authorized"])
            self.assertEqual((target / "fabric" / "example.json").read_bytes(), b"{}")
            with self.assertRaises(ValueError):
                module.extract_verified(data, digest, target)
            self.assertEqual((target / "fabric" / "example.json").read_bytes(), b"{}")
    def test_deterministic_hashes_and_revision(self):
        revision = "a" * 40
        first = module.package({"fabric/b.txt": b"b", "fabric/a.txt": b"a"}, revision)
        second = module.package({"fabric/a.txt": b"a", "fabric/b.txt": b"b"}, revision)
        self.assertEqual(first, second)
        self.assertEqual(module.verify(first)["source_revision"], revision)
        self.assertEqual(len(module.verify(first)["artifact_sha256"]), 64)
        self.assertFalse(module.verify(first)["trusted_digest_compared"])
        self.assertTrue(module.verify(first, module.verify(first)["artifact_sha256"])["trusted_digest_compared"])
        with self.assertRaises(ValueError):
            module.verify(first, "0" * 64)

    def test_rejects_paths_and_tampered_content(self):
        for name in ("../outside", "/outside", "C:/outside", "folder/../outside", "folder\\outside", "content-hashes.json", "folder/NUL.txt", "folder/file:stream", "folder/file.", "folder/line\nbreak"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                module.package({name: b"content"}, "a" * 40)
        with self.assertRaises(ValueError):
            module.package({"folder/a": b"a", "folder/A": b"b"}, "a" * 40)
        data = module.package({"fabric/file": b"original"}, "a" * 40)
        source = zipfile.ZipFile(io.BytesIO(data))
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as target:
            for name in source.namelist():
                target.writestr(name, b"modified" if name == "fabric/file" else source.read(name))
        with self.assertRaises(ValueError):
            module.verify(output.getvalue())

    def test_rejects_duplicate_and_zip_slip_members(self):
        for bad_name in ("../bad", "C:/bad"):
            with self.subTest(name=bad_name):
                out = io.BytesIO()
                with zipfile.ZipFile(out, "w") as archive:
                    archive.writestr(bad_name, b"x")
                    archive.writestr("content-hashes.json", b"{}")
                    archive.writestr("release-metadata.json", b"{}")
                with self.assertRaises(ValueError):
                    module.verify(out.getvalue())
        out = io.BytesIO()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(out, "w") as archive:
                archive.writestr("file", b"a")
                archive.writestr("file", b"b")
                archive.writestr("content-hashes.json", b"{}")
                archive.writestr("release-metadata.json", b"{}")
        with self.assertRaises(ValueError):
            module.verify(out.getvalue())

    def test_rejects_file_directory_collision_before_extraction(self):
        with self.assertRaises(ValueError):
            module.package({"item": b"x", "item/definition.json": b"{}"}, "a" * 40)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as output:
            for name in ("item", "item/definition.json", "release-metadata.json", "content-hashes.json"):
                output.writestr(name, b"{}")
        data = archive.getvalue()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "out"
            with self.assertRaises(ValueError):
                module.extract_verified(data, hashlib.sha256(data).hexdigest(), output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
