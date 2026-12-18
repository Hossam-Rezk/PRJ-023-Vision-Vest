// update_firmware.mjs - writes cloud/firmware.json: the device files the setup page installs, with their SHA-256.
//   node cloud/scripts/update_firmware.mjs            (after committing changes in pico/ or esp32cam/firmware/)
// The build (scripts/build.mjs) copies these files into public/firmware/. When the build does not have the
// rest of the repository (an upload of cloud/ only), it downloads them from GitHub at `commit` instead,
// and refuses any file whose SHA-256 differs.
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { execSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const CLOUD = join(dirname(fileURLToPath(import.meta.url)), "..");
const REPO = join(CLOUD, "..");
const sha = b => createHash("sha256").update(b).digest("hex");
const PICO = ["config.py", "sensors.py", "alerts.py", "cloud.py", "net.py", "main.py"];   // main.py last
const CAM = [["bootloader.bin", 0x0], ["partitions.bin", 0x8000], ["boot_app0.bin", 0xe000], ["app.bin", 0x10000]];
const SITE = ["index.html", "app.js", "nav.js", "voice.js", "setup.html", "setup.js", "mpy.js"];   // the pages
const VOICE = ["STOP", "LEFT", "RIGHT", "FORWARD", "SENSOR_LOST", "SENSOR_FAULT", "CAMERA_LOST", "BATTERY_LOW", "READY"];

const file = src => { const b = readFileSync(join(REPO, src)); return { src, size: b.length, sha256: sha(b) }; };
const paths = [...PICO.map(f => "pico/" + f), ...CAM.map(([f]) => "esp32cam/firmware/" + f),
               ...VOICE.map(k => "cloud/public/voice/" + k + ".mp3"), ...SITE.map(f => "cloud/public/" + f)];
const dirty = execSync("git status --porcelain -- " + paths.join(" "), { cwd: REPO }).toString().trim();
if (dirty) { console.error("Commit these first (the build downloads them from that commit):\n" + dirty); process.exit(1); }
const commit = execSync("git rev-parse HEAD", { cwd: REPO }).toString().trim();
const fw = (readFileSync(join(REPO, "esp32cam/esp32cam.ino"), "utf8").match(/#define FW_VERSION "([^"]+)"/) || [])[1];
const picoVer = (readFileSync(join(REPO, "pico/main.py"), "utf8").match(/VERSION = "([^"]+)"/) || [])[1];

const out = {
  repo: "Hossam-Rezk/PRJ-023-Vision-Vest",
  commit,
  pico: { version: picoVer, files: PICO.map(f => ({ name: f, ...file("pico/" + f) })) },
  esp32cam: { version: fw, chip: "ESP32-S3", parts: CAM.map(([f, offset]) => ({ name: f, offset, ...file("esp32cam/firmware/" + f) })) },
  // files of the site itself: the voice clips (scripts/make_voice.sh) and the pages. A build that has them
  // (git) uses its own copies of the pages; an upload of only the small files gets them from `commit`.
  assets: [...VOICE.map(k => ({ dst: "voice/" + k + ".mp3", ...file("cloud/public/voice/" + k + ".mp3") })),
           ...SITE.map(f => ({ dst: f, site: true, ...file("cloud/public/" + f) }))],
  // MicroPython for each Pico model (the setup page saves it onto the board's BOOTSEL drive)
  micropython: {
    version: "1.29.0",
    boards: [
      { id: "pico2w", name: "Pico 2 W (RP2350)", drive: "RP2350", file: "micropython-pico2w.uf2", size: 1774080,
        url: "https://micropython.org/resources/firmware/RPI_PICO2_W-20260824-v1.29.0.uf2",
        sha256: "c49c7ed93eb7eeaaa78436b17bd4329e5d4ccbaebc1e79503ad75e0a29c4530e" },
      { id: "picow", name: "Pico W (RP2040)", drive: "RPI-RP2", file: "micropython-picow.uf2", size: 1811456,
        url: "https://micropython.org/resources/firmware/RPI_PICO_W-20260824-v1.29.0.uf2",
        sha256: "f918c0a082c6daf53e27998b7f990ba5f065db2e298b21a34024532a20786794" },
    ],
  },
};
writeFileSync(join(CLOUD, "firmware.json"), JSON.stringify(out, null, 2) + "\n");
console.log("firmware.json: commit", commit.slice(0, 7), "| pico", picoVer, "| camera", fw);
