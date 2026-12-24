// The registry holds live callbacks. Only resolved rows cross the Blood boundary.
function request(payload) {
  var body = JSON.stringify(payload)
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("root", body) : require("../../tests/native.js")("root", body))
}

function rootSections(candidates, query, ctx, filter) {
  var q = String(query || "").trim()
  return request({
    op: "search", query: q, candidates: candidates, filter: filter,
    commands: ctx.commands, frecency: ctx.frecency, nowMs: ctx.nowMs, sensitivity: ctx.sensitivity,
    answers: ctx.answers ? ctx.answers(q) : [],
    fallbacks: q && ctx.fallbacks ? ctx.fallbacks(q) : []
  })
}

function decorate(candidate, ctx) {
  return request({
    op: "decorate", candidate: candidate, commands: ctx.commands,
    frecency: ctx.frecency, nowMs: ctx.nowMs
  })
}

function actionsFor(candidate, own) { return request({ op: "actions", candidate: candidate, own: own }) }
function reorderFavorites(commands, id, action) {
  return request({ op: "reorder", commands: commands, id: id, action: action })
}
function typeFilters(candidates, extra) { return request({ op: "filters", candidates: candidates, extra: extra }) }

if (typeof module !== "undefined") {
  module.exports = { decorate, rootSections, actionsFor, reorderFavorites, typeFilters }
}
