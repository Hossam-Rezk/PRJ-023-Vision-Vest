// test_mpy.mjs - the setup page's Pico installer (public/mpy.js) against a stand-in Pico (scripts/fake_pico.py).
//   node scripts/test_mpy.mjs
// Copies the real Pico firmware (../pico/*.py) the way the setup page does, then checks every file byte for byte.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { SerialLink, RawRepl } from "../public/mpy.js";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const dir = mkdtempSync(join(tmpdir(), "fakepico-"));
const dev = spawn("python3", ["-u", join(ROOT, "scripts/fake_pico.py")], { cwd: dir });
const link = new SerialLink(async d => { dev.stdin.write(d); });
dev.stdout.on("data", d => link.feed(new Uint8Array(d)));
let console_ = ""; link.listeners.push(t => { console_ += t; });

let fails = 0;
const check = (ok, name, extra = "") => { fails += !ok; console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`); };
await new Promise(r => setTimeout(r, 600));                // main.py is running and printing
const repl = new RawRepl(link, m => console.log("  ", m));
try {
  await repl.enter();
  check(true, "stops main.py (Ctrl-C) and enters the raw REPL");
  check((await repl.exec("print(6*7)")).trim() === "42", "runs code and returns its output");
  await repl.exec("x = 5");
  check((await repl.exec("print(x+1)")).trim() === "6", "keeps variables between blocks");
  let err = ""; try { await repl.exec("1/0"); } catch (e) { err = e.message; }
  check(err.includes("ZeroDivisionError"), "returns the board's error text", JSON.stringify(err.split("\n").pop()));
  const files = ["config.py", "sensors.py", "alerts.py", "cloud.py", "net.py", "main.py"];
  const t0 = Date.now();
  for (const f of files) await repl.writeFile(f, readFileSync(join(ROOT, "..", "pico", f)));
  await repl.writeFile("secrets.py", 'WIFI_SSID = "My \\"Net\\""\nWIFI_PASSWORD = "p@ss"\nCLOUD_URL = "https://vision-vest.vercel.app"\nVEST_ID = "vest-1"\n');
  const same = files.every(f => readFileSync(join(dir, f)).equals(readFileSync(join(ROOT, "..", "pico", f))));
  check(same, "copies the 6 firmware files byte for byte", `${Date.now() - t0} ms`);
  check(!existsSync(join(dir, "main.py.tmp")), "no half-written files left");
  const list = await repl.listFiles();
  check(list.some(f => f.name === "secrets.py" && f.size > 50), "lists the files on the board", list.map(f => f.name).join(" "));
  const big = new Uint8Array(70000).map((_, i) => (i * 7919) & 255);
  await repl.writeFile("blob.bin", big);
  check(readFileSync(join(dir, "blob.bin")).equals(Buffer.from(big)), "binary file of 70 kB, all 256 byte values");
  console_ = "";
  await repl.softReset();
  await link.readUntil("Wi-Fi: connecting to", 3000);
  check(console_.includes('Wi-Fi: connecting to My "Net"'), "soft reset starts main.py with the new Wi-Fi settings");
} catch (e) { check(false, "unexpected error", e.stack); }
dev.kill();
console.log(`\nRESULT: ${fails ? "FAIL" : "PASS"}`);
process.exit(fails ? 1 : 0);
