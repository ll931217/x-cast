import { createHash, randomUUID } from "node:crypto";
import {
  closeSync,
  fsyncSync,
  mkdirSync,
  openSync,
  readFileSync,
  renameSync,
  statSync,
  unlinkSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";

export const MAX_BYTES = 10 * 1024 * 1024;
const digest = (value) => createHash("sha256").update(value).digest("hex");
export function supportDirectory(context) {
  const directory = path.join(context.storageDir, digest(context.extensionId));
  try {
    mkdirSync(directory, { recursive: true, mode: 0o700 });
  } catch {
    throw Error("Unable to create extension support directory");
  }
  return directory;
}
export function string(value, label = "Value") {
  if (typeof value !== "string") throw new TypeError(`${label} must be a string`);
  return value;
}
export function scalar(value) {
  if (!["string", "number", "boolean"].includes(typeof value) || (typeof value === "number" && !Number.isFinite(value)))
    throw new TypeError("LocalStorage values must be strings, finite numbers or booleans");
  return value;
}

// Length-delimited identities cannot collide through separators or path traversal.
export function store(context, kind, namespace = "") {
  const directory = path.join(context.storageDir, digest(context.extensionId));
  const file = path.join(directory, `${digest(JSON.stringify([kind, namespace]))}.json`);
  return {
    read() {
      try {
        if (statSync(file).size > MAX_BYTES) throw Error("oversize");
        const parsed = JSON.parse(readFileSync(file, "utf8"));
        if (!Array.isArray(parsed) || parsed.some((pair) => !Array.isArray(pair) || pair.length !== 2)) throw Error();
        const result = new Map();
        for (const [key, value] of parsed) {
          string(key);
          if (result.has(key)) throw Error();
          if (kind === "cache") string(value);
          else scalar(value);
          result.set(key, value);
        }
        return result;
      } catch (error) {
        if (error.code === "ENOENT") return new Map();
        throw Error("Extension storage is unreadable or corrupt");
      }
    },
    write(data) {
      const content = JSON.stringify([...data]);
      if (Buffer.byteLength(content) > MAX_BYTES) throw Error("Extension storage exceeds 10 MiB");
      const temporary = `${file}.${randomUUID()}.tmp`;
      let descriptor;
      try {
        mkdirSync(directory, { recursive: true, mode: 0o700 });
        descriptor = openSync(temporary, "wx", 0o600);
        writeFileSync(descriptor, content);
        fsyncSync(descriptor);
        closeSync(descriptor);
        descriptor = undefined;
        renameSync(temporary, file);
      } catch {
        // Preserve a sanitized primary error even if closing/cleanup also fails.
        try {
          if (descriptor !== undefined) closeSync(descriptor);
        } catch {}
        try {
          unlinkSync(temporary);
        } catch {}
        throw Error("Unable to persist extension storage");
      }
    },
    clear() {
      try {
        unlinkSync(file);
      } catch (error) {
        if (error.code !== "ENOENT") throw Error("Unable to clear extension storage");
      }
    },
  };
}

export function createCache(getContext) {
  return class Cache {
    constructor(options = {}) {
      if (Object.keys(options).some((key) => !["namespace", "capacity"].includes(key)))
        throw Error("Unsupported Cache option");
      this.namespace = string(options.namespace ?? "", "Namespace");
      this.capacity = options.capacity ?? MAX_BYTES;
      if (!Number.isSafeInteger(this.capacity) || this.capacity < 1 || this.capacity > MAX_BYTES)
        throw Error("Cache capacity must be 1 through 10485760 bytes");
    }
    get storage() {
      return store(getContext(), "cache", this.namespace);
    }
    get isEmpty() {
      return this.storage.read().size === 0;
    }
    get(key) {
      string(key, "Key");
      const data = this.storage.read();
      if (!data.has(key)) return undefined;
      const value = data.get(key);
      data.delete(key);
      data.set(key, value);
      this.storage.write(data);
      return value;
    }
    set(key, value) {
      string(key, "Key");
      string(value);
      const bytes = (entries) => [...entries].reduce((size, [k, v]) => size + Buffer.byteLength(k + v), 0);
      if (bytes([[key, value]]) > this.capacity) throw Error("Cache entry exceeds capacity");
      const data = this.storage.read();
      data.delete(key);
      data.set(key, value);
      while (bytes(data) > this.capacity) data.delete(data.keys().next().value);
      this.storage.write(data);
    }
    remove(key) {
      string(key, "Key");
      const data = this.storage.read();
      const removed = data.delete(key);
      if (removed) this.storage.write(data);
      return removed;
    }
    clear() {
      this.storage.clear();
    }
  };
}
