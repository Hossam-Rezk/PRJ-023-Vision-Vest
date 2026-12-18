// build.mjs - runs on Vercel (and locally): puts the browser AI runtime and the YOLO11n weights into public/.
//   public/ort/                 onnxruntime-web (WebAssembly), copied from node_modules
//   public/models/yolo11n.onnx  YOLO11n weights (in git; downloaded from the Ultralytics release if missing)
//   public/vendor/esptool.js    esptool-js (flashes the camera from the setup page)
//   public/firmware/            the Pico and camera firmware the setup page installs (listed in firmware.json),
//                               and MicroPython for the Pico 2 W; manifest.json describes them for the page
//   public/voice/*.mp3          the dashboard's voice clips (in git; downloaded at the pinned commit if missing)
//   public/*.html, *.js         the pages: used as they are when present, else downloaded at the pinned commit
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const MODEL = join(ROOT, "public/models/yolo11n.onnx");
const MODEL_URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.onnx";
const MODEL_SHA256 = "634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b";
const sha = buf => createHash("sha256").update(buf).digest("hex");

// 1. onnxruntime-web
const src = join(ROOT, "node_modules/onnxruntime-web/dist");
const dst = join(ROOT, "public/ort");
mkdirSync(dst, { recursive: true });
for (const f of ["ort.wasm.min.js", "ort-wasm-simd-threaded.wasm", "ort-wasm-simd-threaded.mjs"]) {
  copyFileSync(join(src, f), join(dst, f));
  console.log("[OK] ort/" + f);
}

// 2. YOLO11n weights
if (existsSync(MODEL) && sha(readFileSync(MODEL)) === MODEL_SHA256) {
  console.log("[OK] models/yolo11n.onnx (sha256 checked)");
} else {
  console.log("downloading", MODEL_URL);
  const r = await fetch(MODEL_URL);
  if (!r.ok) throw new Error("model download failed: HTTP " + r.status);
  const buf = Buffer.from(await r.arrayBuffer());
  if (sha(buf) !== MODEL_SHA256) throw new Error("model download: sha256 mismatch");
  mkdirSync(dirname(MODEL), { recursive: true });
  writeFileSync(MODEL, buf);
  console.log("[OK] models/yolo11n.onnx downloaded (" + buf.length + " bytes)");
}

// 3. esptool-js for the setup page
mkdirSync(join(ROOT, "public/vendor"), { recursive: true });
copyFileSync(join(ROOT, "node_modules/esptool-js/bundle.js"), join(ROOT, "public/vendor/esptool.js"));
console.log("[OK] vendor/esptool.js");

// 4. device firmware: from the repository next to cloud/, else from GitHub at the pinned commit; SHA-256 checked
const FW = JSON.parse(readFileSync(join(ROOT, "firmware.json"), "utf8"));
const FWDIR = join(ROOT, "public/firmware");
async function place(src, dst, want, url) {
  const local = join(ROOT, "..", src);
  let buf = existsSync(local) ? readFileSync(local) : null;
  let from = "repo";
  if (!buf || sha(buf) !== want) {
    if (buf) console.log("  " + src + " in the repo differs from firmware.json: using the pinned copy");
    const r = await fetch(url);
    if (!r.ok) throw new Error(src + ": download failed, HTTP " + r.status + " " + url);
    buf = Buffer.from(await r.arrayBuffer());
    from = "download";
  }
  if (sha(buf) !== want) throw new Error(src + ": sha256 mismatch");
  mkdirSync(dirname(dst), { recursive: true });
  writeFileSync(dst, buf);
  console.log("[OK] " + dst.slice(join(ROOT, "public").length + 1) + " (" + from + ")");
}
const raw = src => `https://raw.githubusercontent.com/${FW.repo}/${FW.commit}/${src}`;
for (const f of FW.pico.files) await place(f.src, join(FWDIR, "pico", f.name), f.sha256, raw(f.src));
for (const p of FW.esp32cam.parts) await place(p.src, join(FWDIR, "esp32cam", p.name), p.sha256, raw(p.src));
for (const a of FW.assets || []) {
  const dst = join(ROOT, "public", a.dst);
  if (existsSync(dst) && (a.site || sha(readFileSync(dst)) === a.sha256)) { console.log("[OK] " + a.dst + " (repo)"); continue; }
  await place(a.src, dst, a.sha256, raw(a.src));     // not uploaded: the copy at the pinned commit
}
for (const b of FW.micropython.boards) {
  try {
    await place("-", join(FWDIR, b.file), b.sha256, b.url);
  } catch (e) {
    if (process.env.VERCEL) throw e;            // on Vercel the setup page needs it: fail the build
    console.log("[WARN] MicroPython " + b.id + " not downloaded (" + (e.cause ? e.cause.code : e.message) + "): local build only");
  }
}
writeFileSync(join(FWDIR, "manifest.json"), JSON.stringify({
  pico: { version: FW.pico.version, files: FW.pico.files.map(({ name, size, sha256 }) => ({ name, size, sha256 })) },
  esp32cam: { version: FW.esp32cam.version, chip: FW.esp32cam.chip,
              parts: FW.esp32cam.parts.map(({ name, offset, size, sha256 }) => ({ name, offset, size, sha256 })) },
  micropython: { version: FW.micropython.version,
                 boards: FW.micropython.boards.map(({ id, name, drive, file, size, sha256 }) => ({ id, name, drive, file, size, sha256 })) },
  commit: FW.commit,
}, null, 2));
console.log("[OK] firmware/manifest.json");
