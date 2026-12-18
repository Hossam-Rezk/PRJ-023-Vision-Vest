// build.mjs - runs on Vercel (and locally): puts the browser AI runtime and the YOLO11n weights into public/.
//   public/ort/                 onnxruntime-web (WebAssembly), copied from node_modules
//   public/models/yolo11n.onnx  YOLO11n weights (in git; downloaded from the Ultralytics release if missing)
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
