# @fission-systems/cli

[Fission](https://github.com/fission-systems/Fission) is a Rust-first binary
analysis and decompilation toolkit. This package runs its command line,
`fission_cli`, and its MCP server, without a separate install.

```bash
npx -y @fission-systems/cli --version
npx -y @fission-systems/cli info ./some-binary
```

## MCP server

In an MCP client's configuration (pin the version you want):

```json
{
  "mcpServers": {
    "fission": {
      "command": "npx",
      "args": ["-y", "@fission-systems/cli@VERSION", "mcp"]
    }
  }
}
```

## Platforms

| Platform | Architectures |
| --- | --- |
| macOS | arm64, x64 |
| Linux (glibc 2.35 or newer) | arm64, x64 |
| Windows | x64 |

musl-based Linux, such as Alpine, is not supported. The binary for your
platform comes from an optional dependency (`@fission-systems/cli-<os>-<arch>`),
so do not install with `--omit=optional`. Nothing runs at install time: the
binaries are the ones in the
[GitHub release](https://github.com/fission-systems/Fission/releases) of the
same version, checked against its `SHA256SUMS`.

The package version is the Fission version.

The optional FID databases (names of library functions) are not installed by
npm. `fission-install-resources fid`, from a release archive, installs them for
your user, where every `fission_cli` finds them.

Other ways to install are in the
[Fission README](https://github.com/fission-systems/Fission#install).
