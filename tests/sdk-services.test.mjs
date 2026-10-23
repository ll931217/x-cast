import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { after, beforeEach, test } from "node:test";
import {
  Cache,
  Clipboard,
  closeMainWindow,
  configureServices,
  environment,
  getPreferenceValues,
  getSelectedText,
  LocalStorage,
  open,
  showHUD,
  showInFinder,
  showToast,
  Toast,
} from "../extensions/sdk-services.mjs";

const storageDir = mkdtempSync("/tmp/opencode/sdk-services-");
after(() => rmSync(storageDir, { recursive: true, force: true }));
const requests = [];
const frames = [];
let sequence = 0;
let config;
const earlyCache = new Cache(); // Catalog modules construct caches before runtime start.
beforeEach(() => {
  requests.length = 0;
  frames.length = 0;
  config = {
    extensionId: `extension-${sequence++}`,
    storageDir,
    assetsPath: "/catalog/assets",
    commandName: "command",
    commandMode: "view",
    preferences: { token: "private-preference", enabled: false },
    request: async (method, args) => {
      requests.push({ method, args });
      if (method === "clipboard.readText") return "real clipboard";
      if (method === "clipboard.read") return { text: "real clipboard" };
    },
    emit: (frame) => frames.push(frame),
  };
  configureServices(config);
});
test("preferences are copies and environment fields are real, extension scoped and stable", () => {
  const preferences = getPreferenceValues();
  preferences.token = "changed";
  assert.equal(getPreferenceValues().token, "private-preference");
  assert.equal(environment.platform, "linux");
  assert.equal(environment.commandName, "command");
  assert.equal(environment.commandMode, "view");
  assert.equal(environment.assetsPath, config.assetsPath);
  assert.equal(environment.extensionName, config.extensionId);
  assert.equal(environment.isDevelopment, false);
  const support = environment.supportPath;
  assert.equal(statSync(support).isDirectory(), true);
  assert.notEqual(support, storageDir);
  assert.equal(environment.supportPath, support);
  configureServices({ ...config, extensionId: "../another-extension" });
  assert.notEqual(environment.supportPath, support);
  assert.equal(path.dirname(environment.supportPath), storageDir);
});
test("LocalStorage roundtrips scalars, handles unusual keys and serializes concurrent writes", async () => {
  const entries = [
    ["__proto__", "safe"],
    ["零", 0],
    ["false", false],
    ["empty", ""],
  ];
  await Promise.all(entries.map(([key, value]) => LocalStorage.setItem(key, value)));
  assert.deepEqual(Object.entries(await LocalStorage.allItems()), entries);
  for (const [key, value] of entries) assert.equal(await LocalStorage.getItem(key), value);
  assert.equal(await LocalStorage.getItem("absent"), undefined);
  await LocalStorage.removeItem("零");
  await LocalStorage.removeItem("absent");
  assert.equal(await LocalStorage.getItem("零"), undefined);
  for (const value of [null, {}, [], undefined, NaN, Infinity])
    await assert.rejects(LocalStorage.setItem("key", value), /LocalStorage values/);
  await assert.rejects(LocalStorage.getItem(12), /Key must be a string/);
});
test("LocalStorage survives a fresh Node process and writes private atomic files", async () => {
  await LocalStorage.setItem("saved", "restart");
  const file = path.join(environment.supportPath, readdirSync(environment.supportPath)[0]);
  assert.equal(statSync(file).mode & 0o777, 0o600);
  assert.equal(readdirSync(environment.supportPath).length, 1);
  const moduleURL = new URL("../extensions/sdk-services.mjs", import.meta.url).href;
  const script = `import { configureServices, LocalStorage } from ${JSON.stringify(moduleURL)};
    configureServices({...${JSON.stringify(config)}, request: async()=>{}, emit:()=>{}});
    console.log(await LocalStorage.getItem('saved'));`;
  const result = spawnSync(process.execPath, ["--input-type=module", "-e", script], { encoding: "utf8" });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout.trim(), "restart");
});
test("clear removes only the local namespace, never other extensions or cache", async () => {
  earlyCache.set("key", "cached");
  await LocalStorage.setItem("key", "one");
  const first = environment.supportPath;
  configureServices({ ...config, extensionId: `${config.extensionId}/different` });
  assert.equal(await LocalStorage.getItem("key"), undefined);
  await LocalStorage.setItem("key", "two");
  const second = environment.supportPath;
  configureServices(config);
  await LocalStorage.clear();
  assert.equal(await LocalStorage.getItem("key"), undefined);
  assert.equal(earlyCache.get("key"), "cached");
  assert.equal(readdirSync(first).length, 1);
  assert.equal(readdirSync(second).length, 1);
});
test("corruption is explicit, never echoes private bytes and is not silently overwritten", async () => {
  await LocalStorage.setItem("key", "secret");
  const file = path.join(environment.supportPath, readdirSync(environment.supportPath)[0]);
  for (const corrupt of ["private-token-not-json", "{}", '[["k",null]]', '[["k",1],["k",2]]']) {
    writeFileSync(file, corrupt);
    await assert.rejects(LocalStorage.getItem("key"), /^Error: Extension storage is unreadable or corrupt$/);
    await assert.rejects(LocalStorage.setItem("key", "overwrite"), /corrupt/);
    assert.equal(readFileSync(file, "utf8"), corrupt);
  }
  await LocalStorage.clear();
  await LocalStorage.setItem("key", "recovered");
  await assert.rejects(LocalStorage.setItem("huge", "x".repeat(10 * 1024 * 1024)), /exceeds 10 MiB/);
  assert.equal(await LocalStorage.getItem("key"), "recovered");
});
test("Cache persists, shares namespace, performs byte-capacity LRU eviction and isolates clear", () => {
  const cache = new Cache({ namespace: "one", capacity: 6 });
  const other = new Cache({ namespace: "two", capacity: 6 });
  assert.equal(cache.isEmpty, true);
  cache.set("a", "11");
  cache.set("b", "22");
  assert.equal(new Cache({ namespace: "one" }).get("a"), "11");
  cache.set("c", "33");
  assert.equal(cache.get("b"), undefined);
  assert.equal(cache.get("a"), "11");
  assert.equal(cache.isEmpty, false);
  other.set("a", "other");
  cache.clear();
  assert.equal(cache.isEmpty, true);
  assert.equal(other.get("a"), "other");
  assert.equal(other.remove("a"), true);
  assert.equal(other.remove("a"), false);
  assert.throws(() => cache.set("k", "😀😀"), /exceeds capacity/);
  assert.throws(() => cache.set("k", 1), /must be a string/);
  for (const capacity of [0, -1, 0.5, NaN, Infinity, 10485761])
    assert.throws(() => new Cache({ capacity }), /capacity/);
  assert.throws(() => new Cache({ onData: () => {} }), /Unsupported Cache option/);
});
test("clipboard calls real host methods with exact text-only arguments", async () => {
  assert.equal(await Clipboard.readText(), "real clipboard");
  assert.deepEqual(await Clipboard.read(), { text: "real clipboard" });
  await Clipboard.copy("hello");
  await Clipboard.copy({ text: "object" });
  await Clipboard.clear();
  await Clipboard.paste("paste");
  assert.deepEqual(requests, [
    { method: "clipboard.readText", args: {} },
    { method: "clipboard.read", args: {} },
    { method: "clipboard.copy", args: { text: "hello" } },
    { method: "clipboard.copy", args: { text: "object" } },
    { method: "clipboard.clear", args: {} },
    { method: "clipboard.paste", args: { text: "paste" } },
  ]);
  await assert.rejects(Clipboard.readText({ offset: 0 }), /not supported/);
  await assert.rejects(Clipboard.read({ offset: 1 }), /not supported/);
  await assert.rejects(Clipboard.copy({ text: "secret", html: "private" }), /not supported/);
  await assert.rejects(Clipboard.copy("secret", { concealed: true }), /not supported/);
  await assert.rejects(Clipboard.paste({ file: "private-path" }), /not supported/);
  assert.equal(requests.length, 6);
});
test("toast show, mutable update, hide and reshow keep one host identity", async () => {
  assert.deepEqual(Toast.Style, { Success: "success", Failure: "failure", Animated: "animated" });
  const toast = await showToast({ style: Toast.Style.Animated, title: "Working" });
  assert.equal(requests[0].method, "ui.toast");
  const initial = requests[0].args;
  assert.deepEqual(initial, { type: "toast", id: initial.id, style: "animated", title: "Working", message: "" });
  toast.title = "Done";
  toast.message = "Finished";
  toast.style = Toast.Style.Success;
  assert.equal(toast.title, "Done");
  assert.equal(toast.message, "Finished");
  assert.equal(toast.style, "success");
  assert.equal(frames.length, 3);
  assert.equal(frames[2].id, initial.id);
  assert.equal(frames[2].style, "success");
  await toast.hide();
  assert.deepEqual(frames[3], { type: "toast", id: initial.id, hide: true });
  toast.title = "Hidden update";
  assert.equal(frames.length, 4);
  await toast.show();
  assert.equal(requests[1].args.title, "Hidden update");
  assert.equal(requests[1].args.id, initial.id);
  assert.throws(() => {
    toast.style = "invalid";
  }, /Unsupported toast style/);
  assert.throws(() => {
    toast.primaryAction = { onAction() {} };
  }, /not supported/);
  assert.throws(() => {
    toast.secondaryAction = { onAction() {} };
  }, /not supported/);
  await assert.rejects(showToast({ title: "Test", primaryAction: { onAction() {} } }), /not supported/);
  const overload = await showToast(Toast.Style.Failure, "Failed", "Reason");
  assert.equal(overload.message, "Reason");
});
test("HUD, close and open use host requests; unsupported effects cannot succeed inertly", async () => {
  await showHUD("Copied");
  await closeMainWindow();
  await open("obsidian://open?file=test");
  assert.deepEqual(requests, [
    { method: "ui.hud", args: { text: "Copied" } },
    { method: "ui.close", args: {} },
    { method: "open", args: { target: "obsidian://open?file=test" } },
  ]);
  await assert.rejects(showHUD("text", { clearRootSearch: true }), /not supported/);
  await assert.rejects(closeMainWindow({ clearRootSearch: true }), /not supported/);
  await assert.rejects(open("file", "application"), /not supported/);
  await assert.rejects(showInFinder("file"), /not supported/);
  await assert.rejects(getSelectedText(), /not supported/);
  configureServices({
    ...config,
    request: async () => {
      throw Error("Host refused operation");
    },
  });
  await assert.rejects(Clipboard.readText(), /Host refused operation/);
  await assert.rejects(showToast({ title: "Test" }), /Host refused operation/);
});
