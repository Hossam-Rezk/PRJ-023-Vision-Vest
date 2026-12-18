"""sim_pico_test.py - runs the REAL Pico firmware (pico/*.py) on the laptop with simulated hardware,
talking over real UDP to the REAL laptop receiver (laptop/link.py). No Pico needed.

Checks: buzzer patterns per distance zone, median filter, out-of-range, sensor-fault detection,
error relay to the laptop log, broadcast -> ack -> unicast discovery, battery states, Wi-Fi loss.

    .venv\\Scripts\\python tests\\sim_pico_test.py
"""
import os
import socket
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pico"))
sys.path.insert(0, os.path.join(ROOT, "laptop"))

# ---------------------------------------------------------------- MicroPython time functions
time.ticks_ms = lambda: int(time.monotonic() * 1000)
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
time.sleep_ms = lambda ms: time.sleep(ms / 1000)
time.sleep_us = lambda us: None


# ---------------------------------------------------------------- fake hardware
import re as _re
_cfg_text = open(os.path.join(ROOT, "pico", "config.py")).read()
ECHO = int(_re.search(r"^ECHO_PIN\s*=\s*(\d+)", _cfg_text, _re.M).group(1))
BUZZER = int(_re.search(r"^BUZZER_PIN\s*=\s*(\d+)", _cfg_text, _re.M).group(1))
class World:
    distance_cm = 300.0       # what is in front of the sensor (None = nothing in range)
    echo_mode = "normal"      # "normal" | "no_echo" | "stuck_high"
    battery_v = 3.90
    wifi_up = True
    usb = True
    buzzer_log = []           # (ms, value)


W = World()


class Pin:
    OUT, IN = 1, 0

    def __init__(self, ident, mode=0, value=None):
        self.id = ident
        self.v = value or 0

    def value(self, v=None):
        if v is None:
            if self.id == "WL_GPIO2":
                return 1 if W.usb else 0
            if self.id == ECHO:
                return 1 if W.echo_mode == "stuck_high" else 0
            return self.v
        if self.id == BUZZER and v != self.v:
            W.buzzer_log.append((time.ticks_ms(), v))
        self.v = v


class ADC:
    def __init__(self, pin):
        self.pin = pin

    def read_u16(self):
        return int(min(65535, W.battery_v / 2.0 / 3.3 * 65535))


def time_pulse_us(pin, level, timeout):
    if W.echo_mode == "no_echo":
        return -2
    if W.distance_cm is None:
        return -1
    us = int(W.distance_cm * 2 / 0.0343)
    return us if us < timeout else -1


class WDT:
    def __init__(self, timeout):
        self.feeds = 0

    def feed(self):
        self.feeds += 1


machine = types.ModuleType("machine")
machine.Pin, machine.ADC, machine.time_pulse_us, machine.WDT = Pin, ADC, time_pulse_us, WDT
machine.reset_cause = lambda: 1
machine.PWRON_RESET, machine.WDT_RESET = 1, 3
sys.modules["machine"] = machine


class WLAN:
    PM_PERFORMANCE = 0xA11140

    def __init__(self, i):
        pass

    def active(self, v=None):
        return True

    def config(self, **kw):
        pass

    def connect(self, ssid, pw):
        pass

    def disconnect(self):
        pass

    def isconnected(self):
        return W.wifi_up

    def status(self, what=None):
        if what == "rssi":
            return -55
        return 3 if W.wifi_up else 1

    def ifconfig(self):
        return ("127.0.0.1", "255.255.255.255", "127.0.0.1", "8.8.8.8")


network = types.ModuleType("network")
network.WLAN, network.STA_IF = WLAN, 0
sys.modules["network"] = network
secrets = types.ModuleType("secrets")
secrets.WIFI_SSID, secrets.WIFI_PASSWORD = "SimNet", "password"
secrets.CLOUD_URL = ""            # no internet in this test: tests/cloud_test.py covers the cloud link
sys.modules["secrets"] = secrets


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


# ---------------------------------------------------------------- wire the two sides together
import config as cfg  # noqa: E402
import settings as S  # noqa: E402

cfg.LAPTOP_PORT = S.LISTEN_PORT = free_port()
cfg.PICO_PORT = S.PICO_PORT = free_port()
cfg.DEBUG = False
import main as pico_main  # noqa: E402
from link import DeviceLink  # noqa: E402

link = DeviceLink(S)
link.open()
link.start()
results = []


def check(name, good, detail=""):
    results.append(good)
    print("%-4s %-55s %s" % ("PASS" if good else "FAIL", name, detail))


def run_for(seconds):
    loops = int(seconds / 0.0025)
    return pico_main.main(max_loops=loops)


def buzzer_summary(t_from):
    ev = [(t, v) for t, v in W.buzzer_log if t >= t_from]
    ons = sum(1 for _, v in ev if v == 1)
    return ons, ev


print("Simulated Pico <-> real laptop receiver on UDP ports %d / %d\n" % (cfg.LAPTOP_PORT, cfg.PICO_PORT))

# 1. far: silent, packets arrive, discovery switches to unicast
W.distance_cm, t0 = 300, time.ticks_ms()
state = run_for(3.0)
ons, _ = buzzer_summary(t0 + 800)         # skip the startup beep and the Wi-Fi beeps (every start)
check("300 cm: buzzer silent", ons == 0, "%d beeps" % ons)
d, ok, fresh = link.distance()
check("laptop receives distance packets", fresh and ok and abs(d - 300) < 1, "dist=%s ok=%s fresh=%s" % (d, ok, fresh))
check("laptop found the Pico, Pico found the laptop (ack)", state["link"].laptop is not None,
      "pico->%s" % (state["link"].laptop,))
check("heartbeat with battery voltage", link.battery()[0] is not None and abs(link.battery()[0] - 3.9) < 0.05,
      str(link.battery()))
check("no packets lost on loopback", link.lost == 0, "received %d, lost %d" % (link.received, link.lost))

# 2. beeping zone
W.distance_cm, t0 = 120, time.ticks_ms()
run_for(3.0)
ons, _ = buzzer_summary(t0 + 800)
check("120 cm: beeps (slow-medium)", 3 <= ons <= 12, "%d beeps in 2.2 s" % ons)
W.distance_cm, t0 = 65, time.ticks_ms()
run_for(2.0)
ons2, _ = buzzer_summary(t0 + 800)
check("65 cm: beeps faster than at 120 cm", ons2 / 1.2 > ons / 2.2, "%d beeps in 1.2 s" % ons2)

# 3. continuous
W.distance_cm, t0 = 30, time.ticks_ms()
st = run_for(1.5)
check("30 cm: continuous tone", st["alerts"].on and st["alerts"].mode == "continuous", st["alerts"].mode)

# 4. median filter: one bad echo does not trigger the alarm
W.distance_cm = 300
run_for(1.0)
orig = machine.time_pulse_us
calls = {"n": 0}


def one_glitch(pin, level, timeout):
    calls["n"] += 1
    return int(20 * 2 / 0.0343) if calls["n"] == 20 else orig(pin, level, timeout)


machine.time_pulse_us = one_glitch
import sensors  # noqa: E402
sensors.time_pulse_us = one_glitch
t0 = time.ticks_ms()
st = run_for(2.0)
ons, _ = buzzer_summary(t0 + 800)
check("single 20 cm glitch filtered out (median of 5)", calls["n"] > 20 and ons == 0 and abs(st["sonar"].last.dist_cm - 300) < 1,
      "%d beeps, %d pings, last %s cm" % (ons, calls["n"], st["sonar"].last.dist_cm))
sensors.time_pulse_us = orig

# 5. nothing in range
W.distance_cm = None
st = run_for(1.0)
check("no echo within range -> 'clear' (None), sensor OK", st["sonar"].last.dist_cm is None and st["sonar"].ok,
      st["sonar"].last.status)

# 6. sensor fault -> error reaches the laptop log
W.distance_cm, W.echo_mode = 100, "no_echo"
st = run_for(2.0)
time.sleep(0.3)
d, ok, fresh = link.distance()
check("unplugged sensor detected as fault", not st["sonar"].ok and not ok, "laptop sees ok=%s" % ok)
check("fault message in the laptop log", any("FAULT" in m for _, _, m in link.errors),
      (link.errors[-1][2][:50] if link.errors else "none"))
W.echo_mode = "normal"
st = run_for(1.5)
check("sensor recovers", st["sonar"].ok)

# 7. battery low
W.battery_v = 3.30
st = run_for(2.5)
time.sleep(0.3)
check("battery low state sent", link.battery()[1] == "low", str(link.battery()))
W.battery_v = 3.9

# 8. Wi-Fi lost: buzzer keeps working, link recovers
W.wifi_up, W.distance_cm, t0 = False, 30, time.ticks_ms()
st = run_for(1.0)
check("Wi-Fi down: buzzer still sounds at 30 cm", st["alerts"].on, st["alerts"].mode)
W.wifi_up, W.distance_cm = True, 300
st = run_for(2.0)
time.sleep(0.3)
d, ok, fresh = link.distance()
check("Wi-Fi back: packets flow again", fresh and abs(d - 300) < 1, "dist=%s" % d)

# 9. watchdog only on battery power
W.usb = False
st = run_for(0.5)
check("battery power: program keeps running with watchdog on", st is not None)
W.usb = True

link.stop()
print("\nRESULT: %s (%d of %d passed)" % ("PASS" if all(results) else "FAIL", sum(results), len(results)))
sys.exit(0 if all(results) else 1)
