const test = require("node:test")
const assert = require("node:assert/strict")
const core = require("./native.js")

// Scoring internals are covered in src/ranker_tests.blood. Keep public ranking
// cases here to verify the actual executable and its ordered index response.
function rank(candidates, query, options) {
  const indices = JSON.parse(core("ranker", JSON.stringify({ candidates, query, options })))
  return indices.map(index => candidates[index])
}

const NOW = 1_800_000_000_000
const DAY_MS = 86_400_000
const titles = (ranked) => ranked.map((x) => x.title)
const app = (title, extra = {}) => ({ id: title, type: "application", title, ...extra })

test("query 'fir' over a realistic app list", () => {
  const apps = ["Firefox", "Files", "Fire Dragon", "Chromium", "Signal", "LibreOffice Writer", "Alacritty", "Font Viewer"].map((t) => app(t))
  // Firefox and Fire Dragon both score 8 (equal frecency, type, heuristic),
  // so the collator decides ("Fire Dragon" < "Firefox"); Font Viewer scores 6
  // (passes medium's 5.5); LibreOffice Writer scores 5 and is dropped.
  assert.deepEqual(titles(rank(apps, "fir", { nowMs: NOW })), ["Fire Dragon", "Firefox", "Font Viewer"])
  // With high sensitivity Font Viewer (6, needs > 6) drops out.
  assert.deepEqual(titles(rank(apps, "fir", { nowMs: NOW, sensitivity: "high" })), ["Fire Dragon", "Firefox"])
  // One launch makes Firefox win the tie on frecency.
  apps[0].frecency = 101
  assert.deepEqual(titles(rank(apps, "fir", { nowMs: NOW })), ["Firefox", "Fire Dragon", "Font Viewer"])
})

test("aliases: exact beats everything, prefix beats a better title", () => {
  const items = [
    app("Firefox", { alias: "ff" }),
    { id: "c", type: "command", title: "ff", frecency: 500 },  // exact title, very frecent
    app("Fluffy")
  ]
  assert.equal(titles(rank(items, "ff", { nowMs: NOW }))[0], "Firefox")
  const prefix = [app("Fluffy Forest"), { id: "x", type: "command", title: "Xylophone", alias: "flu" }]
  // "fl" fuzzy-matches Fluffy Forest well, but the alias prefix wins (step 8)
  assert.deepEqual(titles(rank(prefix, "fl", { nowMs: NOW })), ["Xylophone", "Fluffy Forest"])
})

test("search terms: exact beats a stronger title, expires after 17 days", () => {
  const items = [
    app("Firefox", { subtitle: "Web Browser", frecency: 101, openedAt: NOW - DAY_MS, searchTerms: ["web"] }),
    app("Web Builder")
  ]
  // "web" is a prefix-title hit for Web Builder (score 10), but Firefox's
  // learned exact term wins (step 6).
  assert.deepEqual(titles(rank(items, "web", { nowMs: NOW })), ["Firefox", "Web Builder"])
  items[0].openedAt = NOW - 17 * DAY_MS
  assert.deepEqual(titles(rank(items, "web", { nowMs: NOW })), ["Firefox", "Web Builder"])
  items[0].openedAt--
  assert.deepEqual(titles(rank(items, "web", { nowMs: NOW })), ["Web Builder", "Firefox"])
})

test("overbounds of 3+ beats a better title score", () => {
  const items = [
    app("Terminal", { frecency: 50, openedAt: NOW - DAY_MS, searchTerms: ["te"] }),
    app("Tetris")
  ]
  // "tetr": Tetris is a clean prefix (score 10); Terminal only reaches "te"
  // and then term "te" overbounds by 2 — under 3, so the title score decides.
  assert.deepEqual(titles(rank(items, "tetr", { nowMs: NOW })), ["Tetris"])
  const items2 = [
    app("Kitty", { keywords: ["terminal"], frecency: 50, openedAt: NOW - DAY_MS, searchTerms: ["t"] }),
    app("Tetris")
  ]
  // "term": Kitty matches via keyword "terminal" and term "t" overbounds by 3.
  assert.deepEqual(titles(rank(items2, "term", { nowMs: NOW })), ["Kitty"])
  const items3 = [
    app("Kitty", { keywords: ["terminal"], frecency: 50, openedAt: NOW - DAY_MS, searchTerms: ["t"] }),
    app("Termius")
  ]
  assert.deepEqual(titles(rank(items3, "term", { nowMs: NOW })), ["Kitty", "Termius"])
})

test("title boost for whole-word queries of 3+ chars", () => {
  const items = [app("Writerly Notes App"), app("LibreOffice Writer")]
  assert.deepEqual(titles(rank(items, "writer", { nowMs: NOW })), ["LibreOffice Writer", "Writerly Notes App"])
})

test("empty query orders pins first, then frecency, alias, type, title", () => {
  const items = [
    { id: "1", type: "command", title: "Zeta" },
    app("Beta"),
    app("Alpha"),
    { id: "4", type: "command", title: "Gamma", alias: "g" },
    app("Pinned Two", { pinPriority: 2 }),
    app("Pinned One", { pinPriority: 1 }),
    { id: "7", type: "quicklink", title: "Hot", frecency: 300 }
  ]
  assert.deepEqual(titles(rank(items, "", { nowMs: NOW })), [
    "Pinned One", "Pinned Two", // pin priority ascending
    "Hot",                      // frecency
    "Gamma",                    // has an alias
    "Alpha", "Beta",            // applications (5) by title
    "Zeta"                      // command (4)
  ])
})

test("exact titles win over fuzzy ones in a bucket", () => {
  const items = [app("Code Editor"), { id: "c", type: "command", title: "Code" }]
  assert.deepEqual(titles(rank(items, "code", { nowMs: NOW })), ["Code", "Code Editor"])
})

test("pinned and always-matching buckets", () => {
  const items = [
    app("Firefox"),
    { id: "p", type: "command", title: "Pinned Fire", pinPriority: 1 },
    { id: "a", type: "command", title: "Search Web", alwaysMatching: true },
    { id: "pa", type: "command", title: "Pinned Always", pinPriority: 0, alwaysMatching: true }
  ]
  assert.deepEqual(titles(rank(items, "fire", { nowMs: NOW })), ["Pinned Fire", "Pinned Always", "Firefox", "Search Web"])
})
