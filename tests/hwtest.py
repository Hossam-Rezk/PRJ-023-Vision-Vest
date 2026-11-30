# hwtest.py - Pico hardware test. Runs ON the Pico:  setup.bat test-pico
# (or in Thonny: open this file and press Run). The battery power link must be in.
#   Test 1  buzzer: 3 beeps
#   Test 2  HC-SR04 answers
#   Test 3  HC-SR04 at 30 cm and at 100 cm (hold a book in front of it)
#   Test 4  battery voltage
# Each test prints PASS or FAIL, the last line is RESULT: PASS / RESULT: FAIL.
import time
from machine import Pin
import config as cfg
from sensors import Ultrasonic, Battery

results = []


def check(name, good, detail=""):
    print("%-34s %s  %s" % (name, "PASS" if good else "FAIL", detail))
    results.append(good)


print("\n=== Vision Vest Pico hardware test ===")

# ------------------------------------------------------------------ 1 buzzer
print("\nTest 1: you should hear 3 short beeps now.")
bz = Pin(cfg.BUZZER_PIN, Pin.OUT, value=0)
for _ in range(3):
    bz.value(1)
    time.sleep_ms(150)
    bz.value(0)
    time.sleep_ms(200)
check("buzzer output GP%d" % cfg.BUZZER_PIN, True, "(PASS only if you HEARD 3 beeps)")

# ------------------------------------------------------------------ 2 sensor answers
print("\nTest 2: point the sensor at the room (nothing closer than 10 cm).")
time.sleep_ms(1000)
us = Ultrasonic(cfg)
counts = {}
for _ in range(20):
    r = us.measure()
    counts[r.status] = counts.get(r.status, 0) + 1
    time.sleep_ms(cfg.PING_EVERY_MS)
answers = counts.get("ok", 0) + counts.get("far", 0)
check("HC-SR04 answers", answers >= 15, str(counts))
if answers < 15:
    print("  -> 'no_echo': check VCC on the 5 V rail, GND, Trig on GP%d, the ECHO divider to GP%d."
          % (cfg.TRIG_PIN, cfg.ECHO_PIN))
    print("  -> 'stuck_high': ECHO is wired straight to 3.3 V or the divider's lower resistors are missing.")


# ------------------------------------------------------------------ 3 known distances
def hold(target, tol, seconds=15):
    print("\nTest 3: hold a book flat, %d cm in front of the sensor (measure with a ruler)." % target)
    t0 = time.ticks_ms()
    stable = []
    last_print = 0
    while time.ticks_diff(time.ticks_ms(), t0) < seconds * 1000:
        r = us.measure()
        if r.dist_cm is not None:
            stable.append(r.dist_cm)
            stable = stable[-12:]
        if time.ticks_diff(time.ticks_ms(), last_print) > 500:
            last_print = time.ticks_ms()
            print("   reading: %s cm" % (None if r.dist_cm is None else round(r.dist_cm)))
        if len(stable) == 12 and all(abs(v - target) <= tol for v in stable):
            avg = sum(stable) / len(stable)
            check("distance %d cm" % target, True, "measured %.1f cm" % avg)
            return
        time.sleep_ms(cfg.PING_EVERY_MS)
    check("distance %d cm" % target, False, "no steady reading within +/-%d cm in %d s" % (tol, seconds))


if answers >= 15:
    hold(30, 3)
    hold(100, 6)

# ------------------------------------------------------------------ 4 battery
print("\nTest 4: battery voltage (power link in).")
bt = Battery(cfg)
for _ in range(10):
    bt.read()
    time.sleep_ms(50)
good = 3.0 <= bt.volts <= 4.3
check("battery %.2f V (%s)" % (bt.volts, bt.state), good)
if bt.state == "not_wired":
    print("  -> 0 V: the power link is out, or the sense wire / 100 k divider to GP%d is missing."
          % cfg.BATTERY_ADC_PIN)

print("\nRESULT: %s (%d of %d passed)" % ("PASS" if all(results) else "FAIL", sum(results), len(results)))
