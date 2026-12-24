function resolve(mode, mods, key, hasDropdown) {
  var body = JSON.stringify({ op: "resolve", args: [mode, mods, key, hasDropdown] })
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("keys", body) : require("../../tests/native.js")("keys", body))
}

if (typeof module !== "undefined") module.exports = { resolve: resolve }
