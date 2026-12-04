// SPDX-License-Identifier: GPL-3.0-only
// Silverspot FORK-ONLY: Silverspot's own log intake, a Cloudflare Worker. BCD runs a Worker of its own at this path but does not publish it;
// this one was written for Silverspot (2026-11-29) from the app's side (LogUpload.swift, FeedbackUpload.swift) and BCD's checks
// (tests/host/check-log-upload.py, check-feedback.py, check-feedback-attach.py, check-bcd-screenshot.py).
//
//   POST /v1/logs       a scrubbed, gzip'ed session log (Send Log); answers {code}
//   POST /v1/feedback   Settings › Feedback: kind, text, build, ios, model and a log's code; answers {code}
//   POST /v1/shots      a screenshot sent with a log, JPEG, 160 KB at most; answers {code}
//   POST /v1/compat     Silverspot (2026-12-04, brief X1): an opt-in compatibility report (Steam App ID, build, device model, iOS,
//                       app build, a hash of the game's settings, gameplay reached, average fps, minutes); answers {code}
//   GET /v1/compat/<id> the reports of one Steam App ID, by device model: {game, models: [{model, reports, reached, fps}]}
//   /v1/admin/...       list, get and delete for tools/pull-logs.py, behind the pull key (the PULL_KEY secret, set with
//                       `wrangler secret put PULL_KEY`)
//
// The app's X-BCD-Intake header gates every upload, and one rate limit (RL) per address is checked before a body is read. Codes
// are six Crockford base-32 characters (no I, L, O or U). Nothing that names a person is stored: the app scrubs a log before it
// goes, and the stored metadata is the build, the game, the device model, the iOS version and the kind. An hourly trim keeps the
// bucket under its budget, oldest first.

export const INTAKE = "madeira-bcd/2";
export const MAX_LOG_BYTES = 25 * 1024 * 1024;
export const MAX_FEEDBACK_BYTES = 20 * 1024;
export const FEEDBACK_TEXT_MAX = 4000;
export const FEEDBACK_KINDS = ["bug", "idea", "other"];
const FEEDBACK_FIELDS = ["kind", "text", "build", "ios", "model", "log"];
export const MAX_SHOT_BYTES = 160 * 1024;
const SHOT_META = ["build", "game", "device", "os", "kind", "log"];
const LOG_META = ["build", "game", "device", "os", "kind"];
export const BUDGET_BYTES = 8 * 1024 * 1024 * 1024;
export const TRIM_TO_BYTES = 7 * 1024 * 1024 * 1024;
export const SHOT_BUDGET_BYTES = 1024 * 1024 * 1024;
export const SHOT_TRIM_TO_BYTES = 900 * 1024 * 1024;
export const MAX_COMPAT_BYTES = 1024;
export const COMPAT_BUDGET_BYTES = 200 * 1024 * 1024;
export const COMPAT_TRIM_TO_BYTES = 180 * 1024 * 1024;
const COMPAT_FIELDS = ["game", "build", "model", "ios", "app", "settings", "reached", "fps", "minutes"];
const COMPAT_READ_MAX = 300;   // the newest reports of a game read for its summary
const ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const CODE = /^[0-9A-HJKMNP-TV-Z]{6}$/;

export function code() {
  const bytes = new Uint8Array(6);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => ALPHABET[b & 31]).join("");
}

export function day(now) {
  return new Date(now).toISOString().slice(0, 10);
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

/// The body, or null when it is (or says it is) longer than `max` bytes.
async function readLimited(request, max) {
  const declared = Number(request.headers.get("content-length") || "0");
  if (declared > max) return null;
  if (!request.body) return new Uint8Array(0);
  const reader = request.body.getReader();
  const parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > max) {
      await reader.cancel().catch(() => {});
      return null;
    }
    parts.push(value);
  }
  const out = new Uint8Array(size);
  let at = 0;
  for (const p of parts) {
    out.set(p, at);
    at += p.byteLength;
  }
  return out;
}

/// The known metadata from the app's X-Madeira-* headers: short printable values only.
function metadata(request, names) {
  const meta = {};
  for (const name of names) {
    const value = request.headers.get("x-madeira-" + name);
    if (value === null) continue;
    const clean = value.replace(/[\u0000-\u001f\u007f-\u009f]/g, "").slice(0, 120);
    if (clean) meta[name] = clean;
  }
  return meta;
}

/// A key no object has yet, under prefix/<day>/<code><suffix>.
async function freshKey(env, prefix, now, suffix) {
  for (let i = 0; i < 8; i++) {
    const c = code();
    const key = `${prefix}${day(now)}/${c}${suffix}`;
    if (!(await env.LOGS.head(key))) return { c, key };
  }
  return null;
}

// POST /v1/logs
async function intake(request, env, now) {
  if (request.headers.get("x-bcd-intake") !== INTAKE) return json({ error: "not the app" }, 403);
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (env.RL) {
    const { success } = await env.RL.limit({ key: ip });
    if (!success) return json({ error: "too many uploads; try again in a minute" }, 429);
  }
  const body = await readLimited(request, MAX_LOG_BYTES);
  if (body === null) return json({ error: "the log is too large" }, 413);
  if (body.length < 18 || body[0] !== 0x1f || body[1] !== 0x8b) return json({ error: "not a gzip stream" }, 400);
  const fresh = await freshKey(env, "logs/", now, ".gz");
  if (!fresh) return json({ error: "try again" }, 503);
  await env.LOGS.put(fresh.key, body, {
    httpMetadata: { contentType: "application/gzip" },
    customMetadata: { ...metadata(request, LOG_META), received: new Date(now).toISOString() },
  });
  return json({ code: fresh.c });
}

// POST /v1/feedback
async function feedback(request, env, now) {
  if (request.headers.get("x-bcd-intake") !== INTAKE) return json({ error: "not the app" }, 403);
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (env.RL) {
    const { success } = await env.RL.limit({ key: ip });
    if (!success) return json({ error: "too many messages; try again in a minute" }, 429);
  }
  const raw = await readLimited(request, MAX_FEEDBACK_BYTES);
  if (raw === null) return json({ error: "the message is too long" }, 413);
  let body;
  try {
    body = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw));
  } catch {
    return json({ error: "not a message" }, 400);
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) return json({ error: "not a message" }, 400);
  if (Object.keys(body).some((k) => !FEEDBACK_FIELDS.includes(k))) return json({ error: "unknown field" }, 400);
  if (!FEEDBACK_KINDS.includes(body.kind)) return json({ error: "unknown kind" }, 400);
  if (typeof body.text !== "string" || !body.text.trim()) return json({ error: "nothing to say" }, 400);
  if ([...body.text].length > FEEDBACK_TEXT_MAX) return json({ error: "the message is too long" }, 413);
  for (const f of ["build", "ios", "model"]) {
    if (typeof body[f] !== "string" || body[f].length > 40) return json({ error: "bad " + f }, 400);
  }
  if (Object.hasOwn(body, "log") && (typeof body.log !== "string" || !/^[0-9A-HJKMNP-TV-Z]{6}$/.test(body.log))) return json({ error: "bad log code" }, 400);
  for (let i = 0; i < 8; i++) {
    const c = code();
    const key = `feedback/${day(now)}/${c}.json`;
    if (await env.LOGS.head(key)) continue;   // an existing key is never written over
    const record = { code: c, received: new Date(now).toISOString(), kind: body.kind, text: body.text, build: body.build, ios: body.ios, model: body.model };
    if (Object.hasOwn(body, "log")) record.log = body.log;
    await env.LOGS.put(key, JSON.stringify(record), { httpMetadata: { contentType: "application/json" } });
    return json({ code: c });
  }
  return json({ error: "try again" }, 503);
}

// POST /v1/compat (brief X1): nothing that names a person: a Steam App ID, its build, the device model, versions, a hash, numbers.
export function compatRecord(body) {
  if (typeof body !== "object" || body === null || Array.isArray(body)) return null;
  if (Object.keys(body).some((k) => !COMPAT_FIELDS.includes(k))) return null;
  const { game, build, model, ios, app, settings, reached, fps, minutes } = body;
  if (!Number.isInteger(game) || game <= 0 || game > 99999999) return null;
  if (build !== undefined && (!Number.isInteger(build) || build < 0 || build > 999999999)) return null;
  if (typeof model !== "string" || !/^(iPhone|iPad|iPod)\d{1,3},\d{1,3}$/.test(model)) return null;
  if (typeof ios !== "string" || !/^\d{2}(\.\d{1,2}){0,2}$/.test(ios)) return null;
  if (typeof app !== "string" || !/^[0-9A-Za-z.\-]{1,24}$/.test(app)) return null;
  if (typeof settings !== "string" || !/^[0-9a-f]{16}$/.test(settings)) return null;
  if (typeof reached !== "boolean") return null;
  if (typeof fps !== "number" || !Number.isFinite(fps) || fps < 0 || fps > 240) return null;
  if (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440) return null;
  const r = { game, model, ios, app, settings, reached, fps: Math.round(fps * 10) / 10, minutes };
  if (build !== undefined) r.build = build;
  return r;
}

async function compat(request, env, now) {
  if (request.headers.get("x-bcd-intake") !== INTAKE) return json({ error: "not the app" }, 403);
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (env.RL) {
    const { success } = await env.RL.limit({ key: ip });
    if (!success) return json({ error: "too many reports; try again in a minute" }, 429);
  }
  const raw = await readLimited(request, MAX_COMPAT_BYTES);
  if (raw === null) return json({ error: "the report is too long" }, 413);
  let body;
  try {
    body = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw));
  } catch {
    return json({ error: "not a report" }, 400);
  }
  const record = compatRecord(body);
  if (!record) return json({ error: "not a report" }, 400);
  for (let i = 0; i < 8; i++) {
    const c = code();
    const key = `compat/${record.game}/${day(now)}/${c}.json`;
    if (await env.LOGS.head(key)) continue;
    await env.LOGS.put(key, JSON.stringify({ ...record, received: new Date(now).toISOString() }),
                       { httpMetadata: { contentType: "application/json" } });
    return json({ code: c });
  }
  return json({ error: "try again" }, 503);
}

/// The summary of one game's reports: per device model, how many, how many reached gameplay, and the median fps of those that did.
export function compatSummary(game, records) {
  const by = new Map();
  for (const r of records) {
    const m = by.get(r.model) || { model: r.model, reports: 0, reached: 0, fpsList: [] };
    m.reports++;
    if (r.reached) { m.reached++; m.fpsList.push(r.fps); }
    by.set(r.model, m);
  }
  const models = [...by.values()].map((m) => {
    const f = m.fpsList.sort((a, b) => a - b);
    return { model: m.model, reports: m.reports, reached: m.reached, fps: f.length ? f[Math.floor(f.length / 2)] : null };
  }).sort((a, b) => b.reports - a.reports || a.model.localeCompare(b.model));
  return { game, models };
}

async function compatRead(env, game) {
  if (!/^\d{1,8}$/.test(game)) return json({ error: "not a game" }, 400);
  const prefix = `compat/${game}/`;
  const all = [];
  let cursor;
  do {
    const page = await env.LOGS.list({ prefix, cursor, limit: 1000 });
    all.push(...page.objects);
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor && all.length < 5000);
  all.sort((a, b) => (a.key < b.key ? 1 : -1));   // newest day first
  const records = [];
  for (const o of all.slice(0, COMPAT_READ_MAX)) {
    const object = await env.LOGS.get(o.key);
    if (!object) continue;
    try {
      const r = JSON.parse(new TextDecoder().decode(await new Response(object.body).arrayBuffer()));
      if (compatRecord({ game: r.game, build: r.build, model: r.model, ios: r.ios, app: r.app, settings: r.settings, reached: r.reached, fps: r.fps, minutes: r.minutes })) records.push(r);
    } catch { /* a damaged object is skipped */ }
  }
  return new Response(JSON.stringify(compatSummary(Number(game), records)),
                      { headers: { "content-type": "application/json", "cache-control": "public, max-age=3600" } });
}

// POST /v1/shots
async function shots(request, env, now) {
  if (request.headers.get("x-bcd-intake") !== INTAKE) return json({ error: "not the app" }, 403);
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (env.RL) {
    const { success } = await env.RL.limit({ key: ip });
    if (!success) return json({ error: "too many uploads; try again in a minute" }, 429);
  }
  const body = await readLimited(request, MAX_SHOT_BYTES);
  if (body === null) return json({ error: "the picture is too large" }, 413);
  const n = body.length;
  if (n < 4 || body[0] !== 0xff || body[1] !== 0xd8 || body[2] !== 0xff || body[n - 2] !== 0xff || body[n - 1] !== 0xd9) {
    return json({ error: "not a whole JPEG" }, 400);
  }
  const meta = metadata(request, SHOT_META);
  if (meta.log !== undefined && !CODE.test(meta.log)) delete meta.log;
  const fresh = await freshKey(env, "shots/", now, ".jpg");
  if (!fresh) return json({ error: "try again" }, 503);
  await env.LOGS.put(fresh.key, body, {
    httpMetadata: { contentType: "image/jpeg" },
    customMetadata: { ...meta, received: new Date(now).toISOString() },
  });
  return json({ code: fresh.c });
}

// The pull key, compared in constant time.
function authorized(request, env) {
  const key = env.PULL_KEY;
  if (typeof key !== "string" || key.length < 32) return false;
  const given = request.headers.get("authorization") || "";
  const want = "Bearer " + key;
  if (given.length !== want.length) return false;
  let diff = 0;
  for (let i = 0; i < want.length; i++) diff |= given.charCodeAt(i) ^ want.charCodeAt(i);
  return diff === 0;
}

function safeKey(key, prefix) {
  return typeof key === "string" && key.startsWith(prefix) && !key.includes("..") && key.length < 200;
}

async function list(env, prefix, cursor) {
  const page = await env.LOGS.list({ prefix, cursor: cursor || undefined, include: ["customMetadata"], limit: 1000 });
  return {
    objects: page.objects.map((o) => ({ key: o.key, size: o.size, uploaded: o.uploaded, meta: o.customMetadata || {} })),
    cursor: page.truncated ? page.cursor : null,
  };
}

async function adminObjects(request, env, url, base, prefix) {
  const key = url.searchParams.get("key");
  if (request.method === "GET" && url.pathname === base + "list") return json(await list(env, prefix, url.searchParams.get("cursor")));
  if (request.method === "GET" && url.pathname === base + "get") {
    if (!safeKey(key, prefix)) return json({ error: "bad key" }, 400);
    const object = await env.LOGS.get(key);
    if (!object) return json({ error: "not found" }, 404);
    return new Response(object.body, { headers: { "content-type": object.httpMetadata?.contentType || "application/octet-stream" } });
  }
  if (request.method === "POST" && url.pathname === base + "delete") {
    if (!safeKey(key, prefix)) return json({ error: "bad key" }, 400);
    await env.LOGS.delete(key);
    return json({ deleted: true });
  }
  return json({ error: "not found" }, 404);
}

// The logs' admin routes: /v1/admin/list, /v1/admin/get, /v1/admin/delete.
async function adminLogs(request, env, url) {
  const prefix = "logs/";
  return adminObjects(request, env, url, "/v1/admin/", prefix);
}

// Feedback's own admin routes: "/v1/admin/feedback/list", "/v1/admin/feedback/get", "/v1/admin/feedback/delete".
async function adminFeedback(request, env, url) {
  if (url.pathname === "/v1/admin/feedback/list" || url.pathname === "/v1/admin/feedback/get" || url.pathname === "/v1/admin/feedback/delete") {
    return adminObjects(request, env, url, "/v1/admin/feedback/", "feedback/");
  }
  return json({ error: "not found" }, 404);
}

// The screenshots' own admin routes: /v1/admin/shots/list, get, delete.
async function adminShots(request, env, url) {
  return adminObjects(request, env, url, "/v1/admin/shots/", "shots/");
}

/// Keeps the objects under `prefix` at most `budget` bytes: past it, the oldest go until `trimTo` bytes are left.
export async function trim(env, budget, trimTo, prefix) {
  const all = [];
  let cursor;
  do {
    const page = await env.LOGS.list({ prefix, cursor, limit: 1000 });
    all.push(...page.objects);
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  let total = all.reduce((s, o) => s + o.size, 0);
  if (total <= budget) return 0;
  all.sort((a, b) => new Date(a.uploaded) - new Date(b.uploaded));
  let removed = 0;
  for (const o of all) {
    if (total <= trimTo) break;
    await env.LOGS.delete(o.key);
    total -= o.size;
    removed++;
  }
  return removed;
}

export default {
  async fetch(request, env, ctx, now = Date.now()) {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname === "/v1/logs") return intake(request, env, now);
    if (request.method === "POST" && url.pathname === "/v1/feedback") return feedback(request, env, now);
    // POST /v1/shots
    if (request.method === "POST" && url.pathname === "/v1/shots") return shots(request, env, now);
    if (request.method === "POST" && url.pathname === "/v1/compat") return compat(request, env, now);
    if (request.method === "GET" && url.pathname.startsWith("/v1/compat/")) return compatRead(env, url.pathname.slice("/v1/compat/".length));
    if (url.pathname.startsWith("/v1/admin/")) {
      if (!authorized(request, env)) return json({ error: "unauthorized" }, 401);
      if (url.pathname.startsWith("/v1/admin/feedback/")) return adminFeedback(request, env, url);
      if (url.pathname.startsWith("/v1/admin/shots/")) return adminShots(request, env, url);
      return adminLogs(request, env, url);
    }
    return json({ error: "not found" }, 404);
  },

  // Hourly (wrangler.toml): the bucket's budgets, logs and pictures apart.
  async scheduled(event, env, ctx) {
    await trim(env, BUDGET_BYTES, TRIM_TO_BYTES, "logs/");
    await trim(env, SHOT_BUDGET_BYTES, SHOT_TRIM_TO_BYTES, "shots/");
    await trim(env, COMPAT_BUDGET_BYTES, COMPAT_TRIM_TO_BYTES, "compat/");
  },
};
