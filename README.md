# PRJ-023 Vision Vest: Smart AI Navigation Assistant

A chest-mounted aid for visually impaired users. The **Pico 2 W** measures the distance ahead with an
**HC-SR04** and beeps a **buzzer** faster as obstacles get closer. That buzzer is the local fail-safe:
it works without Wi-Fi and without the laptop. The **ESP32-S3-CAM** streams video to a **laptop**.
The laptop runs **YOLO11n**, splits the picture into left / center / right, adds the distance and
speaks "Stop", "Go left", "Go right" or "Path clear".

> **This is an aid, not a replacement for a white cane.** The sensor looks straight ahead at chest height.
> It does not see steps down, kerbs, holes or things at head height.

```
 18650 (one cell) -> TP4056 -> power link -> MT3608 5.0 V -> 5 V rail -> Pico, HC-SR04, buzzer, ESP32-S3-CAM
 (cell, TP4056, power link, MT3608 and battery indicator are soldered together OFF the breadboard)

 HC-SR04 -> Pico 2 W --(buzzer, local)                 Laptop: YOLO + zones + distance -> voice
               \--- Wi-Fi UDP, distance 10/s ------->  (start.bat)
 ESP32-S3-CAM ----- Wi-Fi MJPEG video -------------->
```

## Three steps

| # | What | How |
|---|---|---|
| 1 | **Wire it** | Follow `docs/PRJ-023_Hardware_Wiring_Guide.pdf` (Steps A-H). |
| 2 | **Set it up** (once) | Open **https://vision-vest.vercel.app/setup.html** in Chrome or Edge and plug in each board (see below). Or, with the repo: **`setup.bat`**. |
| 3 | **Start it** (every time) | On the phone, open **https://vision-vest.vercel.app/?vest=&lt;your vest ID&gt;** and press Start. Or, on a laptop on the same Wi-Fi: **`start.bat`**. |

**No hardware yet?** Open **https://vision-vest.vercel.app/?source=demo**, or run `start.bat --demo`.

## Use it from the link only: https://vision-vest.vercel.app

Nothing has to be downloaded or installed: no repo, no `setup.bat`, no Python, no Arduino.

**Once, on a computer with Chrome or Edge** (Windows, Mac, Linux or ChromeOS) and a USB cable:
1. Open **https://vision-vest.vercel.app/setup.html** (or the dashboard's **Set up the vest** link).
2. Type the **Wi-Fi name and password** (2.4 GHz, with internet; a phone hotspot is fine) and a **vest ID**.
3. Plug in the **Pico** and click **Install on the Pico**. A new Pico first needs MicroPython: click
   **The Pico is new**, hold BOOTSEL while plugging it in, and save the file onto the RP2350 drive.
4. Plug in the **camera** on its programmer base board and click **Install on the camera** (about a minute).
5. Each step shows a green check when the device has joined the Wi-Fi and reached the website.

**Every day, on the phone:** switch on the hotspot and the vest, open the link the setup page shows
(`https://vision-vest.vercel.app/?vest=<your vest ID>`), press **Start**, and keep the screen on.

To change the Wi-Fi later, open the setup page again: **Install on the Pico** and
**Only send the Wi-Fi settings** (camera).

What the setup page does, all from the website itself:
- Pico: talks to MicroPython over USB (Web Serial, raw REPL), copies `pico/*.py`, writes `secrets.py`,
  checks every file's SHA-256 on the board, restarts it and watches it join the Wi-Fi and the website.
- Camera: flashes the prebuilt firmware in `esp32cam/firmware/` with esptool-js, then sends
  `VV-CONFIG {"ssid", "pass", "cloud", "vest"}` over serial; the camera keeps it in its flash (NVS).
- The site serves the firmware it installs. `cloud/firmware.json` pins every file by commit and SHA-256;
  MicroPython 1.29.0 for the Pico 2 W comes from micropython.org at build time, also SHA-256 checked.
- The Wi-Fi password stays in the browser tab (not on the website) and on the devices.

`setup.bat` / `start.bat` (laptop, same Wi-Fi) still work as described below.

## Cloud dashboard (Vercel)

The Pico and the camera send their data over Wi-Fi and the internet to the website. Any phone or laptop
that opens the page runs **YOLO11n in the browser**, applies the same navigation rules and **speaks** the directions.

```
 Pico 2 W ----- HTTPS, distance 4 requests/s ------>  vision-vest.vercel.app  <---- phone / laptop browser:
 ESP32-S3-CAM - HTTPS, 2.5 frames/s + status ------>   /api/pico  /api/cam          YOLO11n (ONNX, in the page)
                                                        /api/state                  + distance -> rules -> voice
```

Picture sources on the dashboard (top right): **Vest camera** (the ESP32 through the website),
**This device's camera** (the phone's own camera, with the Pico distance), **Demo** (no hardware).
The first start downloads the 11 MB model; after that it is cached.

**Voice.** The dashboard speaks with its own recorded voice (`cloud/public/voice/*.mp3`, made by
`cloud/scripts/make_voice.sh`), so it works in every browser, also where the device has no speech voice
installed. **Device voice** (top right) uses the phone's or computer's own voice instead and switches back by
itself if that stays silent. Sound starts after the tap on **Start**; if a phone blocks it later, tap **Test voice**.
On an iPhone it also plays with the silent switch on.

How it fits with the rest:
- The **buzzer** still runs on the Pico alone. It does not need Wi-Fi, the cloud or the page.
- The **laptop** (`start.bat`) still works on the same Wi-Fi as before. The Pico sends UDP to the laptop and
  HTTPS to the cloud at the same time.
- The Pico LED is **steady** when the laptop *or* the cloud answers. The camera LED is **green** when it streams
  to the laptop *or* uploads to the cloud.
- The Pico opens its HTTPS connection **only while the buzzer is silent**, because opening it takes up to
  about 1.5 s. After that the connection stays open and nothing waits.
- Anyone who knows the vest ID can see the vest's data. Pick an ID that is hard to guess if that matters.
  The devices do not check the server's certificate (they have no certificate store), but the data is encrypted.
- Delay: about 0.5-1.5 s from the camera to the spoken word, more on a slow hotspot.
- Free Vercel plan: every request counts. The vest makes about 6.5 requests per second (about 23,000 per hour)
  and each open dashboard makes 4 per second. Watch the usage page in Vercel if you run it for many hours.

| What | Where |
|---|---|
| The web app (page, API, model) | `cloud/`: `public/index.html`, `public/app.js`, `public/nav.js`, `lib/core.js`, `api/*.js` |
| The model weights | `cloud/public/models/yolo11n.onnx` (YOLO11n, COCO, 80 classes; the build checks its SHA-256) |
| Pico HTTPS uploader | `pico/cloud.py`; settings `CLOUD_URL`, `VEST_ID`, `CLOUD_EVERY_MS` in `pico/config.py` / `secrets.py` |
| Camera uploader | `esp32cam/esp32cam.ino` (`cloudTask`); `CLOUD_URL`, `VEST_ID` in `secrets.h`, `CLOUD_FRAME_MS` in the sketch |
| Setup page | `cloud/public/setup.html`, `setup.js`, `mpy.js` (MicroPython raw REPL over Web Serial) |
| Device firmware it installs | `cloud/firmware.json` (run `node cloud/scripts/update_firmware.mjs` after changing `pico/` or `esp32cam/firmware/`) |
| Run the web app locally | `cd cloud && npm install && npm run build && node scripts/dev.mjs` → http://localhost:3000 |
| Deploy your own copy | Import the repo in Vercel with **Root Directory = `cloud`**, or `cd cloud && npx vercel --prod` |

Tests for the cloud part:
- `python tests/cloud_test.py`: the real `pico/cloud.py` against the live site (11 checks).
- `cd cloud && node scripts/test_nav.mjs`: the browser's rules give the same answers as `navigator.py` (17 cases).
- `cd cloud && node scripts/test_mpy.mjs`: the setup page's Pico installer against `scripts/fake_pico.py`,
  a stand-in that speaks MicroPython's raw REPL protocol (9 checks).
- `cd cloud && node scripts/test_setup.mjs https://vision-vest.vercel.app`: the setup page in Chromium with fake
  USB devices: installs the Pico, sends the camera's Wi-Fi settings, checks the files and settings (11 checks).
- `cd cloud && node scripts/test_voice.mjs https://vision-vest.vercel.app`: after a tap on Start the clips load,
  sound runs, the demo walk speaks every command, mute works, a silent device voice falls back (13 checks).
- `cd cloud && node scripts/test_browser.mjs https://vision-vest.vercel.app`: a fake Pico and camera
  (`scripts/sim_devices.mjs`) send to the site, and Chromium checks YOLO, distance and command (needs Playwright).

## What `setup.bat` does

It needs internet. The first run takes 15-30 minutes, most of it downloads. Every step prints `[OK]` or `[FAIL]`,
and the summary at the end lists all of them.

1. It finds Python 3.10-3.13 (3.12 preferred), makes `.venv` and installs `requirements.txt`.
2. It asks the **Wi-Fi name and password** once and writes them to `pico/secrets.py` and `esp32cam/secrets.h`.
   - Use a phone hotspot or a 2.4 GHz router.
   - On an iPhone hotspot, turn on "Maximize Compatibility".
   - The laptop must join the same network.
3. It adds a **Windows firewall** rule for UDP port 5005. Click **Yes** on the blue Windows prompt.
4. It downloads the **YOLO11n model** and measures its speed on your laptop.
5. It runs a **voice test** through your laptop's speakers or earphones.
6. It copies the **Pico firmware**.
   - A new Pico gets MicroPython installed automatically: hold BOOTSEL while you plug it in.
   - Close Thonny first, and pull the power link apart (P4 off P5).
7. It builds and uploads the **camera sketch**.
   - It downloads `arduino-cli` and the ESP32 board package (about 1.5 GB, first time only).
   - It sets the board options for the N16R8 itself: 16 MB flash, OPI PSRAM, Huge APP partition, USB CDC
     On Boot disabled.
   - Upload from the programmer base board, **with the camera off the vest's 5 V wires**.
   - If the upload fails: hold **IO0**, press **RST**, release **IO0**.

You can run one step again: `setup.bat wifi`, `setup.bat pico`, `setup.bat esp32`, `setup.bat model`,
`setup.bat firewall`, `setup.bat voice`, `setup.bat test-pico` (this one is the Pico hardware test).

## `start.bat`

| Command | What it does |
|---|---|
| `start.bat` | Normal run with the voice and the dashboard window. Press Q or Esc to quit. |
| `start.bat --demo` | No hardware: a scripted 30-second scene that triggers every command. |
| `start.bat --demo --video walk.mp4` | A recorded walk through the real YOLO model. |
| `start.bat --mute` / `--no-window` | No voice, or no window. |
| `start.bat --no-web` | No web dashboard. |
| `start.bat --camera-url http://IP/stream` | Use a fixed camera address instead of finding it automatically. |

## Web dashboard

`start.bat` also opens the web dashboard in your browser: **http://localhost:8080**.
It needs no internet and no extra install.

It shows:
- the live camera picture with the Left / Center / Right zones and the YOLO boxes
- the spoken command and the reason for it
- the ultrasonic distance on a gauge, and a chart of the last 60 seconds
- which zones are blocked, the detections, the Pico, camera, battery and voice status
- the event log

The buttons turn the voice off and on, speak a test phrase, and pause the picture.

Settings in `laptop/settings.py`: `WEB_DASHBOARD`, `WEB_PORT` (8080), `WEB_HOST`, `WEB_OPEN_BROWSER`.
`WEB_HOST = "127.0.0.1"` means this laptop only. Set `"0.0.0.0"` to watch from a phone on the same Wi-Fi;
the page has no password, so do this only on your own hotspot.

Everything is logged to `laptop/logs/visionvest.log`: every command, every connect and disconnect, and
every error the Pico or the camera reports.

## Settings a builder may change

| File | Setting | Default | Meaning / how to calibrate |
|---|---|---|---|
| `pico/config.py` | `WARN_CM` / `FAST_CM` / `STOP_CM` | 150 / 80 / 50 | Buzzer zones. Walk slowly toward a wall. If the warning starts too late for you, raise `WARN_CM`. |
| `pico/config.py` | `SOUND_CM_PER_US` | 0.0343 | Speed of sound at 20 °C. Use 0.0352 at 35 °C. |
| `pico/config.py` | `BATTERY_CAL` | 1.00 | Measure the pack with a meter, then set it to meter V ÷ shown V. |
| `pico/config.py` | `BATTERY_LOW_V` | 3.40 | Battery-low warning. Keep it the same as in `laptop/settings.py`. |
| `pico/config.py` | `LAPTOP_IP` | None | Only if automatic discovery fails (some networks block broadcasts). |
| `pico/config.py` | `DEBUG` | True | Prints readings and errors on the USB console. |
| `pico/secrets.py` | `CLOUD_URL`, `VEST_ID` | vision-vest.vercel.app, vest-1 | Cloud dashboard address and vest name (`setup.bat wifi`). `CLOUD_URL = ""` switches the cloud off. |
| `esp32cam/esp32cam.ino` | `CAM_FRAME_SIZE`, `CAM_JPEG_QUALITY` | VGA, 14 | Use QVGA if the camera resets ("Brownout") or the video lags. |
| `esp32cam/esp32cam.ino` | `WIFI_TX_POWER` | 15 dBm | Lower it to 11 dBm against brownouts. Raise it for range. |
| `esp32cam/esp32cam.ino` | `CAM_VFLIP`, `CAM_HMIRROR` | 0, 0 | Set them if the picture is upside down or mirrored. |
| `esp32cam/camera_pins.h` | camera pins | ESP32-S3-EYE map | Change these only if the console prints "camera init failed" after you have reseated the ribbon cable. |
| `laptop/settings.py` | `YOLO_IMGSZ`, `YOLO_CONF` | 320, 0.35 | Speed against accuracy. |
| `laptop/settings.py` | `NEAR_HEIGHT` | 0.35 | How tall a box must be (share of the picture) to block a zone. |
| `laptop/settings.py` | `STOP_CM`, `WARN_CM`, `PREFER_SIDE` | 50, 150, right | Navigation rules. |
| `laptop/settings.py` | `COOLDOWN_S`, `PHRASES`, `SPEAK_FORWARD` | — | What is spoken, and how often. |

After you change a setting:
- `pico/config.py`: run `setup.bat pico`.
- The sketch: run `setup.bat esp32`.
- `laptop/settings.py`: just restart `start.bat`.

## Buzzer patterns (Pico, local)

| Sound | Meaning |
|---|---|
| 1 beep at power-on | The buzzer works. |
| 2 short beeps | The Pico joined the Wi-Fi. |
| Slow → fast beeps | Obstacle between 150 and 80 cm. |
| Very fast beeps | Obstacle between 80 and 50 cm. |
| Continuous tone | Obstacle closer than 50 cm. |
| 1 long beep every 10 s | Distance sensor fault: check its wires. |
| 3 short beeps every minute | Battery low. |

**Pico LED:**
- Fast blink: no Wi-Fi.
- Slow blink: Wi-Fi is up but neither the laptop nor the cloud has answered.
- Steady: connected to the laptop or to the cloud dashboard.

**Camera RGB LED:**
- Blue blink: joining the Wi-Fi.
- Dim green blink: waiting for the laptop.
- Green: streaming to the laptop or uploading to the cloud.
- Red: camera fault.

## Spoken commands (laptop)

The rules are tried in this order. The first one that matches decides the command.

1. The distance is under 50 cm → **"Stop. Obstacle ahead."** The camera cannot overrule this.
2. The center zone is free **and** the distance is 150 cm or more → **"Path clear."**
3. Something is ahead: in the center zone, or closer than 150 cm.
   - If only one side is free → **"Go left"** or **"Go right"** toward the free side.
   - If both sides are free → toward the clearer side. On a tie, `PREFER_SIDE`.
4. Something is ahead and both sides are blocked → **"Stop."**

Status messages:
- "Distance sensor lost."
- "Camera lost."
- "Battery low. Please charge."

YOLO knows 80 everyday object classes. It does **not** see walls, doors, poles or stairs. That is why
the ultrasonic distance always takes part in the decision.

## Messages between the devices

All messages are UDP JSON on port 5005, in this format:
`{"type", "src", "seq", "ts", "values": {...}, "ok": {...}}`

| type | from | values | ok |
|---|---|---|---|
| `dist` (10/s) | pico | `dist_cm` (null = nothing in range), `raw_cm`, `status`, `buzzer` | `ultrasonic`, `battery` |
| `hb` (1/s) | pico | `uptime_s`, `batt_v`, `batt_state`, `rssi`, `errors`, `fw`, `watchdog` | `ultrasonic`, `battery`, `wifi`, `laptop` |
| `error` | pico / cam | `msg` | – |
| `cam_hello` (every 2 s) | cam | `ip`, `url`, `sensor`, `fps`, `rssi`, `streaming`, `psram`, `errors` | `camera`, `wifi` |
| `ack` (1/s, to Pico port 5006) | laptop | `port` | `laptop` |

How the devices find each other:
- The Pico broadcasts until the laptop's `ack` arrives, then sends straight to the laptop.
- The camera always broadcasts its stream URL, so the laptop learns it.
- No IP address has to be typed anywhere.

## Tests

| Test | Needs hardware? | Command |
|---|---|---|
| All tests that need no hardware | no | `.venv\Scripts\python tests\run_all.py` |
| Pins, ports and breadboard netlist agree | no | `.venv\Scripts\python tests\config_match_test.py` |
| Navigation logic (17 cases) | no | `.venv\Scripts\python tests\logic_test.py` |
| Pico firmware on simulated hardware | no | `.venv\Scripts\python tests\sim_pico_test.py` |
| Web dashboard (17 checks) | no | `.venv\Scripts\python tests\web_test.py` |
| YOLO weights: load, known picture, speed | no | `.venv\Scripts\python tests\model_test.py` |
| YOLO accuracy (mAP) at imgsz 320 and 640 | no (internet once) | `.venv\Scripts\python tests\model_test.py --map` |
| Pico cloud uploader against the live dashboard | no (internet) | `.venv\Scripts\python tests\cloud_test.py` |
| Pico: buzzer, 30 cm / 100 cm, battery | Pico | `setup.bat test-pico` |
| Laptop receives the Pico's packets | Pico + Wi-Fi | `.venv\Scripts\python tests\link_test.py` |
| Camera stream and frames per second | camera + Wi-Fi | `.venv\Scripts\python tests\stream_test.py` |
| Set the MT3608 without a multimeter | Pico | `tests/mt3608_meter.py` in Thonny |

Each test prints PASS or FAIL. Stop `start.bat` before you run `link_test` or `stream_test`.

## Troubleshooting

| Problem | Fix |
|---|---|
| Dashboard says "Pico: never seen" | The vest ID in the page must match `VEST_ID` (`setup.bat wifi`). The Wi-Fi needs internet. On the Pico console (Thonny) look for `Cloud:` lines. |
| Dashboard: "Waiting for the vest camera" | Check the camera LED is green and its serial console shows `Cloud:` without upload errors. Run `setup.bat esp32` after `setup.bat wifi`. |
| No sound on the dashboard | Tap **Test voice**. Check the button reads **Mute voice** (not *Unmute voice*) and the phone's media volume is up. Keep the page in front with the screen on. |
| The window says `pico: waiting` | The Pico and the laptop must be on the same Wi-Fi. Run `setup.bat firewall`. If the Pico LED blinks fast, run `setup.bat wifi` then `setup.bat pico`. |
| Setup page: "This browser cannot talk to USB devices" | Use Chrome or Edge on a computer. Safari, Firefox and phones cannot install the vest. |
| Setup page: the Pico is not in the list ("No compatible devices found") | Click **USB check**: it lists every USB device and says what it is. Usually the Pico has no MicroPython yet (or is in BOOTSEL mode): follow **The Pico is new**. An older **Pico W** (drive RPI-RP2) needs the Pico W MicroPython, not the Pico 2 W one. Use a data USB cable. Close Thonny. |
| Setup page: the camera is not in the list | Click **USB check** in step 3. A CH340 base board without a port needs the CH340 driver (Windows Update, optional driver updates). |
| Setup page: the camera does not connect | Hold IO0, press and release RST, release IO0, click **Install on the camera** again. |
| Setup page: "the save failed" after saving MicroPython | If the RP2350 / RPI-RP2 drive disappeared, it worked: the Pico restarted with MicroPython. |
| `cam: waiting for camera` | Check the camera LED: red = ribbon, blue = Wi-Fi. Try `start.bat --camera-url http://IP/stream`; the IP is printed by `setup.bat esp32`. |
| The camera resets again and again | The battery is low, or the MT3608 is overloaded. Charge, then lower the frame size and the Wi-Fi power. |
| No voice | Run `setup.bat voice` and check which output device Windows uses. |
| YOLO is slow (over 200 ms) | Set `YOLO_IMGSZ = 256`, close other programs, and keep the laptop plugged in. |
| The laptop sleeps when the lid closes | Windows → Control Panel → Power Options → "Choose what closing the lid does" → **Do nothing**. |

## Project layout

```
PRJ-023-Vision-Vest/
  setup.bat / setup.sh        one-time setup of everything
  start.bat / start.sh        run (or --demo)
  requirements.txt
  hardware.json               ONE data file: pins, holes, wires, parts (the wiring guide is drawn from it)
  pico/        config.py  sensors.py  alerts.py  net.py  cloud.py  main.py  secrets_example.py
  esp32cam/    esp32cam.ino  camera_pins.h  secrets_example.h
  laptop/      app.py  settings.py  link.py  video.py  detector.py  navigator.py  speech.py  setup_tool.py
               web.py  web/index.html (the web dashboard)
  cloud/       the Vercel web app: public/ (page, YOLO11n weights), api/, lib/, scripts/ (build, dev server, tests)
  tests/       run_all.py  config_match_test.py  logic_test.py  sim_pico_test.py  link_test.py
               stream_test.py  web_test.py  model_test.py  cloud_test.py  hwtest.py (Pico)  mt3608_meter.py (Pico)
  docs/        PRJ-023_Hardware_Wiring_Guide.pdf  make_wiring_guide.py  figures.py
```

To rebuild the wiring guide after you change `hardware.json`, run `python docs/make_wiring_guide.py`.

## Limits

- **One forward ultrasonic beam.** It is about 15° wide at chest height. It misses steps down, kerbs,
  holes and head-height obstacles. Soft or angled surfaces can return no echo.
- **Wi-Fi and AI add delay.** Video, YOLO and speech together take about 1-2 s before a word is spoken.
  The buzzer reacts in under 0.1 s.
- **Power.** One 18650 gives about 3 hours. One MT3608 powers everything with little spare. The camera is set to save power. On the
  vest, solder the circuit instead of using a breadboard.
- **Camera pin map.** The ESP32-S3-CAM pin map is inferred from the board, not confirmed with a
  schematic.
