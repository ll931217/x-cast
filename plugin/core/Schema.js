// Shared by the Qt backend and the settings window.
function request(op, args) {
  var body = JSON.stringify({ op: op, args: args || [] })
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("schema", body) : require("../../tests/native.js")("schema", body))
}

var documents = request("documents")
var generalFields = request("generalFields")

function pushSearchHistory(history, query) { return request("pushSearchHistory", [history, query]) }
function withConfigDefaults(value) { return request("withConfigDefaults", [value]) }
function validFallbacks(list) { return request("validFallbacks", [list]) }

// Node callers can also invoke each declarative patch as a standalone function.
function callbacks(steps) {
  return steps.map(function(step) {
    return {
      version: step.version,
      name: step.name,
      up: function(doc) { return Object.assign(doc, JSON.parse(JSON.stringify(step.up))) }
    }
  })
}

if (typeof module !== "undefined") {
  module.exports = {
    settingsMigrations: callbacks(documents.settings.migrations),
    frecencyMigrations: callbacks(documents.frecency.migrations),
    pushSearchHistory: pushSearchHistory,
    SEARCH_HISTORY_LIMIT: request("SEARCH_HISTORY_LIMIT"),
    documents: documents,
    configDefaults: request("configDefaults"),
    withConfigDefaults: withConfigDefaults,
    validFallbacks: validFallbacks,
    generalFields: generalFields,
    generalTypes: request("generalTypes")
  }
}
