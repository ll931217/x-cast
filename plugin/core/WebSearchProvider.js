// Blood constructs the configured fallback rows and encodes search terms.
function webRequest(services, payload) {
  var core = services && services.core || require("../../tests/native.js")
  return JSON.parse(core("builtins", JSON.stringify(payload)))
}

function createWebSearchProvider(services) {
  return {
    id: "web-search",
    candidates: function() { return [] },
    fallbacks: function(query) {
      return webRequest(services, { op: "fallbacks", engines: services.engines(), query: query })
    },
    actionsFor: function(candidate) {
      return webRequest(services, { op: "webActions", title: candidate.title })
    },
    perform: function(candidate, actionId, ctx) {
      var reply = webRequest(services, {
        op: "webPerform", action: actionId, url: candidate.url, query: ctx && ctx.query
      })
      if (!reply) return undefined
      services.openUrl(reply.url)
      return reply.result
    }
  }
}

if (typeof module !== "undefined") {
  module.exports = {
    DEFAULT_ENGINES: webRequest(null, { op: "defaultEngines" }),
    searchUrl: function(engine, query) {
      return webRequest(null, { op: "webPerform", action: "open", url: engine.url, query: query }).url
    },
    createWebSearchProvider: createWebSearchProvider
  }
}
