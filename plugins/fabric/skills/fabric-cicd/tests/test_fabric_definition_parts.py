import base64
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from fabric_definition_parts import compare


def part(path, value):
    return {"path": path, "payloadType": "InlineBase64", "payload": base64.b64encode(value).decode()}


class FabricDefinitionPartTests(unittest.TestCase):
    def test_exact_match_and_target_drift(self):
        response = {"definition": {"parts": [part("definition.json", b"{}"), part(".platform", b"meta")]}}
        expected = {"definition.json": b"{}", ".platform": b"meta"}
        result = compare(response, expected)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertFalse(result["deployment_authorized"])
        response["definition"]["parts"][1]["payload"] = response["definition"]["parts"][1]["payload"].rstrip("=")
        self.assertEqual(compare(response, expected)["status"], "matched-unverified")
        self.assertEqual(compare(response, dict(expected, **{"definition.json": b"changed"}))["status"], "mismatch")
        self.assertEqual(compare(response, {"definition.json": b"{}"})["status"], "mismatch")

    def test_unsafe_duplicate_and_unreadable_parts_are_unknown(self):
        for parts in ([part("../definition.json", b"{}")], [part("a", b"1"), part("A", b"2")], [{"path": "a", "payloadType": "InlineBase64", "payload": "not-base64"}], [{"path": "a", "payloadType": "External", "payload": ""}]):
            with self.subTest(parts=parts):
                self.assertEqual(compare({"definition": {"parts": parts}}, {"a": b"1"})["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
