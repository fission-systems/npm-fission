"""Tests for publish.py, with the registry and npm replaced by functions."""

import json
import os
import tempfile
import unittest
from pathlib import Path

import publish


class PublishTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.packages = Path(tmp.name)
        names = ["cli-darwin-arm64", "cli-win32-x64", "cli"]
        for name in names:
            d = self.packages / name
            d.mkdir()
            (d / "package.json").write_text(json.dumps({"name": f"@fission-systems/{name}", "version": "1.2.0"}))
        self.calls = []

    def run_publish(self, published: set[str], **kwargs):
        return publish.publish(
            self.packages,
            is_published=lambda name, version: name in published,
            npm_publish=lambda directory, args: self.calls.append((directory.name, args)),
            **kwargs,
        )

    def test_publishes_the_wrapper_after_the_platform_packages(self):
        self.run_publish(set())
        self.assertEqual([name for name, _ in self.calls], ["cli-darwin-arm64", "cli-win32-x64", "cli"])
        self.assertEqual(self.calls[0][1], ["--access", "public"])

    def test_skips_versions_the_registry_already_has(self):
        done = self.run_publish({"@fission-systems/cli-darwin-arm64"})
        self.assertEqual([name for name, _ in self.calls], ["cli-win32-x64", "cli"])
        self.assertEqual(done, ["@fission-systems/cli-win32-x64@1.2.0", "@fission-systems/cli@1.2.0"])

    def test_a_dry_run_asks_npm_for_a_dry_run(self):
        self.run_publish(set(), dry_run=True)
        self.assertIn("--dry-run", self.calls[0][1])

    def test_a_failed_platform_package_stops_before_the_wrapper(self):
        def fail(directory, args):
            self.calls.append((directory.name, args))
            raise publish.PublishError("boom")

        with self.assertRaises(publish.PublishError):
            publish.publish(self.packages, is_published=lambda *_: False, npm_publish=fail)
        self.assertEqual([name for name, _ in self.calls], ["cli-darwin-arm64"])

    @unittest.skipIf(os.name == "nt", "Windows has no executable bit")
    def test_a_binary_that_lost_its_executable_bit_stops_everything(self):
        binary = self.packages / "cli-darwin-arm64" / "bin" / "fission_cli"
        binary.parent.mkdir()
        binary.write_bytes(b"elf")
        binary.chmod(0o644)
        with self.assertRaisesRegex(publish.PublishError, "not executable"):
            self.run_publish(set())
        self.assertEqual(self.calls, [])

    def test_a_registry_answer_other_than_found_or_missing_is_an_error(self):
        with self.assertRaisesRegex(publish.PublishError, "registry"):
            publish.interpret_status("@fission-systems/cli", 503)
        self.assertTrue(publish.interpret_status("@fission-systems/cli", 200))
        self.assertFalse(publish.interpret_status("@fission-systems/cli", 404))


if __name__ == "__main__":
    unittest.main()
