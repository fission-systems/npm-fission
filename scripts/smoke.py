#!/usr/bin/env python3
"""Install the built packages for this host and use them as a client would.

    smoke.py TAG PACKAGES

Packs @fission-systems/cli and this platform's package, installs both into an
empty project with install scripts disabled, then checks that fission_cli
reports TAG and that `fission_cli mcp` answers initialize and tools/list.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(command: list[str], **kwargs) -> str:
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=600, **kwargs)
    if done.returncode != 0:
        raise SystemExit(f"smoke: {' '.join(command)} exited {done.returncode}\n{done.stdout}{done.stderr}")
    return done.stdout


def mcp_requests() -> str:
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "smoke", "version": "0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    return "".join(json.dumps(m) + "\n" for m in messages)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tag")
    parser.add_argument("packages", type=Path)
    args = parser.parse_args(argv)

    npm, node = shutil.which("npm"), shutil.which("node")
    if not npm or not node:
        raise SystemExit("smoke: node and npm are needed")
    host = run([node, "-p", "process.platform + '-' + process.arch"]).strip()

    with tempfile.TemporaryDirectory() as tmp:
        tarballs = Path(tmp) / "tarballs"
        project = Path(tmp) / "project"
        tarballs.mkdir()
        project.mkdir()
        (project / "package.json").write_text('{"private": true}\n')
        for name in ("cli", f"cli-{host}"):
            run([npm, "pack", "--pack-destination", str(tarballs)], cwd=(args.packages / name).resolve())
        run(
            [npm, "install", "--ignore-scripts", "--no-audit", "--no-fund", *map(str, sorted(tarballs.glob("*.tgz")))],
            cwd=project,
        )
        shim = project / "node_modules" / ".bin" / ("fission_cli.cmd" if os.name == "nt" else "fission_cli")

        version = run([str(shim), "--version"], cwd=project).strip()
        print(version)
        if f"({args.tag}, commit " not in version:
            raise SystemExit(f"smoke: expected {args.tag}, got {version!r}")

        replies = {}
        for line in run([str(shim), "mcp"], cwd=project, input=mcp_requests()).splitlines():
            if line.startswith("{"):
                message = json.loads(line)
                replies[message.get("id")] = message
        server = replies.get(1, {}).get("result", {}).get("serverInfo")
        tools = replies.get(2, {}).get("result", {}).get("tools")
        if not server or not tools:
            raise SystemExit(f"smoke: MCP did not answer: {replies}")
        print(f"MCP {server.get('name')} {server.get('version')}: {len(tools)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())
