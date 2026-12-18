// sim_devices.mjs - pretend to be the Pico and the camera, to test a deployment without hardware.
//   node scripts/sim_devices.mjs <base url> [vest id] [seconds] [jpeg file]
//   node scripts/sim_devices.mjs https://your-app.vercel.app vest-1 30 test/bus.jpg
// The Pico part sends a distance that sweeps 300 -> 30 cm and back, 4 times a second, plus a heartbeat.
import { readFileSync } from "node:fs";
const [base = "http://localhost:3000", vest = "vest-1", secs = "30", jpeg = ""] = process.argv.slice(2);
const frame = jpeg ? readFileSync(jpeg) : null;
const t0 = Date.now();
let seq = 0, okP = 0, okC = 0, fail = 0;
const post = (path, body, type) => fetch(`${base}/api/${path}?vest=${vest}` + (type === "image/jpeg" ? "&fps=2&sensor=SIM" : ""),
  { method: "POST", headers: { "Content-Type": type }, body });

async function pico() {
  while (Date.now() - t0 < secs * 1000) {
    const t = (Date.now() - t0) / 1000, d = 165 + 135 * Math.cos(t / 4);
    const packets = [{ type: "dist", src: "pico", seq: ++seq, ts: Date.now() % 1e6,
      values: { dist_cm: Math.round(d * 10) / 10, raw_cm: Math.round(d), status: d < 50 ? "stop" : d < 150 ? "warn" : "clear", buzzer: "sim" },
      ok: { ultrasonic: true, battery: true } }];
    if (seq % 4 === 0) packets.push({ type: "hb", src: "pico", seq: ++seq, ts: 0,
      values: { uptime_s: Math.round(t), batt_v: 3.95, batt_state: "ok", rssi: -52, errors: 0, fw: "sim", watchdog: false },
      ok: { ultrasonic: true, battery: true, wifi: true, laptop: true } });
    const r = await post("pico", JSON.stringify({ packets }), "application/json").catch(() => null);
    r && r.ok ? okP++ : fail++;
    await new Promise(r => setTimeout(r, 250));
  }
}
async function cam() {
  if (!frame) return;
  await post("cam", JSON.stringify({ packets: [{ type: "cam_hello", src: "cam", values: { sensor: "SIM", fps: 2 }, ok: { camera: true, wifi: true } }] }), "application/json");
  while (Date.now() - t0 < secs * 1000) {
    const r = await post("cam", frame, "image/jpeg").catch(() => null);
    r && r.ok ? okC++ : fail++;
    await new Promise(r => setTimeout(r, 500));
  }
}
await Promise.all([pico(), cam()]);
console.log(`pico posts ok ${okP}, camera frames ok ${okC}, failed ${fail}`);
process.exit(fail ? 1 : 0);
