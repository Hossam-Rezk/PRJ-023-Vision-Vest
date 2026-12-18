"""cloud_test.py - runs the REAL Pico cloud uploader (pico/cloud.py) on this computer against the cloud
dashboard, then reads the dashboard's API back. No Pico needed.

Checks: the HTTPS connection opens, packets are accepted, the main loop is never blocked once connected
(every poll() returns quickly), the dashboard sees the distance and the heartbeat, a dropped connection
is opened again, and a bad vest ID is refused.

    .venv\\Scripts\\python tests\\cloud_test.py                       (the address in pico/config.py)
    .venv\\Scripts\\python tests\\cloud_test.py https://my-app.vercel.app
    python tests/cloud_test.py local                                 (starts cloud/scripts/dev.mjs; needs Node)
"""
import json
import os
import random
import subprocess
import sys
import time
import types
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pico"))

# MicroPython time functions
time.ticks_ms = lambda: int(time.monotonic() * 1000)
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
time.sleep_ms = lambda ms: time.sleep(ms / 1000)

import config as cfg  # noqa: E402

url = sys.argv[1] if len(sys.argv) > 1 else cfg.CLOUD_URL
server = None
if url == "local":
    port = 3000 + random.randint(100, 900)
    server = subprocess.Popen(["node", os.path.join(ROOT, "cloud", "scripts", "dev.mjs"), str(port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = "http://127.0.0.1:%d" % port
    time.sleep(1.0)
url = url.rstrip("/")
vest = "test-%06d" % random.randint(0, 999999)
secrets = types.ModuleType("secrets")
secrets.CLOUD_URL, secrets.VEST_ID = url, vest
sys.modules["secrets"] = secrets
cfg.DEBUG = False

import cloud  # noqa: E402

results = []
errors = []


def check(name, good, detail=""):
    results.append(bool(good))
    print("%-4s %-58s %s" % ("PASS" if good else "FAIL", name, detail))


def state():
    with urllib.request.urlopen("%s/api/state?vest=%s&noframe=1" % (url, vest), timeout=10) as r:
        return json.loads(r.read())


def run(c, seconds, dist):
    """Main-loop stand-in: a distance packet every 100 ms, poll() every 2 ms. Returns the slowest poll."""
    slowest = 0
    t_end = time.ticks_ms() + seconds * 1000
    t_send = 0
    seq = [0]
    while time.ticks_ms() < t_end:
        now = time.ticks_ms()
        if now >= t_send:
            t_send = now + 100
            seq[0] += 1
            c.add({"type": "dist", "src": "pico", "seq": seq[0], "ts": now,
                   "values": {"dist_cm": dist, "raw_cm": dist, "status": "warn", "buzzer": "beeping"},
                   "ok": {"ultrasonic": True, "battery": True}})
            if seq[0] % 10 == 0:
                c.add({"type": "hb", "src": "pico", "seq": seq[0], "ts": now,
                       "values": {"uptime_s": seq[0] // 10, "batt_v": 3.87, "batt_state": "ok", "rssi": -60,
                                  "errors": 0, "fw": "test", "watchdog": False},
                       "ok": {"ultrasonic": True, "battery": True, "wifi": True, "laptop": False}})
        connected_before = c.sock is not None
        t0 = time.monotonic()
        c.poll(now, True, True)
        dt = (time.monotonic() - t0) * 1000
        if connected_before and c.sock is not None:
            slowest = max(slowest, dt)
        time.sleep(0.002)
    return slowest


print("cloud:", url, " vest:", vest)
try:
    c = cloud.Cloud(cfg, errors.append)
    check("cloud link is on", c.enabled, "%s%s" % (c.host, c.path))
    t0 = time.monotonic()
    slowest = run(c, 6, 123.4)
    check("packets accepted (about 4 requests per second)", c.posts_ok >= 12,
          "%d ok, %d failed, %d connection(s)" % (c.posts_ok, c.posts_fail, c.connects))
    check("one kept-alive connection (no new handshake per request)", c.connects == 1, "%d" % c.connects)
    check("main loop never blocked once connected (slowest poll < 60 ms)", slowest < 60, "%.1f ms" % slowest)
    check("online() is true", c.online(time.ticks_ms()))
    st = state()
    p = st.get("pico") or {}
    check("dashboard sees the distance", p.get("dist", {}).get("dist_cm") == 123.4, str(p.get("dist", {}).get("dist_cm")))
    check("dashboard sees the heartbeat (battery)", (p.get("hb") or {}).get("batt_v") == 3.87)
    # the server's history is best effort (the cache may drop a point; the dashboard keeps its own copy)
    check("dashboard gets the distance history", len(p.get("history", [])) >= 15, "%d points" % len(p.get("history", [])))

    c.close()                                        # like a Wi-Fi hiccup
    run(c, 3, 77.0)
    st = state()
    check("connection opened again after a drop", c.connects == 2 and st["pico"]["dist"]["dist_cm"] == 77.0,
          "%d connections" % c.connects)
    check("no errors reported", not errors, "; ".join(errors))

    try:
        urllib.request.urlopen(urllib.request.Request("%s/api/pico?vest=x" % url, data=b"{}", method="POST",
                                                      headers={"Content-Type": "application/json"}), timeout=10)
        refused = False
    except urllib.error.HTTPError as e:
        refused = e.code == 400
    check("bad vest ID is refused", refused)
finally:
    if server:
        server.terminate()

print("\nRESULT: %s (%d of %d passed)" % ("PASS" if all(results) else "FAIL", sum(results), len(results)))
sys.exit(0 if all(results) else 1)
