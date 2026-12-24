function request(op, args) {
  var body = JSON.stringify({ op: op, args: args })
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("log", body) : require("../../tests/native.js")("log", body))
}

function levelIndex(level) { return request("levelIndex", [level]) }
function shouldLog(level, threshold) { return request("shouldLog", [level, threshold]) }

function format(level, category, message, metadata) {
  var args = [level, category, String(message)]
  try {
    return request("format", args.concat([metadata]))
  } catch (error) {
    if (!(error instanceof TypeError)) throw error
    // A circular metadata object cannot cross the JSON bridge.
    return request("format", args) + " {unserializable}"
  }
}

if (typeof module !== "undefined") {
  module.exports = { LEVELS: request("LEVELS", []), levelIndex: levelIndex, shouldLog: shouldLog, format: format }
}
