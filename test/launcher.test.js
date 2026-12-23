"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const path = require("node:path");
const { test } = require("node:test");

const launcherPath = path.join(__dirname, "..", "package", "lib", "launcher.js");
const { binaryPath } = require(launcherPath);

const found = (request) => `/modules/${request}`;

for (const [platform, arch, expected] of [
  ["darwin", "arm64", "@fission-systems/cli-darwin-arm64/bin/fission_cli"],
  ["darwin", "x64", "@fission-systems/cli-darwin-x64/bin/fission_cli"],
  ["linux", "arm64", "@fission-systems/cli-linux-arm64/bin/fission_cli"],
  ["linux", "x64", "@fission-systems/cli-linux-x64/bin/fission_cli"],
  ["win32", "x64", "@fission-systems/cli-win32-x64/bin/fission_cli.exe"],
]) {
  test(`resolves the ${platform} ${arch} binary`, () => {
    assert.equal(binaryPath(platform, arch, found), `/modules/${expected}`);
  });
}

test("an unsupported platform names it and points at the other install methods", () => {
  assert.throws(
    () => binaryPath("freebsd", "x64", found),
    /no Fission build for freebsd x64.*github\.com\/fission-systems\/Fission/s,
  );
});

test("a missing platform package says which one and why it can be missing", () => {
  const missing = () => {
    throw new Error("Cannot find module");
  };
  assert.throws(
    () => binaryPath("linux", "x64", missing),
    /@fission-systems\/cli-linux-x64 is not installed.*--omit=optional.*musl/s,
  );
});

// run() ends the process, so it is exercised in a child of its own, with node
// standing in for fission_cli.
function runThroughLauncher(script, input) {
  const wrapper = `require(${JSON.stringify(launcherPath)}).run(process.execPath, ["-e", ${JSON.stringify(script)}])`;
  return spawnSync(process.execPath, ["-e", wrapper], { input, encoding: "utf8" });
}

test("passes stdin, stdout and the exit code through", () => {
  const result = runThroughLauncher(
    "process.stdin.pipe(process.stdout); process.stdin.on('end', () => { process.exitCode = 7 })",
    "hello\n",
  );
  assert.equal(result.stdout, "hello\n");
  assert.equal(result.status, 7);
});

test("dies by the same signal as the binary", { skip: process.platform === "win32" }, () => {
  const result = runThroughLauncher("process.kill(process.pid, 'SIGTERM')");
  assert.equal(result.signal, "SIGTERM");
});

test("reports a binary that cannot be started", () => {
  const wrapper = `require(${JSON.stringify(launcherPath)}).run("/no/such/fission_cli", [])`;
  const result = spawnSync(process.execPath, ["-e", wrapper], { encoding: "utf8" });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /could not start \/no\/such\/fission_cli/);
});
