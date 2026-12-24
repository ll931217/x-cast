// Exercise the same Blood interfaces as the Qt host in Node contract tests.
const { execFileSync } = require("node:child_process")
const { resolve } = require("node:path")

module.exports = function core(method, json) {
  return execFileSync(resolve(__dirname, "../xcast"), ["core"], {
    input: method + " " + json + "\n", encoding: "utf8", timeout: 5000, maxBuffer: 64 * 1024 * 1024
  }).trimEnd()
}
