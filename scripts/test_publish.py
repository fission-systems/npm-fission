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

    def run_publish(self, published: set[str], scan_checks: int = 0, **kwargs):
        """The registry lists a new package only after `scan_checks` lookups,
        as npm does while it scans a new version."""
        hidden = {}

        def is_published(name, version):
            if hidden.get(name, 0) > 0:
                hidden[name] -= 1
                return False
            return name in published or name in hidden

        def npm_publish(directory, args):
            self.calls.append((directory.name, args))
            hidden[f"@fission-systems/{directory.name}"] = scan_checks

        self.now = 0.0
        self.sleeps = []

        def sleep(seconds):
            self.sleeps.append(seconds)
            self.now += seconds

        return publish.publish(
            self.packages,
            is_published=is_published,
            npm_publish=npm_publish,
            sleep=sleep,
            clock=lambda: self.now,
            **kwargs,
        )

    def test_publishes_the_wrapper_after_the_platform_packages(self):
        self.run_publish(set())
        self.assertEqual([name for name, _ in self.calls], ["cli-darwin-arm64", "cli-win32-x64", "cli"])
        self.assertEqual(self.calls[0][1], ["--access", "public"])

    def test_publishes_the_wrapper_only_once_the_platform_packages_are_listed(self):
        self.run_publish(set(), scan_checks=3)
        self.assertEqual([name for name, _ in self.calls], ["cli-darwin-arm64", "cli-win32-x64", "cli"])
        self.assertEqual(len(self.sleeps), 3)

    def test_gives_up_when_a_platform_package_is_never_listed(self):
        with self.assertRaisesRegex(publish.PublishError, "not listed.*cli-darwin-arm64"):
            self.run_publish(set(), scan_checks=10_000)
        self.assertEqual([name for name, _ in self.calls], ["cli-darwin-arm64", "cli-win32-x64"])
        self.assertLessEqual(self.now, publish.LISTING_TIMEOUT_S + publish.LISTING_INTERVAL_S)

    def test_a_dry_run_does_not_wait(self):
        self.run_publish(set(), scan_checks=10_000, dry_run=True)
        self.assertEqual(self.sleeps, [])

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
