import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("scan", Path(__file__).parents[1] / "scripts" / "scan_sources.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ScanSourcesTests(unittest.TestCase):
    def test_credentials_and_data_are_rejected_without_echo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker = "synthetic-secret-value-for-scanner"
            (root / "source.txt").write_text("client_secret=" + marker, encoding="utf-8")
            result = module.scan(root, ["source.txt"])
            self.assertTrue(result)
            self.assertNotIn(marker, " ".join(result))
            (root / "rows.csv").write_text("x", encoding="utf-8")
            self.assertTrue(module.scan(root, ["rows.csv"]))
            self.assertTrue(module.scan(root, ["../outside"]))
            pointer = root / "pointer.txt"
            for newline in (b"\n", b"\r\n"):
                pointer.write_bytes(b"version https://git-lfs.github.com/spec/v1" + newline + b"oid sha256:example")
                self.assertTrue(module.scan(root, ["pointer.txt"]))

    def test_references_are_allowed(self):
        self.assertFalse(module.contains_secret("client_secret=$(PROTECTED_SECRET)\nSecretsFilter: approved-name"))
        self.assertFalse(module.contains_secret("client_secret=os.environ.get('PROTECTED_SECRET')"))
        self.assertTrue(module.contains_secret("-----BEGIN PRIVATE KEY-----"))
        self.assertTrue(module.contains_secret('  "client_secret": "synthetic-secret-value"'))
        self.assertTrue(module.contains_secret('{"name":"x","client_secret":"synthetic-secret-value"}'))
        self.assertTrue(module.contains_secret('password="abc"'))
        self.assertTrue(module.contains_secret('https://user:password@example.invalid/path'))
        self.assertTrue(module.contains_secret('https://example.invalid/path?sig=synthetic'))
        self.assertTrue(module.contains_secret('Server=example;User ID=operator;Password=synthetic'))
        self.assertTrue(module.contains_secret('Server=example;Pwd=synthetic'))
        self.assertTrue(module.contains_secret('DefaultEndpointsProtocol=https;AccountName=example;AccountKey=synthetic'))
        self.assertTrue(module.contains_secret('Endpoint=example;SharedAccessSignature=synthetic'))
        self.assertFalse(module.contains_secret('AccountKey=$(PROTECTED_ACCOUNT_KEY)'))


if __name__ == "__main__":
    unittest.main()
