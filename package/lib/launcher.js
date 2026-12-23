"use strict";

// Finds the fission_cli that npm installed for this platform and runs it with
// this process's arguments, stdio, signals and exit status.

const { spawn } = require("node:child_process");

const SUPPORTED = ["darwin arm64", "darwin x64", "linux arm64", "linux x64", "win32 x64"];
const INSTALL_HELP = "https://github.com/fission-systems/Fission#install";

function binaryPath(platform = process.platform, arch = process.arch, resolve = require.resolve) {
  if (!SUPPORTED.includes(`${platform} ${arch}`)) {
    throw new Error(`no Fission build for ${platform} ${arch}; other ways to install: ${INSTALL_HELP}`);
  }
  const name = `@fission-systems/cli-${platform}-${arch}`;
  const exe = platform === "win32" ? "fission_cli.exe" : "fission_cli";
  try {
    return resolve(`${name}/bin/${exe}`);
  } catch {
    throw new Error(
      `${name} is not installed. It is skipped by --omit=optional, and on musl Linux ` +
        `(Alpine), which Fission does not build for. Other ways to install: ${INSTALL_HELP}`,
    );
  }
}

function run(binary, args) {
  const child = spawn(binary, args, { stdio: "inherit" });
  const signals = ["SIGINT", "SIGTERM", "SIGHUP"];
  const forward = (signal) => child.kill(signal);
  for (const signal of signals) process.on(signal, forward);

  child.on("error", (error) => {
    console.error(`fission: could not start ${binary}: ${error.message}`);
    process.exit(1);
  });
  child.on("exit", (code, signal) => {
    for (const name of signals) process.removeListener(name, forward);
    if (signal) process.kill(process.pid, signal);
    else process.exit(code);
  });
}

module.exports = { binaryPath, run };
