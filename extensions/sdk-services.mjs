// Clean-room local services. The runtime supplies the host transport; no network SDK.
import { randomUUID } from "node:crypto";
import path from "node:path";
import { createCache, scalar, store, string, supportDirectory } from "./sdk-services-storage.mjs";

let context;
function configured() {
  if (!context) throw Error("SDK services have not been configured");
  return context;
}
function unsupported(name) {
  throw Error(`${name} is not supported by the local SDK`);
}
function optionsOnly(options, keys, name) {
  if (!options || typeof options !== "object" || Array.isArray(options)) throw new TypeError(`${name} needs options`);
  if (Object.keys(options).some((key) => !keys.includes(key))) unsupported(`${name} option`);
}
export function configureServices(options) {
  const { request, emit, extensionId, storageDir, assetsPath, preferences = {}, commandName, commandMode } = options;
  if (typeof request !== "function" || typeof emit !== "function") throw Error("Services require request and emit");
  string(extensionId, "Extension ID");
  if (!extensionId) throw Error("Extension ID cannot be empty");
  for (const value of [storageDir, assetsPath]) {
    if (!path.isAbsolute(string(value, "Service path"))) throw Error("Service paths must be absolute");
  }
  string(commandName, "Command name");
  if (!["view", "no-view"].includes(commandMode)) throw Error("Unsupported command mode");
  optionsOnly(preferences, Object.keys(preferences), "Preferences");
  if (Object.values(preferences).some((value) => !["string", "boolean"].includes(typeof value)))
    throw Error("Preferences must contain strings or booleans");
  context = {
    request,
    emit,
    extensionId,
    storageDir,
    assetsPath,
    commandName,
    commandMode,
    preferences: { ...preferences },
  };
}
export const environment = Object.freeze({
  get assetsPath() {
    return configured().assetsPath;
  },
  get supportPath() {
    // Kept aligned with the on-disk extension identity used by both storage APIs.
    return supportDirectory(configured());
  },
  get commandName() {
    return configured().commandName;
  },
  get commandMode() {
    return configured().commandMode;
  },
  get extensionName() {
    return configured().extensionId;
  },
  isDevelopment: false,
  platform: process.platform,
});
export const getPreferenceValues = () => ({ ...configured().preferences });
export const LocalStorage = Object.freeze({
  async getItem(key) {
    return store(configured(), "local").read().get(string(key, "Key"));
  },
  async setItem(key, value) {
    string(key, "Key");
    scalar(value);
    const storage = store(configured(), "local");
    const data = storage.read();
    data.set(key, value);
    storage.write(data);
  },
  async removeItem(key) {
    string(key, "Key");
    const storage = store(configured(), "local");
    const data = storage.read();
    if (data.delete(key)) storage.write(data);
  },
  async allItems() {
    return Object.fromEntries(store(configured(), "local").read());
  },
  async clear() {
    store(configured(), "local").clear();
  },
});
export const Cache = createCache(configured);
const call = (method, args) => configured().request(method, args);
function clipboardContent(content) {
  if (typeof content === "string") return { text: content };
  optionsOnly(content, ["text"], "Clipboard content");
  return { text: string(content.text, "Clipboard text") };
}
export const Clipboard = Object.freeze({
  async readText(options = {}) {
    optionsOnly(options, [], "Clipboard history/offset");
    return call("clipboard.readText", {});
  },
  async read(options = {}) {
    optionsOnly(options, [], "Clipboard history/offset");
    return call("clipboard.read", {});
  },
  async copy(content, options = {}) {
    optionsOnly(options, [], "Clipboard copy");
    return call("clipboard.copy", clipboardContent(content));
  },
  async clear() {
    return call("clipboard.clear", {});
  },
  async paste(content, options = {}) {
    optionsOnly(options, [], "Clipboard paste");
    return call("clipboard.paste", clipboardContent(content));
  },
});
export class Toast {
  static Style = Object.freeze({ Success: "success", Failure: "failure", Animated: "animated" });
  #state;
  #context;
  #visible = false;
  constructor(options) {
    optionsOnly(options, ["style", "title", "message"], "Toast (actions are unsupported)");
    this.#context = configured();
    this.#state = {
      type: "toast",
      id: randomUUID(),
      style: options.style ?? Toast.Style.Success,
      title: string(options.title, "Toast title"),
      message: string(options.message ?? "", "Toast message"),
    };
    if (!Object.values(Toast.Style).includes(this.#state.style)) throw Error("Unsupported toast style");
  }
  #update(key, value) {
    string(value, "Toast field");
    if (key === "style" && !Object.values(Toast.Style).includes(value)) throw Error("Unsupported toast style");
    this.#state[key] = value;
    if (this.#visible) this.#context.emit({ ...this.#state });
  }
  get title() {
    return this.#state.title;
  }
  set title(value) {
    this.#update("title", value);
  }
  get message() {
    return this.#state.message;
  }
  set message(value) {
    this.#update("message", value);
  }
  get style() {
    return this.#state.style;
  }
  set style(value) {
    this.#update("style", value);
  }
  set primaryAction(_value) {
    unsupported("Toast actions");
  }
  set secondaryAction(_value) {
    unsupported("Toast actions");
  }
  async show() {
    await this.#context.request("ui.toast", { ...this.#state });
    this.#visible = true;
  }
  async hide() {
    this.#context.emit({ type: "toast", id: this.#state.id, hide: true });
    this.#visible = false;
  }
}
export async function showToast(options, title, message) {
  const toast = new Toast(typeof options === "string" ? { style: options, title, message } : options);
  await toast.show();
  return toast;
}
export async function showHUD(text, options = {}) {
  optionsOnly(options, [], "HUD");
  return call("ui.hud", { text: string(text, "HUD text") });
}
export async function closeMainWindow(options = {}) {
  optionsOnly(options, [], "Close window");
  return call("ui.close", {});
}
export async function open(target, application) {
  if (application !== undefined) unsupported("Opening with a specific application");
  return call("open", { target: string(target, "Open target") });
}
export async function showInFinder() {
  unsupported("showInFinder");
}
export async function getSelectedText() {
  unsupported("getSelectedText");
}
