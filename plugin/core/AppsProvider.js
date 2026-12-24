// QML owns desktop launch and clipboard access. Blood returns the effects.
function appsRequest(services, payload) {
  var core = services && services.core || require("../../tests/native.js")
  return JSON.parse(core("builtins", JSON.stringify(payload)))
}

function createAppsProvider(services) {
  return {
    id: "apps",
    candidates: function() {
      return appsRequest(services, { op: "applications", entries: services.entries() })
    },
    actionsFor: function() {
      return appsRequest(services, { op: "appActions" })
    },
    perform: function(candidate, actionId) {
      var reply = appsRequest(services, {
        op: "appPerform", action: actionId, id: candidate.appId, title: candidate.title
      })
      if (!reply) return undefined
      if (reply.launch) services.launch(reply.launch[0], reply.launch[1])
      if (reply.copy) services.copyText(reply.copy)
      return reply.result
    }
  }
}

if (typeof module !== "undefined") {
  module.exports = {
    appCandidate: function(entry) { return appsRequest(null, { op: "application", entry: entry }) },
    createAppsProvider: createAppsProvider
  }
}
