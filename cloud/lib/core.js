// core.js - the Vision Vest cloud relay. The Pico and the camera push here over HTTPS; the dashboard
// (public/index.html) reads it back. Everything is kept in the Vercel Runtime Cache, a key-value store
// shared by all function instances of one region. Nothing is stored for long: entries expire after an hour.
//
//   POST /api/pico?vest=ID   JSON {"packets": [...]}   the same packets the Pico sends over UDP
//   POST /api/cam?vest=ID    image/jpeg body            one camera frame (query: fps, rssi, sensor, ...)
//   POST /api/cam?vest=ID    JSON {"packets": [...]}   cam_hello / error packets
//   GET  /api/state?vest=ID&frame=N                     everything the dashboard needs (frame if newer than N)
//
// The Runtime Cache is not strictly consistent between function instances, so a read-modify-write can
// now and then lose a history point. The dashboard therefore also keeps its own history (by packet seq).
import { getCache } from "@vercel/functions";

export const VERSION = "1.0";
const TTL = 3600;                 // seconds
const HISTORY_S = 70;             // distance history kept for the chart
const LOG_MAX = 60;
const MAX_FRAME = 1_500_000;      // bytes; a VGA JPEG is about 20-40 kB
const VEST_RE = /^[A-Za-z0-9_-]{3,40}$/;

let cache = null;
const mem = new Map();            // fallback when the Runtime Cache is not available (local tests)
function store() {
  if (cache === null) {
    try { cache = process.env.VV_MEMORY_STORE ? false : getCache({ namespace: "vv" }); }
    catch { cache = false; }
  }
  if (cache) return cache;
  return {
    async get(k) { const e = mem.get(k); return e && e.exp > Date.now() ? structuredClone(e.v) : null; },
    async set(k, v, o) { mem.set(k, { v: structuredClone(v), exp: Date.now() + ((o && o.ttl) || TTL) * 1000 }); },
    async delete(k) { mem.delete(k); },
  };
}
const get = k => store().get(k);
const set = (k, v) => store().set(k, v, { ttl: TTL, name: "vision-vest" });

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Cache-Control": "no-store",
};
const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json", ...CORS } });
export const options = () => new Response(null, { status: 204, headers: CORS });

function vestOf(url) {
  const v = url.searchParams.get("vest") || "";
  return VEST_RE.test(v) ? v : null;
}
const badVest = () => json({ ok: false, error: "missing or bad ?vest= id (3-40 letters, digits, - or _)" }, 400);

async function addLog(vest, src, entries) {
  if (!entries.length) return;
  const key = `${vest}:log:${src}`;
  const log = (await get(key)) || [];
  log.push(...entries);
  await set(key, log.slice(-LOG_MAX));
}
const logEntry = (src, level, msg) => ({ t: Date.now() / 1000, level, src, msg: String(msg).slice(0, 300) });

// ------------------------------------------------------------------------------------------- Pico
export async function picoPost(request) {
  const url = new URL(request.url);
  const vest = vestOf(url);
  if (!vest) return badVest();
  let body;
  try { body = await request.json(); } catch { return json({ ok: false, error: "body is not JSON" }, 400); }
  const packets = Array.isArray(body) ? body : Array.isArray(body.packets) ? body.packets : [body];
  const now = Date.now();
  const key = `${vest}:pico`;
  const rec = (await get(key)) || { history: [], first: now, posts: 0 };
  const logs = [];
  if (!rec.last || now - rec.last > 5000) logs.push(logEntry("pico", "INFO", "Pico connected to the cloud"));
  for (const p of packets.slice(0, 50)) {
    if (!p || typeof p !== "object") continue;
    const v = p.values || {};
    if (p.type === "dist") {
      rec.dist = { ...v, ok: p.ok || {}, seq: p.seq, ts: p.ts };
      rec.dist_t = now;
      rec.history.push([now, v.dist_cm == null || (p.ok && p.ok.ultrasonic === false) ? null : Number(v.dist_cm), p.seq]);
    } else if (p.type === "hb") {
      rec.hb = { ...v, ok: p.ok || {} };
      rec.hb_t = now;
    } else if (p.type === "error") {
      logs.push(logEntry("pico", "WARNING", v.msg || "error"));
    }
  }
  const cut = now - HISTORY_S * 1000;
  rec.history = rec.history.filter(h => h[0] >= cut);
  rec.last = now;
  rec.posts = (rec.posts || 0) + 1;
  await set(key, rec);
  await addLog(vest, "pico", logs);
  return json({ type: "ack", ok: true, t: now, v: VERSION });
}

// ------------------------------------------------------------------------------------------- camera
export async function camPost(request) {
  const url = new URL(request.url);
  const vest = vestOf(url);
  if (!vest) return badVest();
  const ctype = (request.headers.get("content-type") || "").toLowerCase();
  const now = Date.now();
  const infoKey = `${vest}:cam`;
  const info = (await get(infoKey)) || { frames: 0, first: now };
  const logs = [];
  if (!info.last || now - info.last > 10000) logs.push(logEntry("cam", "INFO", "Camera connected to the cloud"));

  if (ctype.includes("application/json")) {
    let body;
    try { body = await request.json(); } catch { return json({ ok: false, error: "body is not JSON" }, 400); }
    const packets = Array.isArray(body.packets) ? body.packets : [body];
    for (const p of packets.slice(0, 20)) {
      if (p && p.type === "cam_hello") { info.hello = { ...(p.values || {}), ok: p.ok || {} }; info.hello_t = now; }
      else if (p && p.type === "error") logs.push(logEntry("cam", "WARNING", (p.values && p.values.msg) || "error"));
    }
  } else {
    const buf = new Uint8Array(await request.arrayBuffer());
    if (buf.length < 4 || buf[0] !== 0xff || buf[1] !== 0xd8) return json({ ok: false, error: "body is not a JPEG" }, 400);
    if (buf.length > MAX_FRAME) return json({ ok: false, error: "frame too large" }, 413);
    info.frames = (info.frames || 0) + 1;
    info.frame_t = now;
    info.frame_bytes = buf.length;
    const q = url.searchParams;
    for (const k of ["fps", "rssi", "sensor", "errors", "w", "h"]) if (q.has(k)) info[k] = q.get(k);
    await set(`${vest}:frame`, { seq: info.frames, t: now, jpeg: Buffer.from(buf).toString("base64") });
  }
  info.last = now;
  await set(infoKey, info);
  await addLog(vest, "cam", logs);
  return json({ type: "ack", ok: true, t: now, frame: info.frames });
}

// ------------------------------------------------------------------------------------------- dashboard
export async function stateGet(request) {
  const url = new URL(request.url);
  const vest = vestOf(url);
  if (!vest) return badVest();
  const have = Number(url.searchParams.get("frame") || 0);
  const [pico, cam, frame, lp, lc] = await Promise.all([
    get(`${vest}:pico`), get(`${vest}:cam`),
    url.searchParams.get("noframe") ? null : get(`${vest}:frame`),
    get(`${vest}:log:pico`), get(`${vest}:log:cam`),
  ]);
  const out = { ok: true, now: Date.now(), vest, v: VERSION, pico: pico || null, cam: cam || null, frame: null,
                log: [...(lp || []), ...(lc || [])].sort((a, b) => a.t - b.t).slice(-LOG_MAX) };
  if (frame && frame.seq !== have) out.frame = frame;
  return json(out);
}

export async function health() {
  return json({ ok: true, v: VERSION, store: store() === cache && cache ? "runtime-cache" : "memory" });
}
