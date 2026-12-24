function request(op, args) {
  var body = JSON.stringify({ op: op, args: args })
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("links", body) : require("../../tests/native.js")("links", body))
}

function slug(text) { return request("slug", [text]) }
function parse(url) { return request("parse", [url]) }
function argumentValues(specs, given) { return request("argumentValues", [specs, given]) }

function resolve(candidates, link) {
  // Keep provider objects and their callbacks in QML. Only matching fields cross the pipe.
  var pool = candidates.map(function(c, index) {
    return { index: index, title: c.title, subtitle: c.subtitle, arguments: c.arguments }
  })
  var hit = request("resolve", [pool, link])
  if (hit) hit.candidate = candidates[hit.candidate.index]
  return hit
}

if (typeof module !== "undefined") module.exports = { slug: slug, parse: parse, resolve: resolve, argumentValues: argumentValues }
