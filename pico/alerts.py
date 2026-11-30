# alerts.py - buzzer patterns. Never blocks: update() is called every few ms from main.py.
#
# Pattern list (also in the Software Setup part of README.md):
#   1 beep at power-on                  buzzer works
#   2 short beeps                       Wi-Fi connected
#   slow -> fast beeps                  obstacle between WARN_CM and FAST_CM
#   very fast beeps                     obstacle between FAST_CM and STOP_CM
#   continuous tone                     obstacle closer than STOP_CM
#   1 long beep every 10 s              distance sensor fault (check its wires)
#   3 short beeps every 60 s            battery low
import time
from machine import Pin


class Alerts:
    def __init__(self, cfg):
        self.cfg = cfg
        self.pin = Pin(cfg.BUZZER_PIN, Pin.OUT, value=0)
        self.on = False
        self.next_ms = time.ticks_ms()
        self.queue = []                 # one-off patterns: list of (on_ms, off_ms)
        self.last_fault_ms = None
        self.last_batt_ms = None
        self.mode = "silent"

    def _set(self, on):
        if on != self.on:
            self.on = on
            self.pin.value(1 if on else 0)

    def play(self, pattern):
        """Queue a one-off pattern, e.g. [(100, 100), (100, 0)]."""
        self.queue.extend(pattern)

    def startup(self):
        self.play([(150, 150)])

    def wifi_connected(self):
        self.play([(60, 80), (60, 200)])

    def gap_for(self, dist_cm):
        """Silence between beeps for a distance, or None = silent, 0 = continuous."""
        c = self.cfg
        if dist_cm is None or dist_cm >= c.WARN_CM:
            return None
        if dist_cm < c.STOP_CM:
            return 0
        if dist_cm < c.FAST_CM:
            return c.VERY_FAST_GAP_MS
        # linear from SLOW_GAP at WARN_CM down to FAST_GAP at FAST_CM
        f = (dist_cm - c.FAST_CM) / (c.WARN_CM - c.FAST_CM)
        return int(c.FAST_GAP_MS + f * (c.SLOW_GAP_MS - c.FAST_GAP_MS))

    def update(self, now, dist_cm, sensor_ok, battery_state):
        # obstacle alerts always win over everything else
        gap = self.gap_for(dist_cm) if sensor_ok else None
        if gap == 0:
            self.mode = "continuous"
            self.queue = []
            self._set(True)
            return
        if gap is not None:
            self.mode = "beeping"
            self.queue = []
            if time.ticks_diff(now, self.next_ms) >= 0:
                if self.on:
                    self._set(False)
                    self.next_ms = time.ticks_add(now, gap)
                else:
                    self._set(True)
                    self.next_ms = time.ticks_add(now, self.cfg.BEEP_ON_MS)
            return

        # no obstacle: status patterns
        if self.mode in ("continuous", "beeping"):
            self._set(False)
            self.mode = "silent"
        if not sensor_ok and self._due(now, "fault", 10000):
            self.play([(800, 200)])
        if battery_state in ("low", "critical") and self._due(now, "batt", 60000):
            self.play([(80, 120), (80, 120), (80, 300)])
        self._run_queue(now)

    def _due(self, now, which, every_ms):
        attr = "last_fault_ms" if which == "fault" else "last_batt_ms"
        last = getattr(self, attr)
        if last is None or time.ticks_diff(now, last) >= every_ms:
            setattr(self, attr, now)
            return True
        return False

    def _run_queue(self, now):
        if time.ticks_diff(now, self.next_ms) < 0:
            return
        if self.on:
            self._set(False)
            off = self.queue.pop(0)[1] if self.queue else 0
            self.next_ms = time.ticks_add(now, off)
        elif self.queue:
            self._set(True)
            self.next_ms = time.ticks_add(now, self.queue[0][0])

    def off(self):
        self.queue = []
        self._set(False)
