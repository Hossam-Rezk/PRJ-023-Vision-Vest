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
| 2 | **Set it up** (once) | Double-click **`setup.bat`** (Linux/macOS: `./setup.sh`). |
| 3 | **Start it** (every time) | Double-click **`start.bat`** (Linux/macOS: `./start.sh`). |

**No hardware yet?** Run `start.bat --demo`.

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
- Slow blink: Wi-Fi is up but the laptop has not answered.
- Steady: connected to the laptop.

**Camera RGB LED:**
- Blue blink: joining the Wi-Fi.
- Dim green blink: waiting for the laptop.
- Green: streaming.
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
| Pico: buzzer, 30 cm / 100 cm, battery | Pico | `setup.bat test-pico` |
| Laptop receives the Pico's packets | Pico + Wi-Fi | `.venv\Scripts\python tests\link_test.py` |
| Camera stream and frames per second | camera + Wi-Fi | `.venv\Scripts\python tests\stream_test.py` |
| Set the MT3608 without a multimeter | Pico | `tests/mt3608_meter.py` in Thonny |

Each test prints PASS or FAIL. Stop `start.bat` before you run `link_test` or `stream_test`.

## Troubleshooting

| Problem | Fix |
|---|---|
| The window says `pico: waiting` | The Pico and the laptop must be on the same Wi-Fi. Run `setup.bat firewall`. If the Pico LED blinks fast, run `setup.bat wifi` then `setup.bat pico`. |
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
  pico/        config.py  sensors.py  alerts.py  net.py  main.py  secrets_example.py
  esp32cam/    esp32cam.ino  camera_pins.h  secrets_example.h
  laptop/      app.py  settings.py  link.py  video.py  detector.py  navigator.py  speech.py  setup_tool.py
               web.py  web/index.html (the web dashboard)
  tests/       run_all.py  config_match_test.py  logic_test.py  sim_pico_test.py  link_test.py
               stream_test.py  web_test.py  model_test.py  hwtest.py (Pico)  mt3608_meter.py (Pico)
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
