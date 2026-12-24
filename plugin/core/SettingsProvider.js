// Adapter for the settings-window provider registered by Backend.qml.
function createSettingsProvider(services) {
  var core = services && services.core || require("../../tests/native.js")
  function request(payload) {
    return JSON.parse(core("builtins", JSON.stringify(payload)))
  }
  return {
    id: "x-cast",
    candidates: function() { return request({ op: "settings" }) },
    actionsFor: function() { return request({ op: "settingsActions" }) },
    perform: function(candidate, actionId) {
      return request({ op: "settingsPerform", action: actionId }) || undefined
    }
  }
}

if (typeof module !== "undefined") module.exports = { createSettingsProvider: createSettingsProvider }
