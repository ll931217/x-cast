function request(op, args) {
  var body = JSON.stringify({ op: op, args: args })
  var result = JSON.parse(typeof module === "undefined"
    ? Quickshell.core("migrate", body) : require("../../tests/native.js")("migrate", body))
  if (result && result.exception) throw new Error(result.exception)
  return result
}

function parse(text) { return request("parse", [text]) }
function serialize(doc) {
  var text = request("serialize", [doc])
  if (typeof text !== "string") throw new Error("Failed to serialize document")
  return text
}
function latestVersion(migrations) { return request("latestVersion", [migrations]) }

// Only external callbacks need a JS context. Shipped migrations cross as data.
function describe(migrations) {
  return migrations.map(function(step) {
    if (!step) return null
    var up = typeof step.up === "function" || (step.up && typeof step.up === "object" ? step.up : null)
    return { version: step.version, name: step.name, up: up }
  })
}

function validateMigrations(migrations) {
  request("validateMigrations", [describe(migrations)])
}

function migrate(doc, migrations, now) {
  var steps = describe(migrations)
  var args = [doc, steps, typeof now === "number" ? now : Date.now()]
  var result = request("migrate", args)
  if (!result.changed || !steps.some(function(step) { return step.up === true })) return result

  var current = doc ? JSON.parse(JSON.stringify(doc)) : {}
  for (var i = result.from; i < result.to; i++) {
    var step = migrations[i]
    var next = typeof step.up === "function"
      ? step.up(current) : Object.assign(current, JSON.parse(JSON.stringify(step.up)))
    steps[i].up = true
    if (next !== undefined) current = next
    if (!current || typeof current !== "object")
      throw new Error("Migration " + step.version + " (" + step.name + ") returned no document")
  }
  args.push(current)
  return request("migrate", args)
}

if (typeof module !== "undefined") {
  module.exports = {
    validateMigrations: validateMigrations,
    latestVersion: latestVersion,
    parse: parse,
    migrate: migrate,
    serialize: serialize
  }
}
