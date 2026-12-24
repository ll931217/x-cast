// Import-free execution boundary, wired by QML and also usable from node.
function create(deps) {
  var pending = Object.create(null)
  var sequence = 0
  // JSON.stringify alone silently loses undefined/functions and turns NaN into null.
  // Validate first, including unknown fields, before copying across the boundary.
  function copy(value, ancestors) {
    if (value === null || typeof value === "string" || typeof value === "boolean") return value
    if (typeof value === "number" && isFinite(value)) return value
    if (typeof value !== "object" || value === null) throw new Error("Expected JSON data")
    ancestors = ancestors || []
    if (ancestors.indexOf(value) !== -1) throw new Error("Cyclic JSON data")
    var array = Array.isArray(value)
    var proto = Object.getPrototypeOf(value)
    if (!array && proto !== Object.prototype && proto !== null) throw new Error("Expected JSON object")
    if (Object.getOwnPropertySymbols(value).length) throw new Error("Expected JSON keys")
    var stack = ancestors.concat([value])
    var result = array ? [] : {}
    var keys = Object.keys(value)
    if (array && keys.length !== value.length) throw new Error("Expected dense JSON array")
    for (var i = 0; i < keys.length; i++) {
      var key = keys[i]
      if (array && key !== String(i)) throw new Error("Expected JSON array indices")
      var descriptor = Object.getOwnPropertyDescriptor(value, key)
      if (!Object.prototype.hasOwnProperty.call(descriptor, "value")) throw new Error("Expected JSON value")
      Object.defineProperty(result, key, { value: copy(descriptor.value, stack), enumerable: true, writable: true, configurable: true })
    }
    return result
  }
  var core = deps.core || require("../../tests/native.js")
  function decide(payload) {
    var reply = JSON.parse(core("execution", JSON.stringify(payload)))
    if (reply.error) throw new Error(reply.error)
    return reply
  }
  function resolve(target) {
    var result = deps.resolve(copy(target))
    if (!result || !result.candidate) throw new Error("Unknown target")
    return copy(result)
  }
  function actions(target) {
    decide({ op: "start", target: copy(target) })
    return copy(deps.actions(resolve(target).candidate))
  }
  function prompt(state, result) {
    var token = decide({ op: "prompt", count: Object.keys(pending).length, sequence: sequence + 1 }).token
    sequence++
    state.prompt = result.prompt.kind
    pending[token] = state
    result.continuation = token
    result.target = copy(state.target)
    result.candidate = copy(state.candidate)
    result.arguments = copy(state.args)
    return result
  }
  function execute(request) {
    var state
    var token = request.continuation
    if (token !== undefined) {
      if (typeof token !== "string" || !pending[token]) throw new Error("Invalid continuation")
      state = pending[token]
      // Consume before validation, resolution or dispatch. Failures cannot replay.
      delete pending[token]
    }
    var target = copy(request.target)
    var action = request.action === undefined ? undefined : copy(request.action)
    var start = decide({ op: "start", target: target, previous: state && state.target, action: action })
    var resolved = resolve(state ? state.target : target)
    var live = resolved.candidate
    var list = start.primary ? deps.actions(copy(live)) : undefined
    var identity = typeof deps.identity === "function" ? deps.identity(live) : null
    var args = copy(request.arguments === undefined ? [] : request.arguments)
    var plan = decide({
      op: "select", action: action, actions: list, args: args,
      previous: state && {
        id: state.candidate.id, provider: state.candidate.provider, action: state.action,
        prompt: state.prompt, args: state.args, explicit: state.explicit
      },
      live: { id: live.id, provider: live.provider, sameIdentity: !state || identity === state.identity }
    })
    if (!state) state = { candidate: live, query: resolved.query, target: target, identity: identity }
    state.action = plan.action
    state.explicit = plan.explicit
    state.args = args
    if (state.candidate.arguments) {
      var required = decide({
        op: "arguments", specs: state.candidate.arguments, args: args, title: state.candidate.title,
        generic: typeof deps.isGeneric === "function" && !!deps.isGeneric(plan.action)
      })
      if (required.prompt) return prompt(state, required)
    }
    var ctx = { query: state.query, arguments: copy(args), confirmed: plan.confirmed }
    // Never retry after dispatch, even if the provider or generic action fails.
    try {
      var value = deps.perform(copy(state.candidate), state.action, ctx)
      var outcome = value === undefined ? undefined : copy(value)
      var effect = decide({ op: "outcome", outcome: outcome, explicit: state.explicit })
      if (effect.generic) {
        outcome = copy(deps.generic(copy(state.candidate), state.action))
        effect = decide({ op: "outcome", outcome: outcome })
      }
      if (effect.prompt) return prompt(state, outcome)
      if (effect.visit) deps.visit(state.candidate.id, state.query)
      delete outcome.visit
      return outcome
    } catch (error) {
      throw new Error(String(error && error.message || error) + "; side effects may already have occurred")
    }
  }
  function cancel(token) { delete pending[token] }
  function clear() { pending = Object.create(null) }
  return { actions: actions, execute: execute, cancel: cancel, clear: clear }
}

if (typeof module !== "undefined") module.exports = { create: create }
