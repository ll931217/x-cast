// Anchors use seconds. Persisted visit timestamps use milliseconds.
function request(payload) {
  var body = JSON.stringify(payload)
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("history", body) : require("../../tests/native.js")("history", body))
}

function score(anchor, now) { return request({ op: "score", anchor: anchor, now: now }) }
function visit(anchor, now) { return request({ op: "visit", anchor: anchor, now: now }) }
function recordVisit(entry, now, query) {
  return request({ op: "recordVisit", entry: entry, now: now, query: query || "" })
}

if (typeof module !== "undefined") module.exports = { score, visit, recordVisit }
