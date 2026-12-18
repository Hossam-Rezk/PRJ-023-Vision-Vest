// test_voice.mjs - the dashboard really plays sound: after a tap on Start the 9 voice clips are loaded,
// the AudioContext runs, and the demo walk speaks its commands. Also: "Device voice" on a computer without
// speech voices (like this test browser) falls back to the built-in voice by itself.
//   node scripts/test_voice.mjs <base url>        (needs Playwright + Chromium)
import { createRequire } from "node:module";
import { execSync } from "node:child_process";
const require = createRequire(import.meta.url);
let pw;
try { pw = require("playwright"); } catch { pw = require(execSync("npm root -g").toString().trim() + "/playwright"); }
const base = process.argv[2] || "http://localhost:3000";
let fails = 0;
const check = (ok, name, extra = "") => { fails += !ok; console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`); };

const browser = await pw.chromium.launch();               // normal autoplay rules: sound only after a tap
const page = await browser.newPage();
const errors = [];
page.on("pageerror", e => errors.push(e.message));
await page.goto(`${base}/?vest=voice-test&source=demo`);
await page.evaluate(() => localStorage.removeItem("vv.muted"));
await page.click("#startBtn");                            // a real tap
await page.waitForFunction(() => window.__voice && Object.keys(window.__voice.buffers).length === 9, null, { timeout: 30000 });
const st = await page.evaluate(() => ({ state: __voice.ctx.state, n: Object.keys(__voice.buffers).length,
  dur: Object.fromEntries(Object.entries(__voice.buffers).map(([k, b]) => [k, +b.duration.toFixed(2)])) }));
check(st.state === "running", "sound is allowed after the tap on Start", st.state);
check(st.n === 9 && Object.values(st.dur).every(d => d > 0.8 && d < 3), "9 voice clips decoded (0.8-3 s each)", JSON.stringify(st.dur));
await page.waitForTimeout(34000);                         // one full demo walk (32 s)
const played = await page.evaluate(() => __voice.played.map(p => p[1] + "/" + p[2]));
console.log("   spoken:", played.join(", "));
for (const k of ["READY", "FORWARD", "RIGHT", "LEFT", "STOP"]) check(played.includes(k + "/built-in"), `demo speaks ${k}`);
check((await page.textContent("#voice")) === "built-in voice", "Devices panel shows the voice", await page.textContent("#voice"));
check((await page.textContent("#muteBtn")) === "Mute voice", "mute button says what it does");

// mute / unmute
await page.click("#muteBtn");
const n0 = await page.evaluate(() => __voice.played.length);
await page.waitForTimeout(6000);
check(await page.evaluate(n => __voice.played.length === n, n0), "muted: nothing is played");
await page.click("#muteBtn");

// device voice: this test browser has no speech voices, so it must fall back to the built-in clips
await page.selectOption("#voiceMode", "device");
await page.waitForTimeout(2500);
const dv = await page.evaluate(() => ({ ok: __voice.deviceOk, last: __voice.played.slice(-2).map(p => p[1] + "/" + p[2]) }));
check(dv.ok === false && dv.last.includes("READY/built-in"), "silent device voice -> built-in voice takes over", JSON.stringify(dv));
await page.selectOption("#voiceMode", "builtin");
check(!errors.length, "no errors in the page", errors.join(" | "));
await browser.close();
console.log(`\nRESULT: ${fails ? "FAIL" : "PASS"}`);
process.exit(fails ? 1 : 0);
