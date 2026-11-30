# sensors.py - HC-SR04 distance (timeouts, median filter, fault detection) and battery voltage.
import time
from machine import Pin, ADC, time_pulse_us


class Ultrasonic:
    """One HC-SR04. measure() pings once and returns a Reading.

    Reading fields:
      dist_cm  filtered distance in cm, or None when nothing is in range ("clear")
      raw_cm   this ping's distance, or None
      ok       False when the sensor looks broken or unplugged
      status   "ok" | "far" | "bad" | "no_echo" | "stuck_high"
    """

    def __init__(self, cfg):
        self.cfg = cfg
        self.trig = Pin(cfg.TRIG_PIN, Pin.OUT, value=0)
        # No internal pull: the divider's 2 k to ground already holds the pin low.
        self.echo = Pin(cfg.ECHO_PIN, Pin.IN)
        # wait for an echo of MAX_RANGE plus a margin (58 us per cm, there and back)
        self.timeout_us = int(cfg.MAX_RANGE_CM * 2 / cfg.SOUND_CM_PER_US) + 2000
        self.window = []
        self.no_echo_count = 0
        self.ok = True
        self.last = Reading(None, None, True, "far")

    def _ping_us(self):
        if self.echo.value():                 # echo should be low before a ping
            return -3
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        return time_pulse_us(self.echo, 1, self.timeout_us)

    def measure(self):
        cfg = self.cfg
        t = self._ping_us()
        raw = None
        if t == -3:
            status = "stuck_high"
            self.no_echo_count += 1
        elif t == -2:                         # the echo pulse never started
            status = "no_echo"
            self.no_echo_count += 1
        elif t == -1 or t < 0:                # the pulse was longer than MAX_RANGE: nothing in front
            status = "far"
            self.no_echo_count = 0
        else:
            self.no_echo_count = 0
            raw = t * cfg.SOUND_CM_PER_US / 2
            if raw < cfg.MIN_RANGE_CM:
                status, raw = "bad", None
            elif raw > cfg.MAX_RANGE_CM:
                status, raw = "far", None
            else:
                status = "ok"

        # "far" counts as a very large distance so the filter moves toward "clear"
        if status == "ok":
            self._push(raw)
        elif status == "far":
            self._push(cfg.MAX_RANGE_CM + 1)

        self.ok = self.no_echo_count < cfg.NO_ECHO_FAULT_COUNT
        dist = self._median()
        if dist is not None and dist > cfg.MAX_RANGE_CM:
            dist = None
        if not self.ok:
            dist = None
        self.last = Reading(dist, raw, self.ok, status)
        return self.last

    def _push(self, v):
        self.window.append(v)
        if len(self.window) > self.cfg.MEDIAN_WINDOW:
            self.window.pop(0)

    def _median(self):
        if not self.window:
            return None
        s = sorted(self.window)
        return s[len(s) // 2]


class Reading:
    def __init__(self, dist_cm, raw_cm, ok, status):
        self.dist_cm = dist_cm
        self.raw_cm = raw_cm
        self.ok = ok
        self.status = status


class Battery:
    """Pack voltage through the 100 k / 100 k divider on GP28."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.adc = ADC(Pin(cfg.BATTERY_ADC_PIN))
        self.volts = None
        self.ok = False
        self.state = "unknown"      # "ok" | "low" | "critical" | "not_wired"

    def read(self):
        cfg = self.cfg
        total = 0
        for _ in range(16):
            total += self.adc.read_u16()
        v = total / 16 / 65535 * 3.3 * cfg.BATTERY_DIVIDER_RATIO * cfg.BATTERY_CAL
        # light smoothing: the ESP32's Wi-Fi bursts make the pack voltage dip for a moment
        self.volts = v if self.volts is None else self.volts * 0.8 + v * 0.2
        v = self.volts
        if v < cfg.BATTERY_NOT_WIRED_V:
            self.state, self.ok = "not_wired", False
        elif v < cfg.BATTERY_CRITICAL_V:
            self.state, self.ok = "critical", True
        elif v < cfg.BATTERY_LOW_V or (self.state == "low" and v < cfg.BATTERY_LOW_V + 0.05):
            self.state, self.ok = "low", True       # 0.05 V hysteresis: no flicker at the edge
        else:
            self.state, self.ok = "ok", True
        return v
