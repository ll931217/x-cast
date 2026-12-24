// The registry holds live callbacks. Only resolved rows cross the Blood boundary.
function request(payload) {
  var body = JSON.stringify(payload)
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("root", body) : require("../../tests/native.js")("root", body))
}

// Qt replaces the complete array when providers change. Reuse that immutable
// generation for filters and searches. Node contract tests use one-shot workers.
var indexed = null
var revision = ""
function withCatalog(candidates, payload) {
  if (typeof module !== "undefined") {
    payload.candidates = candidates
    return request(payload)
  }
  if (indexed !== candidates) {
    indexed = candidates
    revision = Date.now().toString(36) + Math.random().toString(36)
    payload.candidates = candidates
  }
  payload.revision = revision
  var result = request(payload)
  if (result && result.reload) {
    // The private core process restarted and lost its in-memory index.
    payload.candidates = candidates
    return request(payload)
  }
  return result
}

function rootSections(candidates, query, ctx, filter) {
  var q = String(query || "").trim()
  return withCatalog(candidates, {
    op: "search", query: q, filter: filter,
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
function typeFilters(candidates, extra) { return withCatalog(candidates, { op: "filters", extra: extra }) }

if (typeof module !== "undefined") {
  module.exports = { decorate, rootSections, actionsFor, reorderFavorites, typeFilters }
}
