// QML exposes environment values through a lookup rather than an object.
function request(op, arg) {
  var body = JSON.stringify({ op: op, args: [arg] })
  var result = JSON.parse(typeof module === "undefined"
    ? Quickshell.core("paths", body) : require("../../tests/native.js")("paths", body))
  if (result.exception) throw new Error(result.exception)
  return result
}

function resolve(env) {
  var values = {}
  var names = ["HOME", "UID", "X_CAST_CONFIG_DIR", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"]
  names.forEach(function(name) { values[name] = String(env(name) || "") })
  return request("resolve", values)
}

function directoriesToCreate(paths) { return request("directoriesToCreate", paths) }

if (typeof module !== "undefined") {
  module.exports = { APP: request("APP"), resolve: resolve, directoriesToCreate: directoriesToCreate }
}
