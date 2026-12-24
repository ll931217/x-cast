// QML argument pills use -1 for the search field and zero-based indices for pills.
function request(op, args) {
  var body = JSON.stringify({ op: op, args: args })
  return JSON.parse(typeof module === "undefined"
    ? Quickshell.core("arguments", body) : require("../../tests/native.js")("arguments", body))
}

function initialValues(specs) { return request("initialValues", [specs]) }
function setValue(values, index, value) { return request("setValue", [values, index, value]) }
function typeText(values, index, specs, text) { return request("typeText", [values, index, specs, text]) }
function backspace(values, index) { return request("backspace", [values, index]) }
function cycle(values, index, specs, direction) { return request("cycle", [values, index, specs, direction]) }
function stepFocus(focus, count, direction) { return request("stepFocus", [focus, count, direction]) }
function display(spec, value) { return request("display", [spec, value || ""]) }
function missingRequired(values, specs) { return request("missingRequired", [values, specs]) }

if (typeof module !== "undefined") {
  module.exports = {
    initialValues: initialValues, setValue: setValue, typeText: typeText, backspace: backspace,
    cycle: cycle, stepFocus: stepFocus, display: display, missingRequired: missingRequired
  }
}
