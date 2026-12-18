// setup.js - installs the Vision Vest from the browser over USB (Web Serial, Chrome / Edge on a computer).
//   Pico:   MicroPython raw REPL (mpy.js): copies the firmware from /firmware/pico/ and writes secrets.py.
//   Camera: esptool-js flashes /firmware/esp32cam/*.bin, then the Wi-Fi settings are sent over serial
//           ("VV-CONFIG {...}", see esp32cam/esp32cam.ino); the camera keeps them in its flash.
import { SerialLink, RawRepl, sha256hex } from "./mpy.js";

const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const VEST_RE = /^[A-Za-z0-9_-]{3,40}$/;
const PICO_VID = 0x2e8a;                       // Raspberry Pi
const CAM_FILTERS = [{ usbVendorId: 0x1a86 }, { usbVendorId: 0x10c4 }, { usbVendorId: 0x0403 }, { usbVendorId: 0x303a }];
let manifest = null;

// ------------------------------------------------------------------------------------------- settings
const saved = JSON.parse(localStorage.getItem("vv.setup") || "{}");
$("ssid").value = saved.ssid || "";
$("pass").value = sessionStorage.getItem("vv.pass") || "";
$("vest").value = saved.vest || localStorage.getItem("vv.vest") || "vest-" + Math.random().toString(36).slice(2, 6);
$("cloud").value = saved.cloud || location.origin;
$("showPass").onchange = e => { $("pass").type = e.target.checked ? "text" : "password"; };
for (const id of ["ssid", "pass", "vest", "cloud"]) $(id).addEventListener("input", saveSettings);
saveSettings();

function settings() {
  return { ssid: $("ssid").value, pass: $("pass").value, vest: $("vest").value.trim(),
           cloud: $("cloud").value.trim().replace(/\/+$/, "") };
}
function saveSettings() {
  const s = settings();
  localStorage.setItem("vv.setup", JSON.stringify({ ssid: s.ssid, vest: s.vest, cloud: s.cloud }));
  sessionStorage.setItem("vv.pass", s.pass);                 // the password is not kept after the tab closes
  if (VEST_RE.test(s.vest)) localStorage.setItem("vv.vest", s.vest);
  const url = (s.cloud || location.origin) + "/?vest=" + encodeURIComponent(s.vest);
  $("dashLink").href = url; $("dashLink").textContent = url.replace(/^https?:\/\//, "");
  $("dashTop").href = "/?vest=" + encodeURIComponent(s.vest);
  const ok = checkSettings(false);
  setState("s1", ok ? "ok" : "", ok ? "ready" : "");
}
function checkSettings(show = true) {
  const s = settings();
  let err = "";
  if (!s.ssid) err = "Type the Wi-Fi name first (step 1).";
  else if (new TextEncoder().encode(s.ssid).length > 32) err = "The Wi-Fi name is too long (32 characters at most).";
  else if (s.pass && (s.pass.length < 8 || s.pass.length > 63)) err = "A Wi-Fi password has 8 to 63 characters.";
  else if (!VEST_RE.test(s.vest)) err = "Vest ID: 3 to 40 letters, digits, - or _.";
  else if (!/^https?:\/\/[^/\s]+$/.test(s.cloud)) err = "The website must look like https://name.vercel.app";
  if (err && show) { alert(err); setState("s1", "bad", "check this"); }
  return !err;
}
$("copyBtn").onclick = async () => {
  try { await navigator.clipboard.writeText($("dashLink").href); $("copied").textContent = "copied"; }
  catch { $("copied").textContent = $("dashLink").href; }
};

function setState(id, cls, text) { $(id).className = "state " + cls; $(id).textContent = text; }
function dot(id, cls) { $(id).className = "dot " + (cls || ""); }
function logger(id) {
  return msg => { const el = $(id); el.textContent += msg + (msg.endsWith("\n") ? "" : "\n"); el.scrollTop = el.scrollHeight; };
}
function bar(id, frac) { $(id + "Wrap").hidden = false; $(id).style.width = Math.round(frac * 100) + "%"; }

async function getManifest() {
  if (!manifest) {
    const r = await fetch("/firmware/manifest.json", { cache: "no-store" });
    if (!r.ok) throw new Error("firmware list not found on the website (HTTP " + r.status + ")");
    manifest = await r.json();
  }
  return manifest;
}
async function getFile(path, want) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(path + ": HTTP " + r.status);
  const b = new Uint8Array(await r.arrayBuffer());
  if (want && await sha256hex(b) !== want) throw new Error(path + ": download damaged (checksum), try again");
  return b;
}

if (!("serial" in navigator)) {
  $("noSerial").hidden = false;
  for (const b of ["picoBtn", "picoAnyBtn", "camBtn", "camCfgBtn"]) $(b).disabled = true;
}

// ------------------------------------------------------------------------------------------- Pico
const py = v => JSON.stringify(String(v));     // a JSON string is also a valid Python string literal
function secretsPy(s) {
  return "# written by the Vision Vest setup page\n" +
    `WIFI_SSID = ${py(s.ssid)}\nWIFI_PASSWORD = ${py(s.pass)}\nCLOUD_URL = ${py(s.cloud)}\nVEST_ID = ${py(s.vest)}\n`;
}

$("picoMpyBtn").onclick = () => { $("mpyBox").hidden = !$("mpyBox").hidden; };
$("mpySaveBtn").onclick = async () => {
  const log = logger("picoLog");
  try {
    const m = await getManifest();
    if (!window.showSaveFilePicker) { $("mpyLink").click(); return; }
    log("Downloading MicroPython " + m.micropython.version + " ...");
    const data = await getFile("/firmware/" + m.micropython.file, m.micropython.sha256);
    const h = await window.showSaveFilePicker({ suggestedName: "micropython-pico2w.uf2",
      types: [{ description: "Pico firmware", accept: { "application/octet-stream": [".uf2"] } }] });
    const w = await h.createWritable();
    await w.write(data);
    await w.close();
    log("MicroPython saved. The Pico restarts by itself. Wait 5 s, then click Install on the Pico.");
  } catch (e) {
    if (e.name === "AbortError") return;
    log("Could not save there (" + e.message + "). Use \"download it\" and drag the file onto the RP2350 drive.");
  }
};

$("picoBtn").onclick = () => installPico(true);
$("picoAnyBtn").onclick = () => installPico(false);

// The list shows only boards that run MicroPython (USB ID 2E8A). A new Pico, or one in BOOTSEL mode, is only a
// USB drive: then nothing is listed, and Chrome reports that as "no port selected" - explain what to do.
async function installPico(filtered) {
  if (!checkSettings()) return;
  const s = settings(), log = logger("picoLog");
  let port, link;
  try {
    port = await navigator.serial.requestPort(filtered ? { filters: [{ usbVendorId: PICO_VID }] } : {});
  } catch {
    $("noPicoBox").hidden = false; $("mpyBox").hidden = false;   // nothing chosen: most often no MicroPython yet
    $("noPicoBox").scrollIntoView({ behavior: "smooth", block: "center" });
    return;
  }
  $("noPicoBox").hidden = true;
  $("picoLog").textContent = ""; $("picoChecks").hidden = false; ["pc1", "pc2", "pc3"].forEach(d => dot(d, ""));
  $("picoBtn").disabled = true;
  setState("s2", "busy", "installing ...");
  try {
    const m = await getManifest();
    try { link = await SerialLink.fromWebSerial(port, 115200); }
    catch (e) { throw new Error("Could not open the Pico's port (" + e.message + "). Close Thonny and other tabs that use it, unplug and plug in the Pico, and try again."); }
    const repl = new RawRepl(link, log);
    log("Stopping the program on the Pico ...");
    try { await repl.enter(); }
    catch (e) { $("mpyBox").hidden = false; throw new Error("The Pico did not answer. If it is new, put MicroPython on it first (see below)."); }
    const impl = (await repl.exec("import sys\nprint(sys.implementation.name, '%d.%d.%d' % sys.implementation.version[:3], sys.platform)")).trim();
    log("Found: " + impl);
    if (!impl.includes("rp2")) log("Warning: this does not look like a Pico (" + impl + ").");
    const files = [];
    for (const f of m.pico.files) files.push([f.name, await getFile("/firmware/pico/" + f.name, f.sha256)]);
    files.splice(files.length - 1, 0, ["secrets.py", new TextEncoder().encode(secretsPy(s))]);   // before main.py
    const total = files.reduce((a, [, b]) => a + b.length, 0);
    let done = 0;
    for (const [name, bytes] of files) {
      log("Copying " + name + " (" + bytes.length + " bytes)");
      await repl.writeFile(name, bytes, n => bar("picoBar", (done + n) / total));
      done += bytes.length;
    }
    dot("pc1", "ok");
    log("All files copied and checked. Restarting the Pico ...");
    // watch its console: it prints the Wi-Fi and cloud state (config.DEBUG = True)
    let out = "";
    link.listeners.push(t => { out += t; for (const line of t.split(/\r?\n/)) if (line.trim()) log("  pico> " + line.trim()); });
    await repl.softReset();
    dot("pc2", "busy"); dot("pc3", "busy");
    const t0 = Date.now();
    let wifi = false, cloud = false;
    while (Date.now() - t0 < 45000 && !(wifi && cloud)) {
      await sleep(500);
      if (!wifi && /Wi-Fi: connected/.test(out)) { wifi = true; dot("pc2", "ok"); }
      if (!cloud && /Cloud: connected|cloud True/.test(out)) { cloud = true; dot("pc3", "ok"); }
      const bad = out.match(/ERROR: (Wi-Fi: (wrong password|network not found|connection failed)[^\r\n]*)/);
      if (bad) { dot("pc2", "bad"); throw new Error(bad[1] + ". Check the Wi-Fi name and password in step 1, then install again."); }
    }
    if (!wifi) { dot("pc2", "bad"); throw new Error("The Pico did not join the Wi-Fi within 45 s. Is it 2.4 GHz and in range?"); }
    if (!cloud) { dot("pc3", "bad"); throw new Error("The Pico is on the Wi-Fi but did not reach " + s.cloud + ". Does this Wi-Fi have internet?"); }
    setState("s2", "ok", "done");
    log("The Pico is installed and online. You can unplug it.");
  } catch (e) {
    setState("s2", "bad", "not finished");
    log("PROBLEM: " + e.message);
  } finally {
    if (link) await link.close();
    $("picoBtn").disabled = false;
  }
}

// ------------------------------------------------------------------------------------------- camera
async function loadEsptool() {
  return await import("/vendor/esptool.js");
}

$("camBtn").onclick = () => installCamera(true);
$("camCfgBtn").onclick = () => installCamera(false);

async function installCamera(flash) {
  if (!checkSettings()) return;
  const s = settings(), log = logger("camLog");
  $("camLog").textContent = ""; $("camChecks").hidden = false; ["cc1", "cc2", "cc3", "cc4"].forEach(d => dot(d, ""));
  document.querySelector("#cc1").nextSibling.textContent = "firmware written";
  let port;
  try { port = await navigator.serial.requestPort({ filters: CAM_FILTERS }); }
  catch {
    try { port = await navigator.serial.requestPort(); } catch { return; }   // any serial port
  }
  $("camBtn").disabled = $("camCfgBtn").disabled = true;
  setState("s3", "busy", flash ? "installing ..." : "sending ...");
  let link;
  try {
    if (flash) {
      const m = await getManifest();
      const parts = [];
      for (const p of m.esp32cam.parts) parts.push({ data: await getFile("/firmware/esp32cam/" + p.name, p.sha256), address: p.offset });
      const total = parts.reduce((a, p) => a + p.data.length, 0);
      const { ESPLoader, Transport } = await loadEsptool();
      const transport = new Transport(port, false);
      const terminal = { clean() {}, writeLine: t => log(t), write: t => { if (t.trim()) log(t); } };
      const esp = new ESPLoader({ transport, baudrate: 460800, terminal, debugLogging: false });
      log("Connecting to the camera board ...");
      const chip = await esp.main();
      log("Chip: " + chip);
      if (!/ESP32-S3/i.test(chip)) throw new Error("This is a " + chip + ", not an ESP32-S3. Choose the camera's port.");
      await esp.writeFlash({
        fileArray: parts, flashSize: "keep", flashMode: "keep", flashFreq: "keep", eraseAll: false, compress: true,
        reportProgress: (i, written, size) => {
          const prev = parts.slice(0, i).reduce((a, p) => a + p.data.length, 0);
          bar("camBar", (prev + written * parts[i].data.length / size) / total);
        },
      });
      bar("camBar", 1);
      dot("cc1", "ok");
      log("Firmware " + m.esp32cam.version + " written. Restarting the camera ...");
      await esp.after("hard_reset");
      await transport.disconnect();
      await sleep(500);
    } else {
      document.querySelector("#cc1").nextSibling.textContent = "firmware: kept (settings only)";
      dot("cc1", "");
    }

    // talk to the camera program at 115200 baud: send the settings, then watch it connect
    link = await SerialLink.fromWebSerial(port, 115200);
    let out = "";
    link.listeners.push(t => { out += t; for (const line of t.split(/\r?\n/)) if (line.trim()) log("  cam> " + line.trim()); });
    try { await port.setSignals({ dataTerminalReady: false, requestToSend: true }); await sleep(120);
          await port.setSignals({ dataTerminalReady: false, requestToSend: false }); } catch {}   // reset (EN) on base boards
    const cfg = "VV-CONFIG " + JSON.stringify({ ssid: s.ssid, pass: s.pass, cloud: s.cloud, vest: s.vest }) + "\n";
    let t0 = Date.now(), saved = false;
    while (Date.now() - t0 < 25000 && !saved) {
      await link.write(cfg);
      for (let i = 0; i < 10 && !saved; i++) { await sleep(200); saved = out.includes("VV-OK"); }
      if (/VV-ERROR[^\r\n]*/.test(out)) throw new Error(out.match(/VV-ERROR([^\r\n]*)/)[1].trim());
    }
    if (!saved) throw new Error("The camera did not answer. Press RST on the base board and click the button again." +
      (flash ? "" : " If it never had the Vision Vest firmware, use Install on the camera."));
    dot("cc2", "ok");
    log("Settings saved on the camera. It restarts and joins the Wi-Fi ...");
    dot("cc3", "busy"); dot("cc4", "busy");
    out = "";
    t0 = Date.now();
    let wifi = false, cloud = false, lastInfo = 0;
    while (Date.now() - t0 < 60000 && !(wifi && cloud)) {
      await sleep(300);
      if (!wifi && /VV-WIFI-OK/.test(out)) { wifi = true; dot("cc3", "ok"); }
      if (!cloud && /"cloud_ok":true/.test(out)) { cloud = true; dot("cc4", "ok"); }
      if (/camera init failed/.test(out)) log("The camera sensor did not start: check the ribbon cable (the rest still works).");
      if (wifi && Date.now() - lastInfo > 3000) { lastInfo = Date.now(); await link.write("VV-INFO\n"); }
    }
    if (!wifi) { dot("cc3", "bad"); throw new Error("The camera did not join the Wi-Fi within 60 s. Check the name and password (step 1), then use Only send the Wi-Fi settings."); }
    if (!cloud) { dot("cc4", "bad"); throw new Error("The camera is on the Wi-Fi but no pictures reached " + s.cloud + " yet. Check the camera ribbon and that this Wi-Fi has internet."); }
    setState("s3", "ok", "done");
    log("The camera is installed and sending pictures. You can unplug it.");
  } catch (e) {
    setState("s3", "bad", "not finished");
    log("PROBLEM: " + (e && e.message || e));
  } finally {
    if (link) await link.close();
    else { try { await port.close(); } catch {} }
    $("camBtn").disabled = $("camCfgBtn").disabled = false;
  }
}

window.__setup = { settings, secretsPy };       // for tests
