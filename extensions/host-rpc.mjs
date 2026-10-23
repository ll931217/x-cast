// Host requests have their own response path: awaiting a callback must not block replies.
import { randomUUID } from "node:crypto";

export function createHostRpc(emit, { timeout = 12000, limit = 64 } = {}) {
  const pending = new Map();
  return {
    request(method, args) {
      if (pending.size >= limit) return Promise.reject(Error("Too many pending host requests"));
      return new Promise((resolve, reject) => {
        const id = randomUUID();
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(Error("Host request timed out"));
        }, timeout);
        pending.set(id, { resolve, reject, timer });
        try {
          emit({ type: "request", id, method, args });
        } catch (error) {
          clearTimeout(timer);
          pending.delete(id);
          reject(error);
        }
      });
    },
    receive(frame) {
      if (frame?.type !== "response" || typeof frame.id !== "string" || typeof frame.ok !== "boolean")
        throw Error("Invalid host response");
      const request = pending.get(frame.id);
      if (!request) return false; // A late response to a timed-out request is harmless.
      clearTimeout(request.timer);
      pending.delete(frame.id);
      if (frame.ok) request.resolve(frame.data);
      else request.reject(Error(typeof frame.error === "string" ? frame.error : "Host operation failed"));
      return true;
    },
    close() {
      for (const request of pending.values()) {
        clearTimeout(request.timer);
        request.reject(Error("Extension host disconnected"));
      }
      pending.clear();
    },
  };
}
