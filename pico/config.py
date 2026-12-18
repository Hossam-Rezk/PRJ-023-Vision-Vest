# config.py - EVERY Pico setting in one place: pins, thresholds, Wi-Fi link, timing.
#
# Pin numbers: "GPxx" is the name printed in the pinout. The physical pin (1-40) is in the comment.
# The same pins are in hardware.json (the wiring guide is drawn from it) and tests/config_match_test.py
# fails if the two ever disagree. Do not move a wire without changing the pin here too.
#
# The Wi-Fi name and password are NOT here: setup.bat writes them into secrets.py.

# --------------------------------------------------------------------------- pins
TRIG_PIN = 14          # GP14, physical pin 19 -> HC-SR04 Trig (3.3 V output is enough)
ECHO_PIN = 15          # GP15, physical pin 20 <- HC-SR04 Echo through the 1 k / 2 k divider
BUZZER_PIN = 16        # GP16, physical pin 21 -> R4 1 k -> S8050 base (buzzer on 5 V)
BATTERY_ADC_PIN = 28   # GP28 / ADC2, physical pin 34 <- battery + through R5 (in wire P8) / R6 100 k
METER_ADC_PIN = 26     # GP26 / ADC0, physical pin 31 - ONLY for tests/mt3608_meter.py (optional)
STATUS_LED = "LED"     # the Pico 2 W's own green LED (no extra part)

# --------------------------------------------------------------------------- distance alert zones (cm)
# The buzzer is the local fail-safe. It works with no Wi-Fi and no laptop.
#   farther than WARN_CM   -> silent
#   WARN_CM .. FAST_CM     -> beeps, getting faster as you get closer
#   FAST_CM .. STOP_CM     -> fast beeps
#   closer than STOP_CM    -> continuous tone
# Walking speed is about 1.2 m/s, so 150 cm gives about 1.2 s of warning.
# Calibrate: walk slowly toward a wall. If the warning starts too late for you, raise WARN_CM.
WARN_CM = 150
FAST_CM = 80
STOP_CM = 50

BEEP_ON_MS = 60            # length of one beep
SLOW_GAP_MS = 600          # silence between beeps at WARN_CM
FAST_GAP_MS = 120          # silence between beeps at FAST_CM
VERY_FAST_GAP_MS = 60      # silence between beeps between FAST_CM and STOP_CM

# --------------------------------------------------------------------------- HC-SR04
MIN_RANGE_CM = 2           # anything shorter is treated as a bad echo
MAX_RANGE_CM = 400         # the HC-SR04's limit; farther = "nothing in front" (silent)
PING_EVERY_MS = 60         # >= 60 ms so the last echo has died away (datasheet advice)
MEDIAN_WINDOW = 5          # median of the last 5 readings removes single bad echoes
SOUND_CM_PER_US = 0.0343   # speed of sound at about 20 C. At 35 C use 0.0352.
NO_ECHO_FAULT_COUNT = 10   # this many pings in a row with no echo pulse at all -> sensor fault

# --------------------------------------------------------------------------- battery (one 18650 cell)
# The divider halves the voltage: 4.2 V full -> 2.1 V at GP28.
BATTERY_DIVIDER_RATIO = 2.0   # (100 k + 100 k) / 100 k
BATTERY_CAL = 1.00            # measure the pack with a multimeter, then set CAL = meter_V / shown_V
BATTERY_LOW_V = 3.40          # spoken warning + 3 short beeps every minute
BATTERY_CRITICAL_V = 3.25     # charge now; the cells' protection cuts off at about 2.5 V
BATTERY_NOT_WIRED_V = 2.50    # below this the sense wire is missing (or the power link is out)
BATTERY_EVERY_MS = 1000

# --------------------------------------------------------------------------- link to the laptop (UDP)
# No laptop IP is needed: the Pico broadcasts until the laptop answers, then talks to it directly.
LAPTOP_IP = None            # None = find the laptop automatically. Only if that fails: "192.168.43.10"
LAPTOP_PORT = 5005          # the laptop listens here (same number as laptop/settings.py)
PICO_PORT = 5006            # the Pico listens here for the laptop's "ack"
SEND_EVERY_MS = 100         # distance packets: 10 per second
HEARTBEAT_EVERY_MS = 1000   # heartbeat packet: once a second
ACK_TIMEOUT_MS = 5000       # no ack for 5 s -> go back to broadcasting
WIFI_RETRY_MS = 15000       # not connected after 15 s -> start the connection again
WIFI_POWER_SAVE = False     # False = lowest delay (uses a few mA more)

# --------------------------------------------------------------------------- cloud dashboard (Vercel, HTTPS)
# The Pico also sends its packets to the cloud dashboard, so a phone anywhere can show the vest and speak.
# The address and the vest ID normally come from secrets.py (`setup.bat wifi` asks for them).
# CLOUD_URL = None switches the cloud off; the buzzer and the laptop link work the same either way.
CLOUD_URL = "https://vision-vest.vercel.app"   # used when secrets.py has no CLOUD_URL
VEST_ID = "vest-1"          # used when secrets.py has no VEST_ID. Open the dashboard with ?vest=<this>
CLOUD_EVERY_MS = 250        # one HTTPS request every 250 ms carries the last 2-3 distance packets
CLOUD_TIMEOUT_MS = 4000     # no answer for this long -> reconnect
CLOUD_ONLINE_MS = 5000      # the LED stays on while the cloud answered within this time

# --------------------------------------------------------------------------- safety and debug
# The watchdog restarts the Pico if the program ever hangs. It is only switched on when the Pico
# runs from the battery (no USB), so it never interrupts setup.bat copying files over USB.
USE_WATCHDOG = True
WATCHDOG_MS = 8000         # > the slowest step: opening the cloud connection (DNS + TLS, up to ~6 s)

DEBUG = True               # True = print readings and errors on the USB console (Thonny / mpremote)
