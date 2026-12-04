// SPDX-License-Identifier: GPL-3.0-only
// Silverspot FORK-ONLY: tests of Silverspot's log intake (worker.js) under node's own test runner: `node --test bcd-logs/worker/worker.test.mjs`.
// A Map stands in for the R2 bucket and a counter for the rate limit; nothing is contacted.
import test from "node:test";
import assert from "node:assert/strict";
import { gzipSync } from "node:zlib";
import worker, { INTAKE, MAX_SHOT_BYTES, MAX_FEEDBACK_BYTES, FEEDBACK_TEXT_MAX, trim } from "./worker.js";

const NOW = Date.UTC(2026, 10, 29, 12, 0, 0);
const KEY = "k".repeat(40);

function bucket() {
  const store = new Map();
  return {
    store,
    async head(key) { return store.has(key) ? { key } : null; },
    async put(key, value, opts = {}) {
      const bytes = typeof value === "string" ? new TextEncoder().encode(value) : new Uint8Array(value);
      store.set(key, { bytes, meta: opts.customMetadata || {}, type: opts.httpMetadata?.contentType, uploaded: new Date(NOW + store.size * 1000) });
    },
    async get(key) {
      const o = store.get(key);
      return o ? { body: o.bytes, httpMetadata: { contentType: o.type } } : null;
    },
    async delete(key) { store.delete(key); },
    async list({ prefix = "" } = {}) {
      const objects = [...store.entries()].filter(([k]) => k.startsWith(prefix))
        .map(([key, o]) => ({ key, size: o.bytes.length, uploaded: o.uploaded, customMetadata: o.meta }));
      return { objects, truncated: false };
    },
  };
}

function env(limit = 100) {
  let used = 0;
  return { LOGS: bucket(), PULL_KEY: KEY, RL: { async limit() { used++; return { success: used <= limit }; } } };
}

function post(path, body, headers = {}) {
  return new Request("https://x.test" + path, { method: "POST", body, headers: { "x-bcd-intake": INTAKE, ...headers } });
}

const call = (e, req) => worker.fetch(req, e, {}, NOW);
const jpeg = (n = 400) => new Uint8Array([0xff, 0xd8, 0xff, ...new Array(n).fill(0x11), 0xff, 0xd9]);

test("a log is stored under logs/<day>/<code>.gz with its metadata, and its code comes back", async () => {
  const e = env();
  const res = await call(e, post("/v1/logs", gzipSync("line one\n"), { "x-madeira-build": "721", "x-madeira-game": "x.exe", "x-madeira-name": "Ali" }));
  assert.equal(res.status, 200);
  const { code } = await res.json();
  assert.match(code, /^[0-9A-HJKMNP-TV-Z]{6}$/);
  const o = e.LOGS.store.get(`logs/2026-11-29/${code}.gz`);
  assert.ok(o);
  assert.equal(o.meta.build, "721");
  assert.equal(o.meta.game, "x.exe");
  assert.equal(o.meta.name, undefined);
});

test("without the app's header nothing is read or stored", async () => {
  const e = env();
  const res = await call(e, new Request("https://x.test/v1/logs", { method: "POST", body: gzipSync("x") }));
  assert.equal(res.status, 403);
  assert.equal(e.LOGS.store.size, 0);
});

test("the rate limit answers 429 before the body is read", async () => {
  const e = env(0);
  const res = await call(e, post("/v1/logs", gzipSync("x")));
  assert.equal(res.status, 429);
  assert.equal(e.LOGS.store.size, 0);
});

test("a log that is not gzip is refused", async () => {
  const e = env();
  assert.equal((await call(e, post("/v1/logs", "plain text, not gzip at all"))).status, 400);
});

test("feedback is stored under feedback/<day>/<code>.json with the received time", async () => {
  const e = env();
  const body = JSON.stringify({ kind: "bug", text: "It crashes.\nOn the map.", build: "721", ios: "26.1", model: "iPhone18,2", log: "K7Q2MX" });
  const res = await call(e, post("/v1/feedback", body));
  assert.equal(res.status, 200);
  const { code } = await res.json();
  const kept = JSON.parse(new TextDecoder().decode(e.LOGS.store.get(`feedback/2026-11-29/${code}.json`).bytes));
  assert.equal(kept.text, "It crashes.\nOn the map.");
  assert.equal(kept.log, "K7Q2MX");
  assert.equal(kept.received, new Date(NOW).toISOString());
});

test("feedback: an unknown field, kind or log code, empty or long text, or a big body is refused", async () => {
  const e = env();
  const base = { kind: "idea", text: "x", build: "1", ios: "26", model: "iPhone18,2" };
  for (const bad of [{ ...base, name: "Ali" }, { ...base, kind: "crash" }, { ...base, log: "k7q2mx" }, { ...base, log: "K7Q2MU" }, { ...base, text: "  " },
                     { ...base, text: "x".repeat(FEEDBACK_TEXT_MAX + 1) }]) {
    const res = await call(e, post("/v1/feedback", JSON.stringify(bad)));
    assert.ok(res.status === 400 || res.status === 413, JSON.stringify(bad).slice(0, 60));
  }
  const big = await call(e, post("/v1/feedback", JSON.stringify({ ...base, text: "é".repeat(MAX_FEEDBACK_BYTES) })));
  assert.equal(big.status, 413);
  assert.equal(e.LOGS.store.size, 0);
});

test("feedback: 4000 emoji are taken (characters, not bytes)", async () => {
  const e = env();
  const res = await call(e, post("/v1/feedback", JSON.stringify({ kind: "other", text: "\u{1F600}".repeat(FEEDBACK_TEXT_MAX), build: "1", ios: "26", model: "x" })));
  assert.equal(res.status, 200);
});

test("a screenshot is stored under shots/<day>/<code>.jpg with known metadata only", async () => {
  const e = env();
  const res = await call(e, post("/v1/shots", jpeg(), { "x-madeira-log": "K7Q2MX", "x-madeira-kind": "screenshot", "x-madeira-user": "x" }));
  assert.equal(res.status, 200);
  const { code } = await res.json();
  const o = e.LOGS.store.get(`shots/2026-11-29/${code}.jpg`);
  assert.equal(o.meta.log, "K7Q2MX");
  assert.equal(o.meta.user, undefined);
});

test("a screenshot that is not a whole JPEG, or too large, is refused", async () => {
  const e = env();
  assert.equal((await call(e, post("/v1/shots", jpeg().slice(0, 200)))).status, 400);
  assert.equal((await call(e, post("/v1/shots", jpeg(MAX_SHOT_BYTES)))).status, 413);
  assert.equal(e.LOGS.store.size, 0);
});

test("the admin routes need the pull key, and keep logs, feedback and pictures apart", async () => {
  const e = env();
  const log = await (await call(e, post("/v1/logs", gzipSync("x")))).json();
  await call(e, post("/v1/feedback", JSON.stringify({ kind: "idea", text: "x", build: "1", ios: "26", model: "x" })));
  assert.equal((await call(e, new Request("https://x.test/v1/admin/list"))).status, 401);
  const auth = { authorization: "Bearer " + KEY };
  const logs = await (await call(e, new Request("https://x.test/v1/admin/list", { headers: auth }))).json();
  assert.equal(logs.objects.length, 1);
  assert.equal(logs.objects[0].key, `logs/2026-11-29/${log.code}.gz`);
  const fb = await (await call(e, new Request("https://x.test/v1/admin/feedback/list", { headers: auth }))).json();
  assert.equal(fb.objects.length, 1);
  const wrong = await call(e, new Request("https://x.test/v1/admin/feedback/get?key=" + encodeURIComponent(logs.objects[0].key), { headers: auth }));
  assert.equal(wrong.status, 400);
  const got = await call(e, new Request("https://x.test/v1/admin/get?key=" + encodeURIComponent(logs.objects[0].key), { headers: auth }));
  assert.equal(got.status, 200);
  const del = await call(e, new Request("https://x.test/v1/admin/delete?key=" + encodeURIComponent(logs.objects[0].key), { method: "POST", headers: auth }));
  assert.equal(del.status, 200);
  assert.equal(e.LOGS.store.size, 1);
});

test("the hourly trim removes the oldest past the budget, under its own prefix only", async () => {
  const e = env();
  for (let i = 0; i < 5; i++) await e.LOGS.put(`shots/2026-11-29/A${i}.jpg`, new Uint8Array(100));
  await e.LOGS.put("logs/2026-11-29/B.gz", new Uint8Array(1000));
  const removed = await trim(e, 300, 200, "shots/");
  assert.equal(removed, 3);
  assert.ok(e.LOGS.store.has("shots/2026-11-29/A4.jpg") && !e.LOGS.store.has("shots/2026-11-29/A0.jpg"));
  assert.ok(e.LOGS.store.has("logs/2026-11-29/B.gz"));
});

// Silverspot (2026-12-04): compatibility reports (brief X1).
const report = (o = {}) => JSON.stringify({ game: 620, build: 1234, model: "iPhone17,1", ios: "26.2", app: "740", settings: "0123456789abcdef",
                                            reached: true, fps: 44.6, minutes: 12, ...o });

test("a compatibility report is stored under compat/<app>/<day>/<code>.json and summed per device model", async () => {
  const e = env();
  for (const r of [report(), report({ fps: 50 }), report({ model: "iPad16,3", reached: false, fps: 0 })]) {
    assert.equal((await call(e, post("/v1/compat", r))).status, 200);
  }
  assert.equal([...e.LOGS.store.keys()].filter((k) => k.startsWith("compat/620/2026-11-29/")).length, 3);
  const res = await call(e, new Request("https://x.test/v1/compat/620"));
  assert.equal(res.status, 200);
  const s = await res.json();
  assert.equal(s.game, 620);
  assert.deepEqual(s.models[0], { model: "iPhone17,1", reports: 2, reached: 2, fps: 50 });
  assert.deepEqual(s.models[1], { model: "iPad16,3", reports: 1, reached: 0, fps: null });
});

test("a report with anything that could name a person, or out of range, is refused", async () => {
  const e = env();
  for (const bad of [report({ steamid: "765611" }), report({ model: "Ali's iPhone" }), report({ fps: 999 }), report({ minutes: 0 }),
                     report({ game: "620" }), report({ settings: "C:/Users/ali" }), "not json"]) {
    assert.equal((await call(e, post("/v1/compat", bad))).status, 400, bad);
  }
  assert.equal((await call(e, new Request("https://x.test/v1/compat", { method: "POST", body: report() }))).status, 403);
  assert.equal(e.LOGS.store.size, 0);
  assert.equal((await call(e, new Request("https://x.test/v1/compat/abc"))).status, 400);
});
