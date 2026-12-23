#!/usr/bin/env python3
"""Publish the packages make_packages.py wrote, platform packages first.

    publish.py PACKAGES [--dry-run]

A version the registry already has is skipped, so a run that stopped half way
is finished by running it again. A failure stops the run, so
@fission-systems/cli is only published once everything it depends on is there.

npm lists a new version only after it has scanned it, which takes minutes and
longer for a large package. The wrapper is therefore published only once the
registry lists every platform package: npm skips an optional dependency it
cannot find, and that install would have no binary.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REGISTRY = "https://registry.npmjs.org"
WRAPPER = "cli"
LISTING_TIMEOUT_S = 30 * 60
LISTING_INTERVAL_S = 30


class PublishError(Exception):
    """A package could not be checked or published."""


def interpret_status(name: str, status: int) -> bool:
    """Whether the version exists, from the registry's HTTP status."""
    if status == 200:
        return True
    if status == 404:
        return False
    raise PublishError(f"the registry answered {status} for {name}")


def is_published(name: str, version: str) -> bool:
    url = f"{REGISTRY}/{name.replace('/', '%2f')}/{version}"
    request = urllib.request.Request(url, headers={"User-Agent": "npm-fission"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (fixed https URL)
            return interpret_status(name, response.status)
    except urllib.error.HTTPError as error:
        return interpret_status(name, error.code)
    except urllib.error.URLError as error:
        raise PublishError(f"the registry cannot be reached: {error.reason}") from None


def npm_publish(directory: Path, args: list[str]) -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise PublishError("npm is not installed")
    if subprocess.run([npm, "publish", *args], cwd=directory).returncode != 0:
        raise PublishError(f"npm publish failed for {directory.name}")


def check_executables(directories: list[Path]) -> None:
    """A binary published without its executable bit cannot be replaced: npm
    never accepts the same version twice. CI artifacts drop the bit."""
    if os.name == "nt":
        return
    for directory in directories:
        binary = directory / "bin" / "fission_cli"
        if binary.is_file() and not os.access(binary, os.X_OK):
            raise PublishError(f"{binary} is not executable")


def wait_until_listed(names: list[str], version: str, is_published, sleep, clock) -> None:
    deadline = clock() + LISTING_TIMEOUT_S
    missing = list(names)
    while True:
        missing = [name for name in missing if not is_published(name, version)]
        if not missing:
            return
        if clock() >= deadline:
            raise PublishError(
                f"version {version} is still not listed for {', '.join(missing)}; "
                f"@fission-systems/{WRAPPER} was not published. Run again once the registry lists them."
            )
        print(f"waiting for npm to list {', '.join(missing)}", flush=True)
        sleep(LISTING_INTERVAL_S)


def publish(
    packages: Path,
    *,
    is_published=is_published,
    npm_publish=npm_publish,
    dry_run: bool = False,
    sleep=time.sleep,
    clock=time.monotonic,
) -> list[str]:
    """Publish what the registry does not have yet; return it as name@version."""
    directories = sorted(
        (d for d in packages.iterdir() if (d / "package.json").is_file()),
        key=lambda d: (d.name == WRAPPER, d.name),
    )
    check_executables(directories)
    done = []
    platforms = []
    for directory in directories:
        manifest = json.loads((directory / "package.json").read_text())
        name, version = manifest["name"], manifest["version"]
        if directory.name != WRAPPER:
            platforms.append(name)
        if is_published(name, version):
            print(f"{name}@{version} is already published; skipping", flush=True)
            continue
        if directory.name == WRAPPER and not dry_run:
            wait_until_listed(platforms, version, is_published, sleep, clock)
        npm_publish(directory, ["--access", "public", *(["--dry-run"] if dry_run else [])])
        done.append(f"{name}@{version}")
    return done


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("packages", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        done = publish(args.packages, dry_run=args.dry_run)
    except (PublishError, OSError) as error:
        print(f"publish: {error}", file=sys.stderr)
        return 1
    print(f"{'would publish' if args.dry_run else 'published'}: {', '.join(done) or 'nothing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
