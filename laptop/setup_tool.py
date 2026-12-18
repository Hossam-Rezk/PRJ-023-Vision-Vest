"""setup_tool.py - does every setup step for the Vision Vest. Started by setup.bat / setup.sh.

    setup.bat               all steps, in order
    setup.bat wifi          only ask the Wi-Fi name and password again
    setup.bat pico          only copy the firmware to the Pico (installs MicroPython first if needed)
    setup.bat esp32         only build and upload the camera sketch
    setup.bat model         only download / check the YOLO model
    setup.bat firewall      only allow the UDP port in the Windows firewall
    setup.bat voice         only test the voice
    setup.bat test-pico     run tests/hwtest.py on the Pico (buzzer, distance, battery)

Every step can be run again at any time. Nothing here changes the code: only secrets.py / secrets.h
(Wi-Fi) are written.
"""
import glob
import io
import json
import os
import platform
import re
import shutil
import string
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PICO_DIR = os.path.join(ROOT, "pico")
CAM_DIR = os.path.join(ROOT, "esp32cam")
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
import settings as S  # noqa: E402

PICO_FILES = ["config.py", "sensors.py", "alerts.py", "cloud.py", "net.py", "secrets.py", "main.py"]  # main.py last
ESP32_URL = "https://espressif.github.io/arduino-esp32/package_esp32_index.json"
ESP32_FQBN = "esp32:esp32:esp32s3"
ESP32_OPTIONS = {"FlashSize": "16M", "PSRAM": "opi", "PartitionScheme": "huge_app",
                 "CDCOnBoot": "default", "FlashMode": "qio", "UploadSpeed": "460800"}
MPY_PAGE = "https://micropython.org/download/RPI_PICO2_W/"
PICO_VID = 0x2E8A
USB_SERIAL_VIDS = {0x1A86: "CH340", 0x10C4: "CP210x", 0x0403: "FTDI", 0x303A: "ESP32-S3 USB"}
IS_WIN = os.name == "nt"
RESULTS = []


# ============================================================================ helpers
def title(t):
    print("\n" + "=" * 70 + "\n  " + t + "\n" + "=" * 70)


def ok(msg):
    print("  [OK]   " + msg)


def fail(msg):
    print("  [FAIL] " + msg)


def info(msg):
    print("         " + msg)


def ask(prompt, default=""):
    try:
        v = input("  > " + prompt + (" [%s]" % default if default else "") + ": ").strip()
    except EOFError:
        v = ""
    return v or default


def yes(prompt, default=True):
    v = ask(prompt + (" (Y/n)" if default else " (y/N)")).lower()
    return default if not v else v.startswith("y")


def record(step, good, note=""):
    RESULTS.append((step, good, note))
    return good


def download(url, dest=None):
    req = urllib.request.Request(url, headers={"User-Agent": "VisionVest-setup"})
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        buf = io.BytesIO()
        got = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            buf.write(chunk)
            got += len(chunk)
            if total:
                print("\r         downloading %d %%" % (got * 100 // total), end="", flush=True)
        if total:
            print()
    data = buf.getvalue()
    if dest:
        with open(dest, "wb") as f:
            f.write(data)
    return data


def serial_ports():
    try:
        from serial.tools import list_ports
    except ImportError:
        fail("pyserial is missing: run setup.bat again")
        return []
    return list(list_ports.comports())


def run(cmd, timeout=None, show=True, cwd=None):
    """Run a command, stream its output, return (code, output)."""
    if show:
        info("$ " + " ".join(('"%s"' % c if " " in str(c) else str(c)) for c in cmd))
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd,
                         encoding="utf-8", errors="replace")
    out = []
    t0 = time.time()
    for line in p.stdout:
        out.append(line)
        if show:
            print("         " + line.rstrip()[:150])
        if timeout and time.time() - t0 > timeout:
            p.kill()
            out.append("TIMEOUT\n")
            break
    p.wait()
    return p.returncode, "".join(out)


# ============================================================================ Wi-Fi
DEFAULT_CLOUD_URL = "https://vision-vest.vercel.app"   # the Vision Vest cloud dashboard (Vercel)
SECRET_KEYS = ("WIFI_SSID", "WIFI_PASSWORD", "CLOUD_URL", "VEST_ID")


def read_secrets():
    path = os.path.join(PICO_DIR, "secrets.py")
    vals = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            m = re.match(r'\s*(%s)\s*=\s*(.+)$' % "|".join(SECRET_KEYS), line)
            if m:
                try:
                    vals[m.group(1)] = eval(m.group(2), {})   # our own file: a plain string literal
                except Exception:
                    pass
    return vals


def read_wifi():
    v = read_secrets()
    return v.get("WIFI_SSID", ""), v.get("WIFI_PASSWORD", "")


def c_string(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_wifi(ssid, pw, cloud_url=DEFAULT_CLOUD_URL, vest_id="vest-1"):
    with open(os.path.join(PICO_DIR, "secrets.py"), "w", encoding="utf-8") as f:
        f.write("# written by setup.bat - Wi-Fi and cloud dashboard for the Pico. Run 'setup.bat wifi' to change it.\n")
        f.write("WIFI_SSID = %r\nWIFI_PASSWORD = %r\n" % (ssid, pw))
        f.write("CLOUD_URL = %r     # \"\" = no cloud dashboard\nVEST_ID = %r\n" % (cloud_url, vest_id))
    with open(os.path.join(CAM_DIR, "secrets.h"), "w", encoding="utf-8") as f:
        f.write("// written by setup.bat - Wi-Fi and cloud dashboard for the camera. Run 'setup.bat wifi' to change it.\n")
        f.write("#pragma once\n#define WIFI_SSID     %s\n#define WIFI_PASSWORD %s\n" % (c_string(ssid), c_string(pw)))
        f.write("#define CLOUD_URL     %s   // \"\" = no cloud dashboard\n#define VEST_ID       %s\n"
                % (c_string(cloud_url), c_string(vest_id)))


def ask_cloud(v):
    info("Cloud dashboard: the Pico and the camera also send to a website, so any phone can show the vest")
    info("and speak the directions. Press Enter for the default, or type - to switch it off.")
    url = ask("Cloud dashboard address", v.get("CLOUD_URL") or DEFAULT_CLOUD_URL).strip().rstrip("/")
    if url in ("-", "off", "none"):
        url = ""
    elif not url.startswith(("https://", "http://")):
        url = "https://" + url
    while True:
        vest = ask("Vest ID (letters, digits, - or _; open the dashboard with ?vest=<this>)", v.get("VEST_ID") or "vest-1")
        if re.match(r"^[A-Za-z0-9_-]{3,40}$", vest):
            break
        info("3 to 40 letters, digits, - or _ please")
    return url, vest


def step_wifi(force=False):
    title("Step 1 - Wi-Fi network (the Pico, the camera and this laptop all join it)")
    v = read_secrets()
    ssid, pw = v.get("WIFI_SSID", ""), v.get("WIFI_PASSWORD", "")
    has_cloud = "CLOUD_URL" in v and "VEST_ID" in v
    if ssid and not force:
        ok('Wi-Fi already set: "%s"' % ssid)
        if has_cloud:
            ok("cloud dashboard: %s  vest %s" % (v["CLOUD_URL"] or "off", v["VEST_ID"]))
        if not yes("Keep it?"):
            ssid = ""
    if not ssid or force:
        info("Use your phone's hotspot or a 2.4 GHz router. 5 GHz-only networks do NOT work.")
        info('iPhone hotspot: turn on "Maximize Compatibility". Connect this laptop to the same network.')
        while True:
            ssid = ask("Wi-Fi name (exactly, capitals matter)", ssid)
            if ssid:
                break
        pw = ask("Wi-Fi password (8 or more characters)", pw)
        url, vest = ask_cloud(v)
        write_wifi(ssid, pw, url, vest)
        ok("saved in pico/secrets.py and esp32cam/secrets.h")
        if url:
            ok("dashboard: %s/?vest=%s" % (url, vest))
    elif not has_cloud:
        url, vest = ask_cloud(v)
        write_wifi(ssid, pw, url, vest)
        ok("cloud settings added to pico/secrets.py and esp32cam/secrets.h")
    elif not os.path.exists(os.path.join(CAM_DIR, "secrets.h")):
        write_wifi(ssid, pw, v["CLOUD_URL"], v["VEST_ID"])
    return record("Wi-Fi settings", True, ssid)


# ============================================================================ firewall
def step_firewall():
    title("Step 2 - allow the Pico and the camera through the firewall")
    if not IS_WIN:
        info("Not Windows: nothing to do (if you use a firewall, allow UDP port %d)." % S.LISTEN_PORT)
        return record("Firewall", True, "not needed")
    rule = "VisionVest UDP %d" % S.LISTEN_PORT
    code, out = run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + rule], show=False)
    if code == 0 and rule in out:
        ok("firewall rule already present")
        return record("Firewall", True, "present")
    info("Windows will ask for permission (a blue 'User Account Control' window). Click Yes.")
    args = 'advfirewall firewall add rule name="%s" dir=in action=allow protocol=UDP localport=%d profile=any' % (
        rule, S.LISTEN_PORT)
    ps = "Start-Process netsh -ArgumentList '%s' -Verb RunAs -Wait -WindowStyle Hidden" % args.replace("'", "''")
    run(["powershell", "-NoProfile", "-Command", ps], show=False)
    code, out = run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + rule], show=False)
    if code == 0 and rule in out:
        ok("firewall rule added: UDP %d in" % S.LISTEN_PORT)
        return record("Firewall", True)
    fail("rule not added. When Windows later asks about python.exe, tick BOTH Private and Public and Allow.")
    return record("Firewall", False, "allow python.exe when Windows asks")


# ============================================================================ YOLO model
def step_model():
    title("Step 3 - download and test the AI model (YOLO11n, about 6 MB)")
    try:
        import numpy as np
        from detector import YoloDetector
        det = YoloDetector(S)
        img = np.zeros((480, 640, 3), np.uint8)
        det.detect(img)
        det.detect(img)
        ok("model ready: %s, one picture takes %.0f ms on this laptop" % (S.YOLO_MODEL, det.ms))
        if det.ms > 300:
            info("That is slow. Close other programs, or set YOLO_IMGSZ = 256 in laptop/settings.py.")
        return record("AI model", True, "%.0f ms per picture" % det.ms)
    except SystemExit as e:
        fail(str(e))
    except Exception as e:
        fail("model failed: %s (check the internet connection, then run: setup.bat model)" % e)
    return record("AI model", False)


# ============================================================================ voice
def step_voice():
    title("Step 4 - voice test")
    try:
        import pyttsx3
        e = pyttsx3.init()
        e.setProperty("rate", S.SPEECH_RATE)
        e.say("Vision Vest voice test. Obstacle ahead. Go left.")
        e.runAndWait()
        heard = yes("Did you hear the voice from the laptop (or your earphones)?")
        if not heard:
            info("Check the laptop volume and which speaker / earphones Windows uses for sound.")
        return record("Voice", heard)
    except Exception as e:
        fail("speech engine not working: %s" % e)
        return record("Voice", False, "the program will print messages instead")


# ============================================================================ Pico
def find_pico():
    for p in serial_ports():
        if p.vid == PICO_VID:
            return p.device
    return None


def find_bootsel_drive():
    """The drive a Pico in BOOTSEL mode shows (it holds INFO_UF2.TXT)."""
    cands = []
    if IS_WIN:
        cands = ["%s:\\" % d for d in string.ascii_uppercase]
    else:
        cands = glob.glob("/media/*/*") + glob.glob("/run/media/*/*") + glob.glob("/Volumes/*")
    for c in cands:
        f = os.path.join(c, "INFO_UF2.TXT")
        try:
            if os.path.exists(f):
                text = open(f, errors="replace").read()
                return c, ("RP2350" in text)
        except OSError:
            pass
    return None, False


def install_micropython(drive):
    info("Downloading the newest MicroPython for the Pico 2 W ...")
    try:
        page = download(MPY_PAGE).decode("utf-8", "replace")
        links = re.findall(r'href="(/resources/firmware/RPI_PICO2_W-\d{8}-v[\d.]+\.uf2)"', page)
        if not links:
            raise RuntimeError("no firmware link on " + MPY_PAGE)
        url = "https://micropython.org" + links[0]
        name = url.rsplit("/", 1)[1]
        os.makedirs(TOOLS, exist_ok=True)
        local = os.path.join(TOOLS, name)
        if not os.path.exists(local):
            download(url, local)
        info("Copying %s to the Pico (%s) ..." % (name, drive))
        shutil.copy(local, os.path.join(drive, name))
    except Exception as e:
        fail("MicroPython install failed: %s" % e)
        info("By hand: open %s, download the .uf2 file and drag it onto the RP2350 drive." % MPY_PAGE)
        return False
    for _ in range(40):                     # the Pico restarts and shows up as a serial port
        time.sleep(0.5)
        if find_pico():
            ok("MicroPython installed")
            return True
    fail("the Pico did not come back after the install. Unplug it and plug it back in.")
    return False


def mpremote(port, *args, timeout=120):
    return run([sys.executable, "-m", "mpremote", "connect", port, *args], timeout=timeout)


def step_pico():
    title("Step 5 - firmware onto the Raspberry Pi Pico 2 W")
    if not os.path.exists(os.path.join(PICO_DIR, "secrets.py")):
        step_wifi()
    info("Plug the Pico into this laptop with a USB DATA cable. Close Thonny if it is open.")
    info("Unplug the POWER LINK (P4 from P5, next to the MT3608) while you do this.")
    port = find_pico()
    if not port:
        ask("Press Enter when the Pico is plugged in")
        port = find_pico()
    if not port:
        drive, is2350 = find_bootsel_drive()
        if drive:
            info("Found a Pico in BOOTSEL mode at %s (no MicroPython yet)." % drive)
            if not is2350:
                fail("That drive is not a Pico 2 / RP2350. This project needs the Pico 2 W.")
                return record("Pico firmware", False)
            if not install_micropython(drive):
                return record("Pico firmware", False)
            port = find_pico()
        else:
            fail("no Pico found.")
            info("1) Try another USB cable (many are charge-only).")
            info("2) New Pico: hold the white BOOTSEL button, plug it in, release, then run 'setup.bat pico'.")
            return record("Pico firmware", False, "not found")
    ok("Pico on " + port)
    missing = [f for f in PICO_FILES if not os.path.exists(os.path.join(PICO_DIR, f))]
    if missing:
        fail("missing files in pico/: " + ", ".join(missing))
        return record("Pico firmware", False)
    code, out = run([sys.executable, "-m", "mpremote", "connect", port, "cp", *PICO_FILES, ":", "+", "reset"],
                    timeout=120, cwd=PICO_DIR)
    if code != 0:
        fail("copy failed.")
        low = out.lower()
        if "busy" in low or "denied" in low or "in use" in low:
            info("Another program uses the Pico's port (Thonny?). Close it and run: setup.bat pico")
        else:
            info("Unplug the Pico, take out the power link, plug the Pico back in and run: setup.bat pico")
        return record("Pico firmware", False)
    ok("firmware copied: " + ", ".join(PICO_FILES))
    info("Pico console for 10 s (you should see 'Wi-Fi: connected, IP ...'):")
    watch_serial(port, 115200, 10, reset=None)
    return record("Pico firmware", True, port)


def watch_serial(port, baud, seconds, reset="esp"):
    try:
        import serial
        ser = serial.Serial()
        ser.port, ser.baudrate, ser.timeout = port, baud, 0.2
        ser.dtr = False
        ser.rts = False
        ser.open()
        if reset == "esp":               # pulse EN through the programmer board: normal start
            ser.rts = True
            time.sleep(0.15)
            ser.rts = False
        t0 = time.time()
        text = ""
        while time.time() - t0 < seconds:
            line = ser.readline().decode("utf-8", "replace").rstrip()
            if line:
                text += line + "\n"
                print("         | " + line[:140])
        ser.close()
        return text
    except Exception as e:
        info("(could not open the console: %s)" % e)
        return ""


def step_test_pico():
    title("Pico hardware test (buzzer, distance sensor, battery)")
    port = find_pico()
    if not port:
        fail("no Pico found on USB")
        return record("Pico hardware test", False)
    info("Plug the POWER LINK in now (P4 onto P5: the sensor and buzzer need the battery). Keep USB plugged in.")
    ask("Press Enter when ready")
    code, out = mpremote(port, "run", os.path.join(ROOT, "tests", "hwtest.py"), timeout=150)
    good = code == 0 and "RESULT: PASS" in out
    (ok if good else fail)("hardware test " + ("passed" if good else "did not pass, see the lines above"))
    mpremote(port, "reset", timeout=20)
    return record("Pico hardware test", good)


# ============================================================================ ESP32-S3-CAM
def cli_path():
    exe = "arduino-cli.exe" if IS_WIN else "arduino-cli"
    local = os.path.join(TOOLS, exe)
    if os.path.exists(local):
        return local
    return shutil.which("arduino-cli")


def get_arduino_cli():
    p = cli_path()
    if p:
        return p
    sysname, mach = platform.system(), platform.machine().lower()
    if sysname == "Windows":
        name = "arduino-cli_latest_Windows_64bit.zip"
    elif sysname == "Darwin":
        name = "arduino-cli_latest_macOS_%s.tar.gz" % ("ARM64" if "arm" in mach else "64bit")
    else:
        name = "arduino-cli_latest_Linux_%s.tar.gz" % ("ARM64" if "aarch64" in mach else "64bit")
    info("Downloading arduino-cli (the command-line Arduino, about 30 MB) ...")
    os.makedirs(TOOLS, exist_ok=True)
    data = download("https://downloads.arduino.cc/arduino-cli/" + name)
    if name.endswith(".zip"):
        zipfile.ZipFile(io.BytesIO(data)).extractall(TOOLS)
    else:
        tarfile.open(fileobj=io.BytesIO(data)).extractall(TOOLS)
    p = cli_path()
    if p and not IS_WIN:
        os.chmod(p, 0o755)
    return p


def board_fqbn(cli):
    """Our board options, keeping only the ones this esp32 core version knows."""
    code, out = run([cli, "board", "details", "-b", ESP32_FQBN, "--format", "json",
                     "--additional-urls", ESP32_URL], show=False)
    opts = dict(ESP32_OPTIONS)
    try:
        known = {o["option"]: {v["value"] for v in o.get("values", [])}
                 for o in json.loads(out).get("config_options", [])}
        opts = {k: v for k, v in opts.items() if v in known.get(k, set())}
        dropped = set(ESP32_OPTIONS) - set(opts)
        if dropped:
            info("options not offered by this core version (left at default): " + ", ".join(sorted(dropped)))
    except (ValueError, KeyError):
        pass
    return ESP32_FQBN + ":" + ",".join("%s=%s" % kv for kv in opts.items())


def find_esp_port(before=None):
    ports = serial_ports()
    for p in ports:
        if p.vid in USB_SERIAL_VIDS and p.vid != PICO_VID:
            return p.device, USB_SERIAL_VIDS[p.vid]
    if before is not None:                       # any port that appeared after the user plugged it in
        new = [p.device for p in ports if p.device not in before and p.vid != PICO_VID]
        if new:
            return new[0], "unknown"
    return None, None


def step_esp32():
    title("Step 6 - camera sketch onto the ESP32-S3-CAM")
    if not os.path.exists(os.path.join(CAM_DIR, "secrets.h")):
        step_wifi()
    try:
        cli = get_arduino_cli()
    except Exception as e:
        fail("could not get arduino-cli: %s" % e)
        return record("Camera firmware", False)
    if not cli:
        fail("arduino-cli not found after download")
        return record("Camera firmware", False)
    ok("arduino-cli: " + cli)

    code, out = run([cli, "core", "list", "--additional-urls", ESP32_URL], show=False)
    if "esp32:esp32" not in out:
        info("Installing the ESP32 board package. First time only: 10-20 minutes and about 1.5 GB.")
        run([cli, "core", "update-index", "--additional-urls", ESP32_URL], timeout=900)
        code, out = run([cli, "core", "install", "esp32:esp32", "--additional-urls", ESP32_URL], timeout=3600)
        if code != 0:
            fail("ESP32 board package install failed (internet?). Run: setup.bat esp32")
            return record("Camera firmware", False)
    code, out = run([cli, "core", "list"], show=False)
    m = re.search(r"esp32:esp32\s+(\S+)", out)
    ok("ESP32 board package " + (m.group(1) if m else "installed"))

    fqbn = board_fqbn(cli)
    build = os.path.join(ROOT, "tools", "build-esp32cam")
    info("Building the sketch (first build takes a few minutes) ...")
    code, out = run([cli, "compile", "--fqbn", fqbn, "--output-dir", build, CAM_DIR], timeout=1800)
    if code != 0:
        fail("the sketch did not build. The error is in the lines above.")
        return record("Camera firmware", False, "build error")
    ok("sketch built")

    info("Now put the ESP32-S3-CAM on its programmer base board (camera ribbon in place).")
    info("Take it OFF the vest's 5 V wires first. Plug the base board's micro-USB into this laptop.")
    before = [p.device for p in serial_ports()]
    port, chip = find_esp_port()
    if not port:
        ask("Press Enter when it is plugged in")
        port, chip = find_esp_port(before)
    if not port:
        fail("no USB serial port found. Try another micro-USB cable. Windows may need the CH340 driver:")
        info("https://www.wch-ic.com/downloads/CH341SER_EXE.html")
        return record("Camera firmware", False, "port not found")
    ok("programmer board on %s (%s)" % (port, chip))
    for attempt in (1, 2):
        code, out = run([cli, "upload", "-p", port, "--fqbn", fqbn, "--input-dir", build, CAM_DIR], timeout=300)
        if code == 0:
            break
        fail("upload failed.")
        if attempt == 1:
            info("Put the board in download mode by hand: hold IO0, press and release RST, release IO0.")
            ask("Press Enter to try again")
    if code != 0:
        return record("Camera firmware", False, "upload failed")
    ok("camera sketch uploaded")
    info("Camera console for 20 s (look for 'Camera OK: sensor ...' and 'Stream: http://...'):")
    text = watch_serial(port, 115200, 20)
    if "Camera OK" in text:
        m = re.search(r"sensor (\S+)", text)
        ok("camera sensor: " + (m.group(1) if m else "?"))
    elif "camera init failed" in text:
        fail("the camera did not start: reseat the ribbon cable (latch open, contacts down, latch closed).")
        info("If it still fails, the board's camera pin map differs: see esp32cam/camera_pins.h.")
    m = re.search(r"(http://[\d.]+/stream)", text)
    if m:
        ok("stream address: " + m.group(1))
    elif "Wi-Fi" in text:
        info("No IP yet: check the Wi-Fi name and password (setup.bat wifi), and that the network is 2.4 GHz.")
    return record("Camera firmware", "Camera OK" in text, (m.group(1) if m else ""))


# ============================================================================ main
STEPS = {"wifi": lambda: step_wifi(force=True), "firewall": step_firewall, "model": step_model,
         "voice": step_voice, "pico": step_pico, "esp32": step_esp32, "test-pico": step_test_pico}


def main(argv):
    print("\nVision Vest setup. Every step can be repeated later on its own (see README).")
    if argv:
        for a in argv:
            if a not in STEPS:
                print("Unknown step '%s'. Steps: %s" % (a, ", ".join(STEPS)))
                return 2
            STEPS[a]()
    else:
        step_wifi()
        step_firewall()
        step_model()
        step_voice()
        if yes("Copy the firmware to the Pico now?"):
            step_pico()
        if yes("Build and upload the camera sketch now?"):
            step_esp32()
    title("Summary")
    for step, good, note in RESULTS:
        print("  %-6s %-20s %s" % ("OK" if good else "FAIL", step, note))
    if all(g for _, g, _ in RESULTS):
        print("\n  Everything is set. Put the boards on the vest, insert the power link, then run start.bat")
        with open(os.path.join(ROOT, ".venv", "setup.done"), "w") as f:
            f.write(time.ctime())
        return 0
    print("\n  Fix the FAIL lines, then run only that step again, e.g.  setup.bat esp32")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
