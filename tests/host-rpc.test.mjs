import assert from "node:assert/strict";
import test from "node:test";
import { createHostRpc } from "../extensions/host-rpc.mjs";

test("responses can resolve out of order while callers are awaiting", async () => {
  const frames = [];
  const rpc = createHostRpc((frame) => frames.push(frame));
  const first = rpc.request("clipboard.readText", {});
  const second = rpc.request("ui.close", {});
  rpc.receive({ type: "response", id: frames[1].id, ok: true, data: null });
  rpc.receive({ type: "response", id: frames[0].id, ok: true, data: "hello" });
  assert.equal(await first, "hello");
  assert.equal(await second, null);
  assert.equal(rpc.receive({ type: "response", id: frames[0].id, ok: true }), false);
});

test("errors, disconnects and timeouts reject rather than pretend success", async () => {
  const frames = [];
  const rpc = createHostRpc((frame) => frames.push(frame), { timeout: 10, limit: 1 });
  const first = rpc.request("clipboard.paste", {});
  await assert.rejects(rpc.request("other", {}), /Too many/);
  rpc.receive({ type: "response", id: frames[0].id, ok: false, error: "Unavailable" });
  await assert.rejects(first, /Unavailable/);
  await assert.rejects(rpc.request("slow", {}), /timed out/);
  const closing = rpc.request("closing", {});
  rpc.close();
  await assert.rejects(closing, /disconnected/);
});

test("malformed responses and transport failure are contained", async () => {
  const rpc = createHostRpc(() => {
    throw Error("Transport closed");
  });
  await assert.rejects(rpc.request("x", {}), /Transport closed/);
  assert.throws(() => rpc.receive({ type: "response", id: "x", ok: "true" }), /Invalid/);
  assert.throws(() => rpc.receive(null), /Invalid/);
  rpc.close();
});
