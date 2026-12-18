// nav.js - the same navigation rules as laptop/navigator.py and laptop/settings.py, for the browser.
// tests: node scripts/test_nav.mjs (runs the 17 cases of tests/logic_test.py)
// PHRASES are also recorded as public/voice/<KEY>.mp3 (scripts/make_voice.sh): change both together.
export const S = {
  ZONE_SPLIT: [1 / 3, 2 / 3],
  ZONE_MIN_OVERLAP: 0.30,
  NEAR_HEIGHT: 0.35,
  STOP_CM: 50,
  WARN_CM: 150,
  PREFER_SIDE: "right",
  STABLE_FRAMES: 2,
  YOLO_IMGSZ: 320,
  YOLO_CONF: 0.35,
  YOLO_IOU: 0.7,
  IGNORE_CLASSES: new Set(["tv", "clock", "kite", "frisbee", "sports ball", "cell phone", "remote", "mouse",
    "keyboard", "book", "scissors", "toothbrush", "hair drier", "airplane", "bird"]),
  COOLDOWN_S: { STOP: 2, LEFT: 3, RIGHT: 3, FORWARD: 8, SENSOR_LOST: 20, SENSOR_FAULT: 20, CAMERA_LOST: 20, BATTERY_LOW: 120, READY: 9999 },
  SPEAK_FORWARD: true,
  PHRASES: {
    STOP: "Stop. Obstacle ahead.", LEFT: "Obstacle ahead. Go left.", RIGHT: "Obstacle ahead. Go right.",
    FORWARD: "Path clear.", SENSOR_LOST: "Distance sensor lost.", SENSOR_FAULT: "Distance sensor fault.", CAMERA_LOST: "Camera lost.",
    BATTERY_LOW: "Battery low. Please charge.", READY: "Vision Vest ready.",
  },
  BATTERY_LOW_V: 3.40,
  DIST_STALE_S: 2.5,      // the cloud adds internet delay: a little more slack than on the LAN (1.5 s)
  CAMERA_STALE_S: 4.0,
};
export const ZONES = ["LEFT", "CENTER", "RIGHT"];

export function zoneBounds(s = S) {
  const [a, b] = s.ZONE_SPLIT;
  return { LEFT: [0, a], CENTER: [a, b], RIGHT: [b, 1] };
}

export function zoneScores(dets, s = S) {
  const scores = { LEFT: 0, CENTER: 0, RIGHT: 0 };
  for (const [z, [lo, hi]] of Object.entries(zoneBounds(s))) {
    const width = hi - lo;
    for (const d of dets) {
      if (s.IGNORE_CLASSES.has(d.name)) continue;
      const overlap = Math.max(0, Math.min(hi, d.x2) - Math.max(lo, d.x1));
      if (overlap / width >= s.ZONE_MIN_OVERLAP) scores[z] = Math.max(scores[z], Math.max(0, d.y2 - d.y1));
    }
  }
  return scores;
}

export function decide(dets, distCm, sensorOk, s = S) {
  const scores = zoneScores(dets, s);
  const blocked = Object.fromEntries(ZONES.map(z => [z, scores[z] >= s.NEAR_HEIGHT]));
  const useDist = sensorOk && distCm != null;
  const d = { command: "FORWARD", reason: "", scores, blocked, dist_cm: sensorOk ? distCm : null, sensor_used: sensorOk };
  if (useDist && distCm < s.STOP_CM) {
    d.command = "STOP"; d.reason = `ultrasonic ${Math.round(distCm)} cm < ${s.STOP_CM} cm`;
    return d;
  }
  const nearSonar = useDist && distCm < s.WARN_CM;
  if (!blocked.CENTER && !nearSonar) {
    d.reason = "center free" + (sensorOk ? "" : " (camera only: distance sensor not available)");
    return d;
  }
  const why = [];
  if (blocked.CENTER) why.push("camera: object in center");
  if (nearSonar) why.push(`ultrasonic ${Math.round(distCm)} cm`);
  const free = ["LEFT", "RIGHT"].filter(z => !blocked[z]);
  if (!free.length) { d.command = "STOP"; d.reason = why.join(", ") + "; left and right blocked"; }
  else if (free.length === 1) { d.command = free[0]; d.reason = why.join(", ") + `; only ${free[0].toLowerCase()} is free`; }
  else {
    const l = scores.LEFT, r = scores.RIGHT;
    if (Math.abs(l - r) < 0.02) { d.command = s.PREFER_SIDE.toUpperCase(); d.reason = why.join(", ") + "; both sides free, preferred side"; }
    else { d.command = l < r ? "LEFT" : "RIGHT"; d.reason = why.join(", ") + `; ${d.command.toLowerCase()} is clearer`; }
  }
  return d;
}

export class CommandFilter {
  constructor(s = S) { this.s = s; this.current = null; this.candidate = null; this.count = 0; }
  update(command) {
    if (command === "STOP") { this.current = "STOP"; this.candidate = null; this.count = 0; return this.current; }
    if (command === this.current) { this.candidate = null; this.count = 0; return this.current; }
    if (command === this.candidate) this.count += 1; else { this.candidate = command; this.count = 1; }
    if (this.count >= this.s.STABLE_FRAMES) { this.current = command; this.candidate = null; this.count = 0; }
    return this.current;
  }
}

// ------------------------------------------------------------------------------- YOLO11n post-processing
// output: Float32Array [84, N] (4 box values cx, cy, w, h in input pixels, then 80 class scores)
export function decodeYolo(out, n, names, lb, s = S) {
  const cand = [];
  for (let i = 0; i < n; i++) {
    let best = 0, cls = -1;
    for (let c = 0; c < 80; c++) { const v = out[(4 + c) * n + i]; if (v > best) { best = v; cls = c; } }
    if (best < s.YOLO_CONF) continue;
    const cx = out[i], cy = out[n + i], w = out[2 * n + i], h = out[3 * n + i];
    cand.push({ cls, conf: best, x1: cx - w / 2, y1: cy - h / 2, x2: cx + w / 2, y2: cy + h / 2 });
  }
  cand.sort((a, b) => b.conf - a.conf);
  const keep = [];
  for (const c of cand) {                       // per-class NMS, like ultralytics (agnostic = False)
    if (keep.some(k => k.cls === c.cls && iou(k, c) > s.YOLO_IOU)) continue;
    keep.push(c);
    if (keep.length >= 100) break;
  }
  const clamp = v => Math.min(1, Math.max(0, v));
  return keep.map(k => ({
    name: names[k.cls], conf: k.conf,
    x1: clamp((k.x1 - lb.dx) / lb.scale / lb.w), y1: clamp((k.y1 - lb.dy) / lb.scale / lb.h),
    x2: clamp((k.x2 - lb.dx) / lb.scale / lb.w), y2: clamp((k.y2 - lb.dy) / lb.scale / lb.h),
  }));
}
function iou(a, b) {
  const ix = Math.max(0, Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1));
  const iy = Math.max(0, Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1));
  const inter = ix * iy, u = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - inter;
  return u > 0 ? inter / u : 0;
}

export const COCO = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
  "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep",
  "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
  "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
  "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich",
  "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch", "potted plant", "bed",
  "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave", "oven",
  "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush"];
