#!/usr/bin/env python3
"""Turn one Fission release's archives into the npm packages.

    make_packages.py TAG ASSETS OUT

ASSETS holds the release's platform archives and its SHA256SUMS. Each archive
is checked against SHA256SUMS before anything is read from it, and only the
files named below are taken out. OUT must be empty; it receives one directory
per package. The printed order is the publishing order: platform packages
first, then @fission-systems/cli, which depends on them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE_TAG = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
SCOPE = "@fission-systems"
SIDE_FILES = ("LICENSE", "NOTICE", "THIRD_PARTY.md")


class BuildError(Exception):
    """The release cannot be packaged."""


@dataclass(frozen=True)
class Platform:
    # "<process.platform>-<process.arch>", as the launcher spells it.
    key: str
    triple: str
    suffix: str

    @property
    def os(self) -> str:
        return self.key.split("-")[0]

    @property
    def cpu(self) -> str:
        return self.key.split("-")[1]

    @property
    def archive(self) -> str:
        return f"fission-{self.triple}{self.suffix}"

    @property
    def exe(self) -> str:
        return "fission_cli.exe" if self.os == "win32" else "fission_cli"


PLATFORMS = (
    Platform("darwin-arm64", "aarch64-apple-darwin", ".tar.gz"),
    Platform("darwin-x64", "x86_64-apple-darwin", ".tar.gz"),
    Platform("linux-arm64", "aarch64-unknown-linux-gnu", ".tar.gz"),
    Platform("linux-x64", "x86_64-unknown-linux-gnu", ".tar.gz"),
    Platform("win32-x64", "x86_64-pc-windows-msvc", ".zip"),
)


def checksums(assets: Path) -> dict[str, str]:
    lines = (assets / "SHA256SUMS").read_text().splitlines()
    return {name.lstrip("*"): digest for digest, name in (line.split() for line in lines if line.strip())}


def verify(archive: Path, sums: dict[str, str]) -> None:
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if sums.get(archive.name) != digest:
        raise BuildError(f"{archive.name} does not match SHA256SUMS")


def extract(archive: Path, wanted: dict[str, Path]) -> None:
    """Copy the named members to their destinations; every one must be there."""
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for member, destination in wanted.items():
                try:
                    destination.write_bytes(z.read(member))
                except KeyError:
                    raise BuildError(f"{archive.name} has no {member}") from None
        return
    with tarfile.open(archive, "r:gz") as t:
        for member, destination in wanted.items():
            try:
                source = t.extractfile(member)
            except KeyError:
                source = None
            if source is None:
                raise BuildError(f"{archive.name} has no file {member}")
            with source, open(destination, "wb") as out:
                shutil.copyfileobj(source, out)


def write_manifest(directory: Path, manifest: dict) -> None:
    (directory / "package.json").write_text(json.dumps(manifest, indent=2) + "\n")


def platform_package(platform: Platform, version: str, main: dict, assets: Path, directory: Path) -> None:
    (directory / "bin").mkdir(parents=True)
    top = f"fission-{platform.triple}"
    binary = directory / "bin" / platform.exe
    wanted = {f"{top}/bin/{platform.exe}": binary}
    wanted.update({f"{top}/{name}": directory / name for name in SIDE_FILES})
    extract(assets / platform.archive, wanted)
    binary.chmod(0o755)

    manifest = {
        "name": f"{SCOPE}/cli-{platform.key}",
        "version": version,
        "description": f"The fission_cli binary for {platform.os} {platform.cpu}, used by {SCOPE}/cli",
        "homepage": main["homepage"],
        "license": main["license"],
        "repository": main["repository"],
        "os": [platform.os],
        "cpu": [platform.cpu],
        # npm reads libc only for linux: the builds need glibc.
        **({"libc": ["glibc"]} if platform.os == "linux" else {}),
        "files": ["bin", *SIDE_FILES],
        "preferUnplugged": True,
    }
    write_manifest(directory, manifest)
    (directory / "README.md").write_text(
        f"# {manifest['name']}\n\n"
        f"The `fission_cli` binary of [Fission](https://github.com/fission-systems/Fission) v{version} "
        f"for {platform.os} {platform.cpu}.\n\n"
        f"Install [`{SCOPE}/cli`](https://www.npmjs.com/package/{SCOPE}/cli) instead: "
        "it picks this package for you.\n"
    )


def build(tag: str, assets: Path, out: Path) -> list[Path]:
    """Write every package under `out`, and return them in publishing order."""
    if not RELEASE_TAG.match(tag):
        raise BuildError(f"{tag!r} is not a final release tag (vMAJOR.MINOR.PATCH)")
    version = tag[1:]
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise BuildError(f"{out} is not empty")

    sums = checksums(assets)
    for platform in PLATFORMS:
        verify(assets / platform.archive, sums)

    manifest = json.loads((ROOT / "package" / "package.json").read_text())
    built = []
    for platform in PLATFORMS:
        directory = out / f"cli-{platform.key}"
        platform_package(platform, version, manifest, assets, directory)
        built.append(directory)

    wrapper = out / "cli"
    shutil.copytree(ROOT / "package", wrapper)
    shutil.copy(ROOT / "LICENSE", wrapper / "LICENSE")
    manifest["version"] = version
    manifest["optionalDependencies"] = {f"{SCOPE}/cli-{p.key}": version for p in PLATFORMS}
    write_manifest(wrapper, manifest)
    built.append(wrapper)
    return built


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tag")
    parser.add_argument("assets", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    try:
        for directory in build(args.tag, args.assets, args.out):
            print(directory)
    except (BuildError, OSError) as error:
        print(f"make_packages: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
