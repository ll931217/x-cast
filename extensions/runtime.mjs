// Clean-room native-row adapter. No Raycast code, services, telemetry or AI.

import { randomUUID } from "node:crypto";
import { realpathSync } from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";
import { build } from "esbuild";
import React from "react";
import Reconciler from "react-reconciler";
import { createHostRpc } from "./host-rpc.mjs";
import { configurePresentation, resolveIcon } from "./sdk-presentation.mjs";
import { Clipboard, configureServices } from "./sdk-services.mjs";

export { Color, Icon, Image } from "./sdk-presentation.mjs";
export * from "./sdk-services.mjs";

const here = fileURLToPath(import.meta.url);
const require = createRequire(import.meta.url);
const session = randomUUID();
const component = (name) => (props) =>
  React.createElement(name, props, props.children, ["List.Item", "Detail"].includes(name) ? props.actions : null);
export const List = component("List");
List.Item = component("List.Item");
List.Item.Detail = component("List.Item.Detail");
List.Section = component("List.Section");
List.EmptyView = component("List.EmptyView");
export const ActionPanel = component("ActionPanel");
ActionPanel.Section = component("ActionPanel.Section");
export const Action = component("Action");
Action.Style = Object.freeze({ Regular: "regular", Destructive: "destructive" });
Action.CopyToClipboard = component("Action.CopyToClipboard");
Action.Paste = component("Action.Paste");
Action.OpenInBrowser = component("Action.OpenInBrowser");
export const Detail = component("Detail");
let extensionRoot,
  searchText = "",
  searchRevision = 0;
// Native commands have a single view. Completing it returns to root search.
export async function popToRoot() {
  emit({ type: "complete" });
}
export async function getFrontmostApplication() {
  throw Error("Frontmost application lookup is unavailable on this desktop");
}
let currentRoot,
  container,
  version = 0,
  callbacks = new Map(),
  searchCallback;
let scheduled = false;
let displayedSearch = "";
let throttled = false,
  lastSearchAt = 0;
const emit = (frame) => {
  const line = JSON.stringify(frame);
  if (Buffer.byteLength(line) > 262144) throw Error("Extension output exceeds 256 KiB");
  process.stdout.write(`${line}\n`);
};
const rpc = createHostRpc(emit);
const fatal = (error) => {
  emit({ type: "error", message: String(error?.message || error).slice(0, 2000) });
  process.exitCode = 1;
  setImmediate(() => process.exit(1));
};
const text = (value) => (typeof value === "string" ? value.slice(0, 16000) : "");
function assetPath(icon) {
  if (icon === undefined) return "";
  return resolveIcon(icon).icon;
}
function shortcut(value) {
  if (value === undefined) return "";
  const modifiers = { cmd: "Ctrl", ctrl: "Ctrl", shift: "Shift", opt: "Alt", alt: "Alt" };
  if (
    !value ||
    !Array.isArray(value.modifiers) ||
    typeof value.key !== "string" ||
    !/^[a-z0-9]$/i.test(value.key) ||
    value.modifiers.some((key) => !Object.hasOwn(modifiers, key))
  )
    throw Error("Unsupported action shortcut; use modifiers and a letter/digit key");
  return [...new Set(value.modifiers.map((key) => modifiers[key])), value.key.toUpperCase()].join(" ");
}
function publish() {
  scheduled = false;
  callbacks = new Map();
  version++;
  let sequence = 0;
  const rows = [];
  const empty = [];
  let showDetail = false;
  let view = {
    searchText,
    searchBarPlaceholder: "",
    navigationTitle: "",
    controlled: false,
    filtering: true,
    revision: searchRevision,
  };
  function actions(node) {
    const result = [];
    function visit(n) {
      if (n.type.startsWith("Action.") || n.type === "Action") {
        const p = n.props;
        const id = `${session}:${version}:${sequence++}`;
        let callback;
        if (n.type === "Action.CopyToClipboard") {
          if (typeof p.content !== "string") throw Error("Clipboard content must be text");
          callback = async () => {
            await Clipboard.copy(p.content);
            await p.onCopy?.();
          };
        } else if (n.type === "Action.Paste") {
          callback = () => Clipboard.paste(p.content);
        } else if (n.type === "Action.OpenInBrowser") {
          const url = new URL(p.url);
          if (!["http:", "https:"].includes(url.protocol)) throw Error("Only HTTP(S) browser actions supported");
          callback = () => emit({ type: "open", url: url.href });
        } else callback = p.onAction;
        if (typeof callback !== "function") throw Error("Action needs onAction");
        callbacks.set(id, callback);
        const image = p.icon === undefined ? {} : resolveIcon(p.icon);
        result.push({
          id,
          title: (p.style === Action.Style.Destructive ? "⚠ " : "") + (text(p.title) || n.type.split(".").at(-1)),
          icon: image.glyph || "",
          iconPath: image.icon || "",
          shortcut: shortcut(p.shortcut),
        });
      } else n.children.forEach(visit);
    }
    visit(node);
    return result;
  }
  function walk(node, section = "") {
    const p = node.props;
    if (node.type === "List") {
      showDetail = p.isShowingDetail === true;
      searchCallback = p.onSearchTextChange;
      throttled = p.throttle === true;
      view = {
        ...view,
        searchText: p.searchText ?? searchText,
        searchBarPlaceholder: p.searchBarPlaceholder ?? "",
        navigationTitle: p.navigationTitle ?? "",
        controlled: p.searchText !== undefined,
        filtering: p.searchText === undefined && p.filtering !== false,
        isLoading: p.isLoading === true,
      };
    }
    if (node.type === "List.Section") section = text(p.title);
    if (node.type === "List.EmptyView") {
      empty.push({
        id: `empty-${version}-${empty.length}`,
        title: text(p.title) || "No results",
        subtitle: text(p.description),
        actions: [],
      });
      return;
    }
    if (node.type === "List.Item" || node.type === "Detail") {
      if (rows.length >= 500) return;
      const detail = showDetail ? p.detail?.props.markdown : "";
      rows.push({
        id: `view-${version}-${rows.length}`,
        title: text(p.title) || (node.type === "Detail" ? "Detail" : "Item"),
        subtitle: text(node.type === "Detail" ? p.markdown : p.subtitle ?? detail),
        ...(p.keywords ? { keywords: text(p.keywords.join(" ")) } : {}),
        section,
        icon: assetPath(p.icon),
        actions: actions(node),
      });
      return;
    }
    node.children.forEach((child) => {
      walk(child, section);
    });
  }
  searchCallback = undefined;
  container.children.forEach((node) => {
    walk(node);
  });
  const visible = rows.length ? rows : empty;
  let bytes = Buffer.byteLength(JSON.stringify({ type: "render", rows: [], view }));
  let count = 0;
  for (const row of visible) {
    bytes += Buffer.byteLength(JSON.stringify(row)) + (count ? 1 : 0);
    if (bytes > 262144) break;
    count++;
  }
  if (visible.length && !count) throw Error("A native row exceeds the frame budget");
  for (const row of visible.slice(count)) for (const action of row.actions) callbacks.delete(action.id);
  displayedSearch = view.searchText;
  emit({ type: "render", rows: visible.slice(0, count), view });
}
function schedule() {
  if (!scheduled) {
    scheduled = true;
    setImmediate(() => {
      try {
        publish();
      } catch (error) {
        fatal(error);
      }
    });
  }
}
const supported = {
  List: [
    "onSearchTextChange",
    "searchText",
    "searchBarPlaceholder",
    "navigationTitle",
    "filtering",
    "isLoading",
    "throttle",
    "isShowingDetail",
  ],
  "List.Item": ["detail", "keywords", "id", "title", "subtitle", "actions", "icon"],
  "List.Item.Detail": ["markdown"],
  "List.Section": ["title"],
  "List.EmptyView": ["title", "description"],
  Detail: ["title", "markdown", "actions"],
  ActionPanel: [],
  "ActionPanel.Section": [],
  Action: ["style", "title", "onAction", "icon", "shortcut"],
  "Action.CopyToClipboard": ["title", "content", "onCopy", "icon", "shortcut"],
  "Action.Paste": ["title", "content", "icon", "shortcut"],
  "Action.OpenInBrowser": ["title", "url", "icon", "shortcut"],
};
function validate(type, props) {
  if (!Object.hasOwn(supported, type)) throw Error(`Unsupported component: ${type}`);
  if (props.style !== undefined && !Object.values(Action.Style).includes(props.style))
    throw Error("Unsupported action style");
  if (props.keywords !== undefined &&
      (!Array.isArray(props.keywords) || !props.keywords.every((word) => typeof word === "string")))
    throw Error("List.Item keywords must be strings");
  if (type === "List.Item" && props.detail != null) {
    if (props.detail.type !== List.Item.Detail) throw Error("Expected List.Item.Detail");
    validate("List.Item.Detail", props.detail.props);
  }
  for (const key of Object.keys(props)) {
    if (key !== "children" && !supported[type].includes(key) && props[key] !== undefined)
      throw Error(`Unsupported ${type} prop: ${key}`);
    if (
      props[key] !== undefined &&
      [
        "title",
        "subtitle",
        "markdown",
        "id",
        "content",
        "url",
        "searchText",
        "searchBarPlaceholder",
        "navigationTitle",
        "description",
      ].includes(key) &&
      typeof props[key] !== "string"
    )
      throw Error(`${type}.${key} must be text`);
    if (
      props[key] !== undefined &&
      ["onAction", "onCopy", "onSearchTextChange"].includes(key) &&
      typeof props[key] !== "function"
    )
      throw Error(`${type}.${key} must be a callback`);
    if (
      ["filtering", "isLoading", "throttle", "isShowingDetail"].includes(key) &&
      props[key] !== undefined &&
      typeof props[key] !== "boolean"
    )
      throw Error(`List.${key} must be boolean`);
  }
}
const append = (parent, child) => {
  const old = parent.children.indexOf(child);
  if (old >= 0) parent.children.splice(old, 1);
  parent.children.push(child);
};
const remove = (parent, child) => {
  parent.children.splice(parent.children.indexOf(child), 1);
};
const insert = (parent, child, before) => {
  const old = parent.children.indexOf(child);
  if (old >= 0) parent.children.splice(old, 1);
  parent.children.splice(parent.children.indexOf(before), 0, child);
};
const renderer = Reconciler({
  now: Date.now,
  supportsMutation: true,
  isPrimaryRenderer: true,
  getRootHostContext: () => ({}),
  getChildHostContext: () => ({}),
  getPublicInstance: (instance) => instance,
  prepareForCommit: () => null,
  resetAfterCommit: schedule,
  shouldSetTextContent: () => false,
  createInstance(type, props) {
    validate(type, props);
    return { type, props, children: [] };
  },
  createTextInstance() {
    throw Error("Text children unsupported; use title/subtitle/markdown");
  },
  appendInitialChild: append,
  appendChild: append,
  appendChildToContainer: append,
  removeChild: remove,
  removeChildFromContainer: remove,
  insertBefore: insert,
  insertInContainerBefore: insert,
  finalizeInitialChildren: () => false,
  prepareUpdate: () => true,
  commitUpdate: (node, _update, type, _old, props) => {
    validate(type, props);
    node.props = props;
  },
  clearContainer: (node) => {
    node.children = [];
  },
  scheduleTimeout: setTimeout,
  cancelTimeout: clearTimeout,
  noTimeout: -1,
  supportsMicrotasks: true,
  scheduleMicrotask: queueMicrotask,
  getCurrentEventPriority: () => 16,
  detachDeletedInstance: () => {},
});

async function start(message) {
  extensionRoot = realpathSync(message.root || path.dirname(path.dirname(message.source)));
  const storageDir = message.storageDir || path.join(os.homedir(), ".local/share/x-cast/extension-storage");
  const assetsPath = path.join(extensionRoot, "assets");
  configureServices({
    request: rpc.request,
    emit,
    extensionId: message.extensionId || extensionRoot,
    storageDir,
    assetsPath,
    preferences: message.preferences || {},
    commandName: message.commandName || path.basename(message.source).split(".")[0],
    commandMode: message.commandMode || "view",
  });
  configurePresentation({ assetsPath, cacheDir: storageDir });
  const result = await build({
    entryPoints: [message.source],
    bundle: true,
    write: false,
    format: "esm",
    platform: "node",
    jsx: "automatic",
    logLevel: "silent",
    nodePaths: [path.join(path.dirname(here), "node_modules")],
    plugins: [
      {
        name: "local-api",
        setup(builder) {
          const bridge = (url, kind) =>
            kind === "require-call" ? { path: url, namespace: "xcast-cjs-bridge" } : { path: url, external: true };
          builder.onResolve({ filter: /^@(raycast|vicinae)\/api$/ }, ({ kind }) => bridge(import.meta.url, kind));
          builder.onResolve({ filter: /^react(?:\/.*)?$/ }, ({ path: name, kind }) =>
            bridge(pathToFileURL(require.resolve(name)).href, kind),
          );
          // Static ESM imports bridge CJS require calls without loading a second React.
          builder.onResolve({ filter: /^file:\/\//, namespace: "xcast-cjs-bridge" }, ({ path: url }) => ({
            path: url,
            external: true,
          }));
          builder.onLoad({ filter: /.*/, namespace: "xcast-cjs-bridge" }, ({ path: url }) => ({
            loader: "js",
            contents: `import * as api from ${JSON.stringify(url)};
              export * from ${JSON.stringify(url)}; export default api.default ?? api;`,
          }));
        },
      },
    ],
  });
  const entry = await import(
    `data:text/javascript;base64,${Buffer.from(result.outputFiles[0].text).toString("base64")}`
  );
  const Command = typeof entry.default === "function" ? entry.default : entry.default?.default;
  if (typeof Command !== "function") throw Error("Command must default-export a React component");
  if (message.commandMode === "no-view") {
    await Command({ arguments: message.arguments || {} });
    emit({ type: "complete" });
    return;
  }
  container = { children: [] };
  currentRoot = renderer.createContainer(container, 0, null, false, null, "", fatal, null);
  renderer.updateContainer(React.createElement(Command, { arguments: message.arguments || {} }), currentRoot, null);
}

async function main() {
  // Keep extension console output away from the JSONL protocol.
  console.log = console.info = console.warn = console.error = () => {};
  process.on("uncaughtException", fatal);
  process.on("unhandledRejection", fatal);
  let started = false;
  const lines = createInterface({ input: process.stdin });
  let commands = Promise.resolve();
  lines.on("line", (line) => {
    let message;
    try {
      if (Buffer.byteLength(line) > 262144) throw Error("Input frame too large");
      message = JSON.parse(line);
      if (message.type === "response") {
        rpc.receive(message);
        return;
      }
    } catch (error) {
      fatal(error);
      return;
    }
    commands = commands
      .then(async () => {
        if (message.type === "start" && !started) {
          started = true;
          await start(message);
        } else if (message.type === "action") {
          const callback = callbacks.get(message.id);
          if (!callback) throw Error("Expired action; refresh the extension view");
          await callback();
        } else if (message.type === "search") {
          if (throttled)
            await new Promise((resolve) => setTimeout(resolve, Math.max(0, 100 - (Date.now() - lastSearchAt))));
          lastSearchAt = Date.now();
          const next = text(message.query);
          const changed = next !== searchText || next !== displayedSearch;
          searchText = next;
          searchRevision = message.revision ?? searchRevision + 1;
          if (changed) {
            await searchCallback?.(searchText);
            schedule();
          }
        } else throw Error("Unknown protocol message");
        await new Promise(setImmediate);
        emit({ type: "done" });
      })
      .catch(fatal);
  });
  await new Promise((resolve) => lines.on("close", resolve));
  rpc.close();
  await commands;
  if (currentRoot) renderer.updateContainer(null, currentRoot, null);
  process.exit(0);
}
// No top-level await: the bundle imports this same module as its API.
if (process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url) main().catch(fatal);
