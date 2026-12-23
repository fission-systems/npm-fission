"""Tests for make_packages.py, on small stand-ins for the release archives."""

import hashlib
import io
import json
import os
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

import make_packages

SIDE_FILES = ("LICENSE", "NOTICE", "THIRD_PARTY.md", "README.md", "resources.lock")


def members(triple: str, exe: str) -> dict[str, bytes]:
    top = f"fission-{triple}"
    files = {f"{top}/{name}": name.encode() for name in SIDE_FILES}
    files[f"{top}/bin/{exe}"] = f"binary for {triple}".encode()
    files[f"{top}/bin/fission-install-resources"] = b"#!/bin/sh\n"
    return files


def write_assets(directory: Path) -> None:
    sums = []
    for platform in make_packages.PLATFORMS:
        path = directory / platform.archive
        files = members(platform.triple, platform.exe)
        if platform.archive.endswith(".zip"):
            with zipfile.ZipFile(path, "w") as z:
                for name, data in files.items():
                    z.writestr(name, data)
        else:
            with tarfile.open(path, "w:gz") as t:
                for name, data in files.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mode = 0o755 if "/bin/" in name else 0o644
                    t.addfile(info, io.BytesIO(data))
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    (directory / "SHA256SUMS").write_text("".join(sums))


class MakePackagesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.assets = Path(tmp.name) / "assets"
        self.out = Path(tmp.name) / "out"
        self.assets.mkdir()
        write_assets(self.assets)

    def manifest(self, directory: Path) -> dict:
        return json.loads((directory / "package.json").read_text())

    def test_platform_packages_come_before_the_package_that_needs_them(self):
        built = make_packages.build("v1.2.0", self.assets, self.out)
        self.assertEqual(
            [self.manifest(d)["name"] for d in built],
            [
                "@fission-systems/cli-darwin-arm64",
                "@fission-systems/cli-darwin-x64",
                "@fission-systems/cli-linux-arm64",
                "@fission-systems/cli-linux-x64",
                "@fission-systems/cli-win32-x64",
                "@fission-systems/cli",
            ],
        )

    def test_platform_package_is_limited_to_its_platform(self):
        built = make_packages.build("v1.2.0", self.assets, self.out)
        by_name = {self.manifest(d)["name"]: self.manifest(d) for d in built}
        linux = by_name["@fission-systems/cli-linux-arm64"]
        self.assertEqual((linux["os"], linux["cpu"], linux["libc"]), (["linux"], ["arm64"], ["glibc"]))
        windows = by_name["@fission-systems/cli-win32-x64"]
        self.assertEqual((windows["os"], windows["cpu"]), (["win32"], ["x64"]))
        self.assertNotIn("libc", windows)
        for manifest in by_name.values():
            self.assertEqual(manifest["version"], "1.2.0")
            self.assertEqual(manifest["license"], "Apache-2.0")
            self.assertEqual(manifest["repository"]["url"], "git+https://github.com/fission-systems/npm-fission.git")

    def test_platform_package_carries_the_binary_and_the_licenses(self):
        built = make_packages.build("v1.2.0", self.assets, self.out)
        mac = built[0]
        binary = mac / "bin" / "fission_cli"
        self.assertEqual(binary.read_bytes(), b"binary for aarch64-apple-darwin")
        if os.name != "nt":
            self.assertTrue(os.access(binary, os.X_OK))
        for name in ("LICENSE", "NOTICE", "THIRD_PARTY.md", "README.md"):
            self.assertTrue((mac / name).is_file(), name)
        # Only fission-install-resources reads it, and npm does not ship that.
        self.assertFalse((mac / "resources.lock").exists())
        self.assertEqual((built[4] / "bin" / "fission_cli.exe").read_bytes(), b"binary for x86_64-pc-windows-msvc")

    def test_main_package_pins_every_platform_package_to_this_version(self):
        main = make_packages.build("v1.2.0", self.assets, self.out)[-1]
        manifest = self.manifest(main)
        self.assertEqual(
            manifest["optionalDependencies"],
            {f"@fission-systems/cli-{p.key}": "1.2.0" for p in make_packages.PLATFORMS},
        )
        self.assertEqual(manifest["bin"], {"fission_cli": "bin/fission_cli.js"})
        self.assertEqual(manifest["mcpName"], "io.github.fission-systems/fission")
        for path in ("bin/fission_cli.js", "lib/launcher.js", "README.md", "LICENSE"):
            self.assertTrue((main / path).is_file(), path)

    def test_an_archive_that_does_not_match_sha256sums_is_refused(self):
        with open(self.assets / make_packages.PLATFORMS[2].archive, "ab") as f:
            f.write(b"tampered")
        with self.assertRaisesRegex(make_packages.BuildError, "does not match SHA256SUMS"):
            make_packages.build("v1.2.0", self.assets, self.out)

    def test_only_a_final_release_tag_is_packaged(self):
        for tag in ("1.2.0", "v1.2", "v1.2.0-rc.1", "main"):
            with self.subTest(tag=tag), self.assertRaisesRegex(make_packages.BuildError, "release tag"):
                make_packages.build(tag, self.assets, self.out)

    def test_an_output_directory_with_content_is_refused(self):
        self.out.mkdir()
        (self.out / "stale").write_text("x")
        with self.assertRaisesRegex(make_packages.BuildError, "not empty"):
            make_packages.build("v1.2.0", self.assets, self.out)


if __name__ == "__main__":
    unittest.main()
