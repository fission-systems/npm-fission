#!/usr/bin/env node
"use strict";

const { binaryPath, run } = require("../lib/launcher");

let binary;
try {
  binary = binaryPath();
} catch (error) {
  console.error(`fission: ${error.message}`);
  process.exit(1);
}
run(binary, process.argv.slice(2));
