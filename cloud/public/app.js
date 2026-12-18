// app.js - Vision Vest cloud dashboard. Does in the browser what laptop/app.py does on the laptop:
//   picture (vest camera via the cloud, this device's camera, or a demo) -> YOLO11n -> zones
//   + the Pico's ultrasonic distance (via the cloud) -> navigation rules (nav.js) -> spoken command.
import { S, ZONES, decide, CommandFilter, decodeYolo, COCO } from "./nav.js";
import { Voice } from "./voice.js";

const $ = id => document.getElementById(id);
const MAX_CM = 300;
const POLL_MS = 250;
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmtTime = s => { s = Math.floor(s); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour12: false });
const setDot = (el, cls) => { el.className = "dot " + (cls || ""); };
const VEST_RE = /^[A-Za-z0-9_-]{3,40}$/;

// ------------------------------------------------------------------------------------------- settings
const params = new URLSearchParams(location.search);
let vest = params.get("vest") || localStorage.getItem("vv.vest") || "vest-1";
let source = params.get("source") || localStorage.getItem("vv.source") || "vest";
if (!["vest", "device", "demo"].includes(source)) source = "vest";
$("vestId").value = vest;
$("source").value = source;
$("apiBase").textContent = location.origin + "/api";

const app = {
  started: false, t0: performance.now(), muted: localStorage.getItem("vv.muted") === "1", paused: false,
  cloud: null, cloudT: 0, cloudOk: false, cloudErr: "", serverSkew: 0,
  frameSeq: 0, frameBitmap: null, frameNew: false, frameTimes: [],
  dets: [], yoloMs: null, aiBusy: false, session: null, aiState: "not loaded",
  filter: new CommandFilter(), lastCmd: null, decision: null, cmd: null,
  counts: { FORWARD: 0, LEFT: 0, RIGHT: 0, STOP: 0 }, frames: 0,
  localLog: [], said: {}, lostSaid: { pico: false, cam: false },
  video: null, stream: null, hist: new Map(),
};

function logLocal(level, src, msg) {
  app.localLog.push({ t: Date.now() / 1000, level, src, msg });
  if (app.localLog.length > 60) app.localLog.shift();
}

// ------------------------------------------------------------------------------------------- voice
// voice.js plays recorded clips (works everywhere) or the device's own speech voice (if it really speaks).
const voice = new Voice((level, src, msg) => logLocal(level, src, msg));
function say(key, text, force = false) {
  const now = performance.now() / 1000;
  const cool = S.COOLDOWN_S[key] ?? 3;
  if (!force && now - (app.said[key] || -1e9) < cool) return false;
  app.said[key] = now;
  text = text || S.PHRASES[key] || key;
  if (app.muted) return true;
  voice.say(key, text, key === "STOP");             // STOP is urgent: it cuts off anything else
  return true;
}
// a tap anywhere also wakes the sound up again (phones suspend it in the background)
addEventListener("pointerdown", () => { if (voice.ctx && voice.ctx.state !== "running") voice.ctx.resume().catch(() => {}); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && voice.ctx) voice.ctx.resume().catch(() => {}); });

// ------------------------------------------------------------------------------------------- YOLO11n
async function loadModel() {
  if (app.session || app.aiState === "loading") return;
  app.aiState = "loading";
  try {
    ort.env.wasm.wasmPaths = "/ort/";
    ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 2) : 1;
    app.session = await ort.InferenceSession.create("/models/yolo11n.onnx", { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
    app.aiState = "ready (" + ort.env.wasm.numThreads + " thread" + (ort.env.wasm.numThreads > 1 ? "s" : "") + ")";
    logLocal("INFO", "ai", "YOLO11n loaded, input " + S.YOLO_IMGSZ + " px");
  } catch (e) {
    app.aiState = "failed";
    logLocal("ERROR", "ai", "YOLO11n did not load: " + e.message);
    console.error(e);
  }
}

const prep = document.createElement("canvas");
prep.width = prep.height = S.YOLO_IMGSZ;
const pctx = prep.getContext("2d", { willReadFrequently: true });

async function detect(img, w, h) {
  const n = S.YOLO_IMGSZ, scale = Math.min(n / w, n / h);
  const nw = Math.round(w * scale), nh = Math.round(h * scale), dx = Math.floor((n - nw) / 2), dy = Math.floor((n - nh) / 2);
  pctx.fillStyle = "rgb(114,114,114)"; pctx.fillRect(0, 0, n, n);
  pctx.drawImage(img, dx, dy, nw, nh);
  const px = pctx.getImageData(0, 0, n, n).data, area = n * n, input = new Float32Array(3 * area);
  for (let i = 0, j = 0; i < area; i++, j += 4) {
    input[i] = px[j] / 255; input[area + i] = px[j + 1] / 255; input[2 * area + i] = px[j + 2] / 255;
  }
  const t0 = performance.now();
  const res = await app.session.run({ images: new ort.Tensor("float32", input, [1, 3, n, n]) });
  app.yoloMs = performance.now() - t0;
  const out = res.output0;
  return decodeYolo(out.data, out.dims[2], COCO, { dx, dy, scale, w, h });
}

// ------------------------------------------------------------------------------------------- cloud link
async function poll() {
  while (true) {
    const t = performance.now();
    if (VEST_RE.test(vest)) {
      const q = new URLSearchParams({ vest });
      if (source === "vest" && !app.paused) q.set("frame", app.frameSeq); else q.set("noframe", "1");
      try {
        const r = await fetch("/api/state?" + q, { cache: "no-store" });
        const j = await r.json();
        if (!r.ok || !j.ok) throw new Error(j.error || "HTTP " + r.status);
        app.serverSkew = j.now - Date.now();
        app.cloud = j; app.cloudT = Date.now(); app.cloudOk = true; app.cloudErr = "";
        mergeHistory(j);
        if (j.frame && source === "vest" && j.frame.seq !== app.frameSeq) await takeFrame(j.frame);
      } catch (e) {
        app.cloudOk = false; app.cloudErr = e.message;
      }
      if (!app.started) render();
      else if (source !== "vest" || !app.frameNew) tick();
    }
    const wait = POLL_MS - (performance.now() - t);
    await new Promise(r => setTimeout(r, Math.max(30, wait) * (document.hidden ? 4 : 1)));
  }
}

async function takeFrame(f) {
  const bin = atob(f.jpeg), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  try {
    const bmp = await createImageBitmap(new Blob([bytes], { type: "image/jpeg" }));
    if (app.frameBitmap) app.frameBitmap.close();
    app.frameBitmap = bmp; app.frameSeq = f.seq; app.frameNew = true; app.frameServerT = f.t;
    app.frameTimes.push(performance.now()); if (app.frameTimes.length > 12) app.frameTimes.shift();
  } catch (e) { logLocal("WARNING", "cam", "bad frame: " + e.message); }
}

// ------------------------------------------------------------------------------------------- demo scene
// A scripted 32-second walk that triggers every command (like start.bat --demo).
const DEMO = [
  [0, 300, []],
  [5, 120, [["person", .40, .20, .60, .92]]],
  [9, 95, [["person", .40, .20, .60, .92], ["chair", .02, .30, .30, .92]]],
  [13, 95, [["person", .40, .20, .60, .92], ["car", .70, .30, 1.0, .92]]],
  [17, 120, [["person", .05, .2, .30, .9], ["person", .40, .2, .60, .9], ["bicycle", .70, .3, .98, .9]]],
  [21, 42, []],
  [25, 260, [["car", .70, .3, 1.0, .95]]],
  [29, 300, [["person", .45, .40, .55, .60]]],
];
function demoNow() {
  const t = ((performance.now() - app.t0) / 1000) % 32;
  let step = DEMO[0]; for (const s of DEMO) if (t >= s[0]) step = s;
  const wobble = Math.sin(t * 2) * 4;
  return { dist: step[1] + wobble, dets: step[2].map(([name, x1, y1, x2, y2]) => ({ name, conf: .88, x1, y1, x2, y2 })) };
}
function drawDemo(ctx, w, h, dets) {
  const g = ctx.createLinearGradient(0, 0, 0, h); g.addColorStop(0, "#3a4656"); g.addColorStop(.55, "#59677a"); g.addColorStop(1, "#2a2f36");
  ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#8894a3"; ctx.lineWidth = 2; ctx.beginPath();
  ctx.moveTo(w * .1, h); ctx.lineTo(w * .45, h * .5); ctx.moveTo(w * .9, h); ctx.lineTo(w * .55, h * .5); ctx.stroke();
  for (const d of dets) { ctx.fillStyle = "rgba(200,210,225,.35)"; ctx.fillRect(d.x1 * w, d.y1 * h, (d.x2 - d.x1) * w, (d.y2 - d.y1) * h); }
}

// ------------------------------------------------------------------------------------------- main AI loop
const view = $("video"), vctx = view.getContext("2d");

async function aiLoop() {
  while (true) {
    await new Promise(r => requestAnimationFrame(r));
    if (!app.started || app.paused || app.aiBusy) continue;
    try {
      if (source === "demo") {
        if (!app._lastDemo || performance.now() - app._lastDemo > 200) {
          app._lastDemo = performance.now();
          const d = demoNow(); app.dets = d.dets; app.yoloMs = null; app.frames++;
          setCanvas(640, 480); drawDemo(vctx, 640, 480, d.dets); overlay(640, 480);
          app.frameTimes.push(performance.now()); if (app.frameTimes.length > 12) app.frameTimes.shift();
          tick();
        }
      } else if (source === "device") {
        const v = app.video;
        if (v && v.readyState >= 2 && v.videoWidth && app.session) {
          app.aiBusy = true;
          const w = v.videoWidth, h = v.videoHeight;
          app.dets = await detect(v, w, h); app.frames++;
          setCanvas(w, h); vctx.drawImage(v, 0, 0, w, h); overlay(w, h);
          app.frameTimes.push(performance.now()); if (app.frameTimes.length > 12) app.frameTimes.shift();
          app.aiBusy = false; tick();
        }
      } else if (app.frameNew && app.frameBitmap) {
        app.frameNew = false;
        const b = app.frameBitmap, w = b.width, h = b.height;
        if (app.session) { app.aiBusy = true; app.dets = await detect(b, w, h); app.aiBusy = false; }
        app.frames++;
        setCanvas(w, h); vctx.drawImage(b, 0, 0, w, h); overlay(w, h);
        tick();
      }
    } catch (e) {
      app.aiBusy = false;
      logLocal("ERROR", "ai", e.message); console.error(e);
      await new Promise(r => setTimeout(r, 1000));
    }
  }
}
function setCanvas(w, h) { if (view.width !== w || view.height !== h) { view.width = w; view.height = h; } }

function overlay(w, h) {
  const [a, b] = S.ZONE_SPLIT, blocked = app.decision ? app.decision.blocked : {};
  vctx.lineWidth = Math.max(2, w / 320);
  ZONES.forEach((z, i) => {
    if (blocked[z]) { vctx.fillStyle = "rgba(255,77,79,.16)"; const x0 = [0, a, b][i] * w, x1 = [a, b, 1][i] * w; vctx.fillRect(x0, 0, x1 - x0, h); }
  });
  vctx.strokeStyle = "rgba(255,255,255,.55)"; vctx.setLineDash([8, 6]);
  [a, b].forEach(x => { vctx.beginPath(); vctx.moveTo(x * w, 0); vctx.lineTo(x * w, h); vctx.stroke(); });
  vctx.setLineDash([]);
  vctx.font = `600 ${Math.round(h / 26)}px system-ui`; vctx.fillStyle = "rgba(255,255,255,.8)";
  ZONES.forEach((z, i) => vctx.fillText(z, ([0, a, b][i] + .015) * w, h / 18));
  for (const d of app.dets) {
    const ign = S.IGNORE_CLASSES.has(d.name), tall = d.y2 - d.y1 >= S.NEAR_HEIGHT;
    vctx.strokeStyle = ign ? "#8b96a5" : tall ? "#ff4d4f" : "#4ea1ff";
    vctx.strokeRect(d.x1 * w, d.y1 * h, (d.x2 - d.x1) * w, (d.y2 - d.y1) * h);
    const label = `${d.name} ${d.conf.toFixed(2)}`, fh = Math.round(h / 30);
    vctx.font = `600 ${fh}px system-ui`;
    const tw = vctx.measureText(label).width + 8;
    vctx.fillStyle = vctx.strokeStyle; vctx.fillRect(d.x1 * w, Math.max(0, d.y1 * h - fh - 6), tw, fh + 6);
    vctx.fillStyle = "#fff"; vctx.fillText(label, d.x1 * w + 4, Math.max(fh, d.y1 * h - 5));
  }
}

// ------------------------------------------------------------------------------------------- decide + speak
function sensors() {
  const c = app.cloud, now = Date.now() + app.serverSkew;
  if (source === "demo") {
    return { distFresh: true, distOk: true, dist: demoNow().dist, camFresh: true, batt: 3.92, battState: "ok", pico: "demo", cam: "demo" };
  }
  const p = c && c.pico, cam = c && c.cam;
  const distFresh = !!(p && p.dist_t && now - p.dist_t < S.DIST_STALE_S * 1000);
  const distOk = distFresh && !(p.dist.ok && p.dist.ok.ultrasonic === false);
  const dist = distFresh && p.dist.dist_cm != null ? Number(p.dist.dist_cm) : null;
  let camFresh, camTxt;
  if (source === "device") { camFresh = !!(app.video && app.video.readyState >= 2); camTxt = camFresh ? "this device" : "no camera access"; }
  else {
    camFresh = !!(cam && cam.frame_t && now - cam.frame_t < S.CAMERA_STALE_S * 1000);
    camTxt = !cam ? "never seen" : camFresh ? `${cam.sensor || "camera"} · ${cam.frame_bytes ? Math.round(cam.frame_bytes / 1024) + " kB" : ""}`
      : `last frame ${ago(now - (cam.frame_t || cam.last))}`;
  }
  const hb = p && p.hb && p.hb_t && now - p.hb_t < 5000 ? p.hb : null;
  const picoTxt = !p ? "never seen" : distFresh ? (distOk ? `online · ${p.dist.status || "ok"}` : "sensor fault")
    : `last seen ${ago(now - p.last)}`;
  return { distFresh, distOk, dist, camFresh, batt: hb ? hb.batt_v : null, battState: hb ? hb.batt_state : null,
           rssi: hb ? hb.rssi : null, uptime: hb ? hb.uptime_s : null, pico: picoTxt, cam: camTxt };
}
const ago = ms => ms < 90e3 ? Math.round(ms / 1000) + " s ago" : ms < 5400e3 ? Math.round(ms / 60e3) + " min ago" : "long ago";

function tick() {
  if (!app.started) { render(); return; }
  const s = sensors();
  const live = source !== "demo";
  if (live && performance.now() - app.t0 > 10000) {
    if (!s.distFresh && !app.lostSaid.pico) { say("SENSOR_LOST"); app.lostSaid.pico = true; logLocal("WARNING", "app", "no distance from the Pico (Wi-Fi? power? CLOUD_URL?)"); }
    if (s.distFresh && app.lostSaid.pico) { app.lostSaid.pico = false; logLocal("INFO", "app", "Pico back"); }
    if (!s.camFresh && !app.lostSaid.cam && !app.paused) { say("CAMERA_LOST"); app.lostSaid.cam = true; logLocal("WARNING", "app", "no video from the camera"); }
    if (s.camFresh && app.lostSaid.cam) { app.lostSaid.cam = false; logLocal("INFO", "app", "camera back"); }
    if (s.distFresh && !s.distOk) say("SENSOR_FAULT");
  }
  if (s.battState === "low" || s.battState === "critical") say("BATTERY_LOW");

  const dets = s.camFresh && !app.paused ? app.dets : [];
  let raw, d;
  if (!s.camFresh && !(s.distFresh && s.distOk)) {
    d = decide([], null, false); d.command = null; d.reason = "no camera and no distance"; raw = null;
  } else { d = decide(dets, s.dist, s.distOk && s.distFresh); raw = d.command; }
  app.decision = d;
  const cmd = raw ? app.filter.update(raw) : null;
  if (cmd && (cmd !== app.lastCmd || ["STOP", "LEFT", "RIGHT"].includes(cmd))) {
    if (cmd !== "FORWARD" || S.SPEAK_FORWARD) say(cmd);
    if (cmd !== app.lastCmd) logLocal("INFO", "command", `${cmd} | ${d.reason}`);
    app.lastCmd = cmd;
  }
  app.cmd = cmd;
  if (cmd) app.counts[cmd] = (app.counts[cmd] || 0) + 1;
  render(s);
}

// ------------------------------------------------------------------------------------------- render
function setLimits() {
  const g1 = (S.STOP_CM / MAX_CM * 100) + "%", g2 = (S.WARN_CM / MAX_CM * 100) + "%";
  $("gauge").style.setProperty("--g1", g1); $("gauge").style.setProperty("--g2", g2);
  $("scale").innerHTML = [0, S.STOP_CM, S.WARN_CM, MAX_CM].map(v =>
    `<span style="left:${v / MAX_CM * 100}%">${v === MAX_CM ? v + "+" : v}</span>`).join("");
}
function zoneOf(d) { const c = (d.x1 + d.x2) / 2, [a, b] = S.ZONE_SPLIT; return c < a ? "LEFT" : c < b ? "CENTER" : "RIGHT"; }

function render(s = sensors()) {
  const d = app.decision;
  const modeTxt = source === "demo" ? "demo" : !VEST_RE.test(vest) ? "set a vest ID" : app.cloudOk ? "live" : "cloud offline";
  $("mode").innerHTML = `<span class="dot ${source === "demo" ? "warn" : app.cloudOk ? "ok" : "bad"}"></span><span>${esc(modeTxt)}</span>`;
  $("uptime").textContent = fmtTime((performance.now() - app.t0) / 1000);
  $("muteBtn").setAttribute("aria-pressed", app.muted ? "true" : "false");
  $("muteBtn").textContent = app.muted ? "Unmute voice" : "Mute voice";   // says what a tap does

  const cmd = app.cmd;
  $("command").className = "command " + (cmd || "");
  $("cmdWord").textContent = cmd || "…";
  $("cmdWhy").textContent = (d && d.reason) || (app.started ? " " : "press Start");

  let dtxt = "--", pos = 100;
  if (!s.distFresh) dtxt = "no data"; else if (!s.distOk) dtxt = "fault"; else if (s.dist == null) dtxt = "clear";
  else { dtxt = Math.round(s.dist); pos = Math.min(100, s.dist / MAX_CM * 100); }
  $("dist").innerHTML = esc(dtxt) + (typeof dtxt === "number" ? " <small>cm</small>" : "");
  $("dist").style.color = typeof dtxt !== "number" ? "" : s.dist < S.STOP_CM ? css("--stop") : s.dist < S.WARN_CM ? css("--warn") : css("--go");
  $("needle").style.left = pos + "%";
  $("needle").style.opacity = s.distFresh && s.distOk ? 1 : .25;

  $("zones").innerHTML = ZONES.map(z => {
    const b = d && d.blocked[z], sc = (d && d.scores[z]) || 0;
    return `<div class="zone ${b ? "blocked" : "free"}"><div class="n">${z}</div><div class="s">${b ? "blocked" : "free"}</div>
            <div class="bar"><i style="width:${Math.min(100, sc * 100)}%"></i></div></div>`;
  }).join("");

  const ft = app.frameTimes, fps = ft.length > 1 ? (ft.length - 1) * 1000 / (ft[ft.length - 1] - ft[0]) : null;
  $("camState").textContent = s.cam || "--";
  $("fps").textContent = fps != null && s.camFresh ? fps.toFixed(1) : "--";
  $("yolo").textContent = app.yoloMs != null ? Math.round(app.yoloMs) : "--";
  $("nobj").textContent = app.dets.length;
  $("aiState").textContent = app.aiState;
  const showEmpty = app.paused || !s.camFresh || !app.started;
  $("videoEmpty").style.display = showEmpty ? "grid" : "none";
  $("videoEmpty").textContent = !app.started ? "Press Start" : app.paused ? "Video paused" :
    source === "device" ? "Allow camera access …" : "Waiting for the vest camera …";

  $("pico").textContent = s.pico || "--";
  setDot($("picoDot"), source === "demo" ? "warn" : s.distFresh ? (s.distOk ? "ok" : "bad") : "bad");
  $("cam").textContent = source === "vest" ? s.cam : (app.cloud && app.cloud.cam ? "via cloud: idle" : "not used");
  setDot($("camDot"), source === "demo" ? "warn" : source === "vest" ? (s.camFresh ? "ok" : "bad") : "");
  if (s.batt != null) {
    $("batt").textContent = s.batt.toFixed(2) + " V · " + s.battState;
    $("battBar").style.width = Math.max(0, Math.min(100, (s.batt - 3.2) / (4.2 - 3.2) * 100)) + "%";
    $("battBar").style.background = s.battState === "ok" ? css("--go") : s.battState === "low" ? css("--warn") : css("--stop");
  } else { $("batt").textContent = "--"; $("battBar").style.width = "0"; }
  const vs = voice.status();
  $("voice").textContent = app.muted ? "muted" : vs.text;
  setDot($("voiceDot"), app.muted ? "warn" : vs.cls);
  $("net").textContent = app.cloudOk ? "connected" : app.cloudErr ? "error: " + app.cloudErr : "--";
  setDot($("netDot"), app.cloudOk ? "ok" : app.cloudErr ? "bad" : "");
  $("rssi").textContent = s.rssi != null ? s.rssi + " dBm" + (s.uptime != null ? " · up " + fmtTime(s.uptime) : "") : "--";

  const ds = app.dets;
  $("dets").innerHTML = ds.length ? ds.slice().sort((a, b) => b.conf - a.conf).map(x => {
    const ign = S.IGNORE_CLASSES.has(x.name);
    return `<tr><td class="${ign ? "ign" : ""}">${esc(x.name)}${ign ? " (ignored)" : ""}</td><td>${x.conf.toFixed(2)}</td>
     <td>${zoneOf(x)}</td><td>${Math.round((x.y2 - x.y1) * 100)}%</td></tr>`;
  }).join("") : `<tr><td colspan="4" class="ign">none</td></tr>`;

  $("counts").innerHTML = `<span class="pill">frames <b>${app.frames}</b></span>` +
    ["FORWARD", "LEFT", "RIGHT", "STOP"].map(k => `<span class="pill">${k} <b>${app.counts[k] || 0}</b></span>`).join("");

  const log = [...((app.cloud && app.cloud.log) || []), ...app.localLog].sort((a, b) => a.t - b.t).slice(-80);
  const el = $("log"), atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 8;
  const html = log.map(l => `<li class="${esc(l.level)}"><span class="t">${clock(l.t)}</span><span>${esc(l.src)}</span><span>${esc(l.msg)}</span></li>`).join("");
  if (el._html !== html) { el.innerHTML = html; el._html = html; if (atBottom) el.scrollTop = el.scrollHeight; }

  drawChart(s);
}

// The dashboard keeps its own 70 s of distance history: every point it ever saw, keyed by packet seq.
function mergeHistory(j) {
  const h = j.pico && j.pico.history;
  if (!h) return;
  for (const [t, d, seq] of h) app.hist.set(seq != null ? seq + ":" + Math.round(t / 60000) : "t" + t, [t, d]);
  const cut = j.now - 70000;
  for (const [k, v] of app.hist) if (v[0] < cut) app.hist.delete(k);
}

function distHistory() {
  if (source === "demo") {
    app._demoHist = (app._demoHist || []).filter(h => performance.now() - h[0] < 60000);
    app._demoHist.push([performance.now(), demoNow().dist]);
    return app._demoHist.map(([t, d]) => [(t - performance.now()) / 1000, d]);
  }
  const now = Date.now() + app.serverSkew;
  return [...app.hist.values()].sort((a, b) => a[0] - b[0]).map(([t, d]) => [(t - now) / 1000, d]);
}

function drawChart() {
  const cv = $("chart"), dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  if (!w) return;
  if (cv.width !== w * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  const L = 34, R = 8, T = 8, B = 20, pw = w - L - R, ph = h - T - B;
  const x = t => L + (1 + t / 60) * pw, y = d => T + ph - Math.min(d, MAX_CM) / MAX_CM * ph;
  g.font = "11px system-ui"; g.fillStyle = css("--muted"); g.strokeStyle = css("--line"); g.lineWidth = 1;
  [0, 100, 200, 300].forEach(v => { g.beginPath(); g.moveTo(L, y(v)); g.lineTo(w - R, y(v)); g.stroke(); g.fillText(v, 4, y(v) + 4); });
  [-60, -45, -30, -15, 0].forEach(t => g.fillText(t === 0 ? "now" : t + " s", x(t) - 10, h - 4));
  [[S.STOP_CM, "--stop"], [S.WARN_CM, "--warn"]].forEach(([v, c]) => {
    g.setLineDash([4, 4]); g.strokeStyle = css(c); g.beginPath(); g.moveTo(L, y(v)); g.lineTo(w - R, y(v)); g.stroke(); g.setLineDash([]); });
  g.strokeStyle = css("--blue"); g.lineWidth = 2; g.beginPath();
  let pen = false, prevT = null;
  for (const [t, d] of distHistory()) {
    if (t < -60) continue;
    if (d == null || (prevT != null && t - prevT > 1.5)) pen = false;
    prevT = t;
    if (d == null) continue;
    pen ? g.lineTo(x(t), y(d)) : g.moveTo(x(t), y(d)); pen = true;
  }
  g.stroke();
}

// ------------------------------------------------------------------------------------------- sources
async function useSource(src) {
  source = src; localStorage.setItem("vv.source", src);
  app.dets = []; app.frameNew = false; app.frameTimes = []; app.filter = new CommandFilter(); app.lostSaid = { pico: false, cam: false };
  app.t0 = performance.now();
  if (app.stream) { app.stream.getTracks().forEach(t => t.stop()); app.stream = null; app.video = null; }
  if (src === "device" && app.started) {
    try {
      app.stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 640 }, height: { ideal: 480 } }, audio: false });
      const v = document.createElement("video"); v.muted = true; v.playsInline = true; v.srcObject = app.stream; await v.play();
      app.video = v; logLocal("INFO", "cam", "using this device's camera");
    } catch (e) { logLocal("ERROR", "cam", "camera access refused: " + e.message); }
  }
  render();
}

$("source").onchange = e => useSource(e.target.value);
$("vestId").onchange = e => {
  const v = e.target.value.trim();
  if (!VEST_RE.test(v)) { e.target.value = vest; alert("Vest ID: 3-40 letters, digits, - or _"); return; }
  vest = v; localStorage.setItem("vv.vest", v);
  const u = new URL(location.href); u.searchParams.set("vest", v); history.replaceState(null, "", u);
  app.cloud = null; app.hist.clear(); app.frameSeq = 0; app.frameBitmap = null; app.t0 = performance.now(); app.lostSaid = { pico: false, cam: false };
};
$("muteBtn").onclick = () => {
  app.muted = !app.muted; localStorage.setItem("vv.muted", app.muted ? "1" : "0");
  if (app.muted) voice.stop(); else voice.unlock();
  render();
};
$("sayBtn").onclick = () => {
  voice.unlock();                                    // inside the tap: allowed to start sound
  if (app.muted) { app.muted = false; localStorage.setItem("vv.muted", "0"); }
  voice.loading.then(() => say("READY", null, true));
  render();
};
$("voiceMode").value = voice.mode;
$("voiceMode").onchange = e => { voice.setMode(e.target.value); voice.unlock(); voice.loading.then(() => say("READY", null, true)); render(); };
$("videoBtn").onclick = () => {
  app.paused = !app.paused;
  $("videoBtn").setAttribute("aria-pressed", app.paused); $("videoBtn").textContent = app.paused ? "Resume video" : "Pause video";
  render();
};
$("startBtn").onclick = async () => {
  $("startBtn").disabled = true; $("startHint").textContent = "Loading the YOLO11n model (11 MB) …";
  const voiceReady = voice.unlock();                 // must happen inside the tap, before any await
  await Promise.all([loadModel(), voiceReady]);
  app.started = true; $("start").hidden = true;
  await useSource(source);
  say("READY");
  logLocal("INFO", "app", `started · vest ${vest} · source ${source}`);
};
if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {};
window.addEventListener("resize", () => drawChart());
if (params.get("autostart") === "1") $("startBtn").click();

setLimits(); render(); poll(); aiLoop();
window.__vv = app;     // for tests and debugging
window.__voice = voice;
