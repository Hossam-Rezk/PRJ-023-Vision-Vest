# mt3608_meter.py - use the Pico as a voltmeter to set the MT3608 to 5.0 V (ONLY if you have no multimeter).
# Runs ON the Pico (Thonny: open, Run). Wiring: Hardware Wiring Guide, "No multimeter?" box:
#   MT3608 VOUT+ -> 100 k -> GP26 (pin 31) -> 10 k -> GND, and MT3608 VOUT- -> GND.
# The 100 k / 10 k divider makes even 28 V safe for the Pico (28 V -> 2.5 V).
# Turn the MT3608's brass screw slowly until the reading is 5.0 V. Stop with Ctrl+C.
import time
from machine import ADC, Pin
import config as cfg

RATIO = 11.0          # (100 k + 10 k) / 10 k. With other resistors: (top + bottom) / bottom.
CAL = 1.00            # if you later check with a meter: CAL = meter_V / shown_V

adc = ADC(Pin(cfg.METER_ADC_PIN))
print("MT3608 meter. Target 5.00 V (4.95 - 5.10 is fine).")
while True:
    total = 0
    for _ in range(64):
        total += adc.read_u16()
    v = total / 64 / 65535 * 3.3 * RATIO * CAL
    if v > 5.6:
        hint = "TOO HIGH - turn the screw the other way. Do NOT connect anything yet."
    elif v > 5.10:
        hint = "a little high"
    elif v >= 4.95:
        hint = "GOOD - leave the screw here"
    elif v > 1.0:
        hint = "a little low"
    else:
        hint = "about 0 V: is the power link in? is the divider wired?"
    print("MT3608 output: %5.2f V   %s" % (v, hint))
    time.sleep_ms(400)
