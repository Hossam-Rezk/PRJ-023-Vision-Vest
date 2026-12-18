// test_setup.mjs - the setup page (public/setup.html) in Chromium, with fake USB devices behind Web Serial:
//   Pico:   scripts/fake_pico.py (MicroPython's REPL protocol) -> "Install on the Pico" end to end
//   camera: a small emulator of the sketch's serial commands  -> "Only send the Wi-Fi settings" end to end
// The camera flashing itself (esptool-js) needs a real board; here we only check that esptool-js loads.
//   node scripts/test_setup.mjs <base url>        (needs Playwright + Chromium)
import { createRequire } from "node:module";
import { execSync, spawn } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
const require = createRequire(import.meta.url);
let pw;
try { pw = require("playwright"); } catch { pw = require(execSync("npm root -g").toString().trim() + "/playwright"); }

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const base = process.argv[2] || "http://localhost:3000";
let fails = 0;
const check = (ok, name, extra = "") => { fails += !ok; console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`); };

// ---- the fake devices (Node side)
const dir = mkdtempSync(join(tmpdir(), "setup-pico-"));
const pico = spawn("python3", ["-u", join(ROOT, "scripts/fake_pico.py")], { cwd: dir });
const cam = { cfg: null, rx: "" };

const browser = await pw.chromium.launch();
const page = await browser.newPage();
const errors = [];
page.on("pageerror", e => errors.push(e.message));
page.on("dialog", d => { errors.push("dialog: " + d.message()); d.dismiss(); });

let sendToPage = null;
await page.exposeFunction("__toDevice", (which, bytes) => {
  const b = Buffer.from(bytes);
  if (which === "pico") pico.stdin.write(b);
  else {                                                         // camera emulator: line based
    cam.rx += b.toString();
    let i;
    while ((i = cam.rx.indexOf("\n")) >= 0) {
      const line = cam.rx.slice(0, i).trim(); cam.rx = cam.rx.slice(i + 1);
      if (line.startsWith("VV-CONFIG ")) {
        cam.cfg = JSON.parse(line.slice(10));
        sendToPage("cam", "VV-OK saved, restarting\r\n");
        setTimeout(() => sendToPage("cam", "\r\nVision Vest camera starting, firmware 1.2\r\nWi-Fi: connecting to " + cam.cfg.ssid + "...\r\nVV-WIFI-OK 192.168.43.30\r\n"), 400);
      } else if (line === "VV-INFO") {
        sendToPage("cam", 'VV-INFO {"fw":"1.2","ssid":"' + cam.cfg.ssid + '","wifi":true,"cloud_ok":true,"cloud_frames":12}\r\n');
      }
    }
  }
});
pico.stdout.on("data", d => sendToPage && sendToPage("pico", d));
sendToPage = (which, data) => page.evaluate(([w, a]) => window.__fromDevice(w, new Uint8Array(a)),
  [which, [...(typeof data === "string" ? Buffer.from(data) : data)]]).catch(() => {});

// ---- fake Web Serial in the page: requestPort() hands out the Pico or the camera
await page.addInitScript(() => {
  const ctrls = {};
  window.__fromDevice = (w, bytes) => { try { ctrls[w] && ctrls[w].enqueue(bytes); } catch {} };
  window.__nextPort = "pico";
  function makePort(which) {
    let readable = null, writable = null;
    return {
      which,
      get readable() { return readable; }, get writable() { return writable; },
      async open() {
        readable = new ReadableStream({ start(c) { ctrls[which] = c; } });
        writable = new WritableStream({ write(chunk) { return window.__toDevice(which, [...chunk]); } });
      },
      async close() { try { ctrls[which].close(); } catch {} readable = writable = null; },
      async setSignals() {}, getInfo() { return { usbVendorId: which === "pico" ? 0x2e8a : 0x1a86 }; },
    };
  }
  window.__usbNext = null;
  Object.defineProperty(navigator, "usb", { value: { requestDevice: async () => {
    if (!window.__usbNext) throw new DOMException("No device selected.", "NotFoundError");
    return window.__usbNext;
  } } });
  Object.defineProperty(navigator, "serial", { value: { getPorts: async () => [],
    requestPort: async opts => {
      window.__lastFilters = opts && opts.filters;
      if (window.__nextPort === "none") throw new DOMException("No port selected by the user.", "NotFoundError");
      return makePort(window.__nextPort);
    } } });
});

await page.goto(base + "/setup.html");
await page.fill("#ssid", 'Hossam "Hotspot"');
await page.fill("#pass", "secret-pass-1");
await page.fill("#vest", "vest-test1");

// ---- no Pico in Chrome's list (no MicroPython yet / BOOTSEL / charge-only cable): the page explains what to do
await page.evaluate(() => { window.__nextPort = "none"; });
await page.click("#picoBtn");
await page.waitForTimeout(300);
check(await page.isVisible("#noPicoBox") && await page.isVisible("#mpyBox"), "empty port list: shows what to do and the MicroPython steps");
await page.click("#picoAnyBtn");
await page.waitForTimeout(300);
check(await page.evaluate(() => window.__lastFilters === undefined), "Show all ports: asks without the USB ID filter");
await page.evaluate(() => { window.__nextPort = "pico"; });

// ---- USB check: tells what is plugged in, also boards that have no serial port
await page.evaluate(() => { window.__usbNext = { vendorId: 0x2e8a, productId: 0x0003, productName: "RP2 Boot" }; });
await page.click("#usbPicoBtn"); await page.waitForTimeout(300);
const u1 = await page.textContent("#usbPicoOut");
check(/RP2040/.test(u1) && await page.isChecked('input[name="mpyBoard"][value="picow"]') &&
      (await page.getAttribute("#mpyLink", "href")) === "/firmware/micropython-picow.uf2",
  "USB check: old Pico W in BOOTSEL -> picks the Pico W MicroPython", u1.slice(0, 90));
await page.evaluate(() => { window.__usbNext = { vendorId: 0x2e8a, productId: 0x000f, productName: "RP2350 Boot" }; });
await page.click("#usbPicoBtn"); await page.waitForTimeout(300);
check(await page.isChecked('input[name="mpyBoard"][value="pico2w"]') && /RP2350/.test(await page.textContent("#mpyDrive")),
  "USB check: Pico 2 W in BOOTSEL -> picks the Pico 2 W MicroPython");
await page.evaluate(() => { window.__usbNext = { vendorId: 0x1a86, productId: 0x7523, productName: "USB Serial" }; });
await page.click("#usbCamBtn"); await page.waitForTimeout(300);
check(/CH340/.test(await page.textContent("#usbCamOut")) && /driver/.test(await page.textContent("#usbCamOut")),
  "USB check: camera base board without a port -> install the CH340 driver");
await page.evaluate(() => { window.__usbNext = null; });
await page.click("#usbCamBtn"); await page.waitForTimeout(300);
check(/another USB cable/.test(await page.textContent("#usbCamOut")), "USB check: nothing chosen -> check the cable");

// ---- Pico: a Wi-Fi the Pico cannot see -> clear advice
await page.fill("#ssid", "Missing Net");
await page.click("#picoBtn");
await page.waitForFunction(() => /done|not finished/.test(document.getElementById("s2").textContent), null, { timeout: 60000 });
const nf = await page.textContent("#picoLog");
check(/not finished/.test(await page.textContent("#s2")) && /cannot see a Wi-Fi called "Missing Net"/.test(nf) && /2\.4 GHz/.test(nf),
  "Pico: network not found -> says hotspot on, 2.4 GHz, exact name");
check(!/pico> (RROR|i-Fi|ist )/.test(nf) && /pico> ERROR: Wi-Fi: network not found/.test(nf), "Pico console shows whole lines");
// the name typed with a space at the end (as in a real report) reaches the Pico without it
await page.fill("#ssid", 'Hossam "Hotspot" ');
await page.dispatchEvent("#ssid", "change");
check(/removed/.test(await page.textContent("#ssidNote")), "a space at the end of the Wi-Fi name is removed and shown");

// ---- Pico
await page.evaluate(() => document.getElementById("picoBtn").click());
await page.waitForFunction(() => /installing/.test(document.getElementById("s2").textContent), null, { timeout: 10000 });
await page.waitForFunction(() => /done|not finished/.test(document.getElementById("s2").textContent), null, { timeout: 60000 });
const s2 = await page.textContent("#s2"), picoLog = await page.textContent("#picoLog");
check(s2 === "done", "Pico: install finishes", s2 + (s2 === "done" ? "" : "\n" + picoLog.slice(-600)));
const fw = await (await fetch(base + "/firmware/manifest.json")).json();
const same = fw.pico.files.every(f => readFileSync(join(dir, f.name)).equals(readFileSync(join(ROOT, "..", "pico", f.name))));
check(same, "Pico: the 6 firmware files on the board equal pico/*.py");
const ns = {};
const sec = readFileSync(join(dir, "secrets.py"), "utf8");
for (const m of sec.matchAll(/^(\w+) = (.+)$/gm)) ns[m[1]] = JSON.parse(m[2]);
check(ns.WIFI_SSID === 'Hossam "Hotspot"' && ns.WIFI_PASSWORD === "secret-pass-1" && ns.VEST_ID === "vest-test1" && ns.CLOUD_URL === base,
  "Pico: secrets.py has the Wi-Fi, vest ID and website", JSON.stringify(ns));
const py = execSync(`python3 -c "exec(open('secrets.py').read()); print(WIFI_SSID)"`, { cwd: dir }).toString().trim();
check(py === 'Hossam "Hotspot"', "Pico: secrets.py is valid Python");
check(await page.getAttribute("#pc2", "class") === "dot ok" && await page.getAttribute("#pc3", "class") === "dot ok",
  "Pico: page shows Wi-Fi and website reached");

// ---- camera (settings only)
await page.evaluate(() => { window.__nextPort = "cam"; });
await page.click("#camCfgBtn");
await page.waitForFunction(() => /done|not finished/.test(document.getElementById("s3").textContent), null, { timeout: 60000 });
const s3 = await page.textContent("#s3");
check(s3 === "done", "camera: settings sent and confirmed", s3 + (s3 === "done" ? "" : "\n" + (await page.textContent("#camLog")).slice(-500)));
check(cam.cfg && cam.cfg.ssid === 'Hossam "Hotspot"' && cam.cfg.pass === "secret-pass-1" && cam.cfg.vest === "vest-test1" && cam.cfg.cloud === base,
  "camera: received the right VV-CONFIG", JSON.stringify(cam.cfg));

// ---- esptool-js and the firmware files are served
const esp = await page.evaluate(async () => { const m = await import("/vendor/esptool.js"); return typeof m.ESPLoader + " " + typeof m.Transport; });
check(esp === "function function", "esptool-js loads in the page", esp);
const parts = await page.evaluate(async () => {
  const m = await (await fetch("/firmware/manifest.json")).json();
  const out = [];
  for (const p of m.esp32cam.parts) { const b = await (await fetch("/firmware/esp32cam/" + p.name)).arrayBuffer(); out.push([p.name, p.offset, b.byteLength === p.size]); }
  return out;
});
check(parts.length === 4 && parts.every(p => p[2]), "camera firmware parts are served", JSON.stringify(parts));
const link = await page.getAttribute("#dashLink", "href");
check(link === base + "/?vest=vest-test1", "the dashboard link has the vest ID", link);
check(!errors.length, "no errors in the page", errors.join(" | "));
await page.screenshot({ path: join(ROOT, "test/setup.png"), fullPage: true });

await browser.close(); pico.kill();
console.log(`\nRESULT: ${fails ? "FAIL" : "PASS"}`);
process.exit(fails ? 1 : 0);
