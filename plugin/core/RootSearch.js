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
function replaceCatalog(candidates) {
  indexed = null
  revision = Date.now().toString(36) + Math.random().toString(36)
  // A UTF-16 code unit needs at most three UTF-8 bytes. Keep headroom
  // for the envelope and never publish a partially transferred generation.
  var batch = [], size = 0, offset = 0
  function send(more) {
    var header = JSON.stringify({ op: "index", revision: revision, offset: offset, more: more })
    var body = header.slice(0, -1) + ',"candidates":[' + batch.join(",") + ']}'
    if (JSON.parse(Quickshell.core("root", body)) !== true) throw new Error("Catalog update failed")
    offset += batch.length
    batch = []
    size = 0
  }
  for (var i = 0; i < candidates.length; i++) {
    var row = JSON.stringify(candidates[i])
    if (batch.length && size + row.length > 8 * 1024 * 1024) send(true)
    batch.push(row)
    size += row.length + 1
  }
  send(false)
  indexed = candidates
}

function withCatalog(candidates, payload) {
  if (typeof module !== "undefined") {
    payload.candidates = candidates
    return request(payload)
  }
  if (indexed !== candidates) replaceCatalog(candidates)
  payload.revision = revision
  var result = request(payload)
  if (result && result.reload) {
    replaceCatalog(candidates)
    payload.revision = revision
    return request(payload)
  }
  return result
}

function rootSections(candidates, query, ctx, filter) {
  var q = String(query || "").trim()
  var sections = withCatalog(candidates, {
    op: "searchRefs", query: q, filter: filter,
    commands: ctx.commands, frecency: ctx.frecency, nowMs: ctx.nowMs, sensitivity: ctx.sensitivity,
    answers: ctx.answers ? ctx.answers(q) : [],
    fallbacks: q && ctx.fallbacks ? ctx.fallbacks(q) : []
  })
  sections.forEach(function(section) {
    if (section.id.indexOf("answers") === 0 || section.id === "fallback-commands") return
    section.rows = section.rows.map(function(ref) {
      var row = Object.assign(Object.create(null), candidates[ref.index], ref.metadata)
      if (ref.metadata.openedAt === undefined) delete row.openedAt
      return row
    })
  })
  return sections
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
