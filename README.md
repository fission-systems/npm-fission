# npm-fission

The npm packages of [Fission](https://github.com/fission-systems/Fission).
Using them: [`package/README.md`](package/README.md).

```bash
npx -y @fission-systems/cli --version
```

| Package | Content |
| --- | --- |
| `@fission-systems/cli` | a launcher (`package/`) that runs the binary below |
| `@fission-systems/cli-{darwin-arm64,darwin-x64,linux-arm64,linux-x64,win32-x64}` | `fission_cli` from the release archive, with its licences |

Nothing is compiled here and nothing runs at install time.
`scripts/make_packages.py` takes the binaries out of a release's archives after
checking them against its `SHA256SUMS`; the package version is the release's.

## Publishing

`.github/workflows/publish.yml` publishes the latest release. Fission's
"Release downstream" workflow dispatches it, and it also runs weekly. It builds
the packages, installs and runs them on macOS (arm64, x64), Linux (x64, arm64)
and Windows, then publishes with npm
[trusted publishing](https://docs.npmjs.com/trusted-publishers): each of the six
packages names this repository, `publish.yml` and the `npm` environment as its
publisher, and no npm token is stored.

npm never accepts the same version twice. Versions already published are
skipped, so a run that stopped half way is finished by running it again; a
packaging fix ships with the next Fission release.

## Development

```bash
node --test                                  # the launcher
python3 -m unittest discover -s scripts -v   # packaging and publishing

gh release download v1.2.0 -R fission-systems/Fission -D assets \
  -p SHA256SUMS -p '*apple-darwin.tar.gz' -p '*linux-gnu.tar.gz' -p '*windows-msvc.zip'
python3 scripts/make_packages.py v1.2.0 assets out
python3 scripts/smoke.py v1.2.0 out          # installs and runs this host's packages
```

## License

Apache-2.0. The binaries carry Fission's `NOTICE` and `THIRD_PARTY.md`.
