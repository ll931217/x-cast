// Root-search provider registry. A provider is where candidates come from and
// what happens when one is picked; the core never branches on a provider's
// identity, so adding a source means registering one object. Apps and web
// search are providers of their own, and extension plugins use the same shape.
//
// A provider is:
//   id                              unique, e.g. "apps"
//   candidates()                    stored rows for root search
//   actionsFor(candidate)           [{id, title, ...}]; the first is the primary action (↵)
//   perform(candidate, actionId, ctx)
//                                   -> outcome {close, push, toast, hud, visit} or undefined
//                                   when the action is not the provider's (generic actions follow)
//   fallbacks(query)                optional: rows for the "Use … with…" section
//   answers(query)                  optional: rows shown above the results for this exact query,
//                                   like a calculator's answer; they are not stored or ranked
//   filters()                       optional: [{id, title}] entries for the Ctrl+P dropdown; a
//                                   candidate belongs to one by carrying `category` = id
//
// Loaded by QML and node --test, so no imports; QML wires dependencies in.

function createRegistry() {
  return { providers: {}, order: [], errors: [] }
}

function register(registry, provider) {
  var id = String(provider && provider.id || "")
  if (!/^[a-z][a-z0-9-]*$/.test(id)) throw new Error("Invalid provider id " + id)
  if (registry.providers[id]) throw new Error("Provider already registered " + id)
  var required = ["candidates", "actionsFor", "perform"]
  for (var i = 0; i < required.length; i++) {
    if (typeof provider[required[i]] !== "function") throw new Error("Provider " + id + " lacks " + required[i] + "()")
  }
  registry.providers[id] = provider
  registry.order.push(id)
}

function unregister(registry, id) {
  delete registry.providers[id]
  registry.order = registry.order.filter(function(other) { return other !== id })
}

function get(registry, id) {
  return registry.providers[id] || null
}

// Diagnostics deliberately contain no provider exception text or row payloads.
function diagnostic(registry, id, what, message, row) {
  var error = { provider: id, during: what, error: message }
  if (row !== undefined) error.row = row
  registry.errors.push(error)
  if (registry.errors.length > 50) registry.errors.shift()
}

function encodeRow(value) {
  var parents = []
  return JSON.stringify(value, function(key, item) {
    if (typeof item === "number" && !isFinite(item)) throw new Error("Non-finite JSON number")
    if (item && typeof item === "object") {
      // Leave room for the enclosing batch in Blood's 128-level JSON reader.
      while (parents.length && parents[parents.length - 1] !== this) parents.pop()
      if (parents.length >= 125) throw new Error("Excessive JSON nesting")
      parents.push(item)
    }
    return item
  })
}

function object(value) { return value !== null && typeof value === "object" && !Array.isArray(value) }

// Invoke once, then isolate each row: one broken row must not hide its siblings.
function guardedList(registry, id, what, fn) {
  var list
  try { list = fn() } catch (e) {
    diagnostic(registry, id, what, "Provider invocation failed")
    return []
  }
  if (!Array.isArray(list)) {
    diagnostic(registry, id, what, "Expected list")
    return []
  }
  if (!list.length) return []

  // Encode once. A null placeholder keeps positions intact even for a getter
  // that throws, a cyclic object or a value that JSON.stringify omits.
  var rows = [], result = [], start = 0, size = 0
  var prefix = '{"provider":' + JSON.stringify(id) + ',"kind":' + JSON.stringify(what) + ',"rows":['
  function submit() {
    var body = prefix + rows.join(",") + ']}'
    var batch = JSON.parse(typeof module === "undefined"
      ? Quickshell.core("provider_rows", body) : require("../../tests/native.js")("provider_rows", body))
    for (var j = 0; j < batch.invalid.length; j++) {
      diagnostic(registry, id, what, "Invalid row", start + batch.invalid[j])
    }
    for (var k = 0; k < batch.rows.length; k++) result.push(batch.rows[k])
    start += rows.length
    rows = []
    size = 0
  }
  // Budget for UTF-8 expansion and fields inserted during normalization.
  var limit = 8 * 1024 * 1024
  for (var i = 0; i < list.length; i++) {
    var row
    try { row = encodeRow(list[i]) || "null" }
    catch (e) { row = "null" }
    var cost = row.length + prefix.length + 128
    if (rows.length && size + cost > limit) submit()
    rows.push(cost > limit ? "null" : row)
    size += cost
  }
  submit()
  return result
}

function candidateLists(registry, what, query) {
  var out = []
  for (var i = 0; i < registry.order.length; i++) {
    var id = registry.order[i]
    var provider = registry.providers[id]
    if (what !== "candidates" && typeof provider[what] !== "function") continue
    out = out.concat(guardedList(registry, id, what,
      function() { return what === "candidates" || what === "filters" ? provider[what]() : provider[what](query) }))
  }
  return out
}

function candidates(registry) {
  return candidateLists(registry, "candidates")
}

function fallbacks(registry, query) {
  return candidateLists(registry, "fallbacks", query)
}

function answers(registry, query) {
  return candidateLists(registry, "answers", query)
}

// Dropdown entries from every provider, as {id: "@<provider>:<id>", title, provider}.
function filters(registry) {
  return candidateLists(registry, "filters")
}

function actionsFor(registry, candidate) {
  if (!object(candidate)) return []
  var provider = registry.providers[candidate.provider]
  if (!provider) return []
  return guardedList(registry, provider.id, "actionsFor", function() {
    return provider.actionsFor(JSON.parse(encodeRow(candidate)))
  })
}

function perform(registry, candidate, actionId, ctx) {
  var provider = registry.providers[candidate.provider]
  if (!provider) throw new Error("No provider " + candidate.provider + " for " + candidate.id)
  return provider.perform(candidate, actionId, ctx)
}

if (typeof module !== "undefined") {
  module.exports = {
    createRegistry: createRegistry,
    register: register,
    unregister: unregister,
    get: get,
    candidates: candidates,
    fallbacks: fallbacks,
    filters: filters,
    answers: answers,
    actionsFor: actionsFor,
    perform: perform
  }
}
