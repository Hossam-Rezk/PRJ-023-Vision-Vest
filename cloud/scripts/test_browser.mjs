// test_browser.mjs - end-to-end: simulated Pico + camera -> cloud API -> dashboard -> YOLO11n -> command.
//   node scripts/test_browser.mjs <base url> [vest id]      (needs Playwright + Chromium)
import { createRequire } from "node:module";
import { execSync } from "node:child_process";
const require = createRequire(import.meta.url);
let pw;
try { pw = require("playwright"); }                                       // project install
catch { pw = require(execSync("npm root -g").toString().trim() + "/playwright"); }   // global install
const { chromium } = pw;
import { spawn } from "node:child_process";
const [base = "http://localhost:3000", vest = "e2e-" + Date.now().toString(36)] = process.argv.slice(2);
const sim = spawn(process.execPath, ["scripts/sim_devices.mjs", base, vest, "40", "test/bus.jpg"], { stdio: "inherit" });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1400, height: 1000 } });
const errors = [];
page.on("pageerror", e => errors.push(e.message));
page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
await page.goto(`${base}/?vest=${vest}&source=vest&autostart=1`);
let res = null, fails = 0;
const check = (ok, name, extra = "") => { fails += !ok; console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`); };
for (let i = 0; i < 60; i++) {
  await page.waitForTimeout(500);
  res = await page.evaluate(() => { const a = window.__vv; return { ai: a.aiState, iso: self.crossOriginIsolated, frames: a.frames,
    dets: a.dets.map(d => d.name + ":" + d.conf.toFixed(2)), cmd: a.cmd, ms: a.yoloMs, cloud: a.cloudOk,
    dist: a.cloud && a.cloud.pico && a.cloud.pico.dist && a.cloud.pico.dist.dist_cm }; });
  if (res.frames >= 3 && res.dets.length && res.cmd && res.dist != null) break;
}
console.log(JSON.stringify(res));
check(res.ai.startsWith("ready"), "YOLO11n model loaded in the browser", res.ai);
check(res.iso, "cross-origin isolated (multi-threaded WebAssembly)");
check(res.cloud, "dashboard reads /api/state");
check(res.dist != null, "Pico distance arrives through the cloud", String(res.dist));
check(res.frames >= 3, "camera frames arrive through the cloud", String(res.frames));
check(res.dets.some(d => d.startsWith("person")) && res.dets.some(d => d.startsWith("bus")), "YOLO finds the people and the bus", res.dets.join(" "));
check(!!res.cmd, "a navigation command is chosen", res.cmd);
check(!errors.length, "no errors in the page", errors.join(" | "));
await page.screenshot({ path: "test/dashboard.png" });
await browser.close(); sim.kill();
console.log(`\nRESULT: ${fails ? "FAIL" : "PASS"}`);
process.exit(fails ? 1 : 0);
