import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ultralauncher.auth import offline_account  # noqa: E402
from ultralauncher.mojang import artifact_path, rules_allow  # noqa: E402


class OfflineAccountTests(unittest.TestCase):
    def test_uuid_matches_java_offline_uuid(self):
        self.assertEqual(offline_account("Notch").uuid, "b50ad385-829d-3141-a216-7e7d7539ba7f")

    def test_rejects_bad_names(self):
        for bad in ("ab", "has space", "x" * 17, ""):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                offline_account(bad)


class RuleTests(unittest.TestCase):
    def test_no_rules_allows(self):
        self.assertTrue(rules_allow(None))

    def test_linux_allow(self):
        self.assertTrue(rules_allow([{"action": "allow", "os": {"name": "linux"}}]))

    def test_windows_only_is_denied_on_linux(self):
        self.assertFalse(rules_allow([{"action": "allow", "os": {"name": "windows"}}]))

    def test_feature_rule_denied_by_default(self):
        rules = [{"action": "allow", "features": {"is_demo_user": True}}]
        self.assertFalse(rules_allow(rules))

    def test_disallow_osx_keeps_linux(self):
        rules = [{"action": "allow"}, {"action": "disallow", "os": {"name": "osx"}}]
        self.assertTrue(rules_allow(rules))


class PathTests(unittest.TestCase):
    def test_artifact_path_with_classifier(self):
        self.assertEqual(
            artifact_path("org.lwjgl:lwjgl:3.3.1:natives-linux"),
            "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1-natives-linux.jar",
        )


if __name__ == "__main__":
    unittest.main()
