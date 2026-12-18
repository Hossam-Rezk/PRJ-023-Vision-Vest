# main.py - Vision Vest Pico 2 W firmware. Runs by itself at power-on.
#
#   ultrasonic ping every 60 ms -> median filter -> buzzer (local fail-safe, no Wi-Fi needed)
#                                                -> UDP packet to the laptop every 100 ms
#                                                -> HTTPS to the cloud dashboard (if CLOUD_URL is set)
#   battery voltage every second, heartbeat every second, errors forwarded to the laptop log.
import time
import machine
from machine import Pin

import config as cfg
from sensors import Ultrasonic, Battery
from alerts import Alerts
from net import Link

VERSION = "1.1"


def usb_powered():
    """True when the USB cable gives power (Pico 2 W: VBUS is read through the Wi-Fi chip)."""
    try:
        return Pin("WL_GPIO2", Pin.IN).value() == 1
    except Exception:
        return True          # unknown -> act as if on USB (no watchdog)


def reset_reason():
    try:
        c = machine.reset_cause()
        names = {getattr(machine, "PWRON_RESET", 1): "power on",
                 getattr(machine, "WDT_RESET", 3): "watchdog restart (the program had hung)"}
        return names.get(c, "code %s" % c)
    except Exception:
        return "unknown"


def due(now, t):
    return time.ticks_diff(now, t) >= 0


def main(max_loops=None):
    led = Pin(cfg.STATUS_LED, Pin.OUT, value=0)
    alerts = Alerts(cfg)
    alerts.startup()
    sonar = Ultrasonic(cfg)
    batt = Battery(cfg)
    link = Link(cfg)
    reason = reset_reason()
    if reason.startswith("watchdog"):
        link.error("boot after " + reason)

    wdt = None
    if cfg.USE_WATCHDOG and not usb_powered():
        wdt = machine.WDT(timeout=cfg.WATCHDOG_MS)

    def feed():
        if wdt:
            wdt.feed()
    if cfg.DEBUG:
        print("Vision Vest Pico", VERSION, "| watchdog", "on" if wdt else "off (USB power)")

    now = time.ticks_ms()
    t_ping = now
    t_send = now
    t_hb = now
    t_batt = now
    t_print = now
    reading = sonar.last
    sensor_was_ok = True
    battery_state_sent = None
    boot_ms = now
    loops = 0

    while True:
        now = time.ticks_ms()
        try:
            if due(now, t_ping):
                t_ping = time.ticks_add(now, cfg.PING_EVERY_MS)
                reading = sonar.measure()
                if reading.ok != sensor_was_ok:
                    sensor_was_ok = reading.ok
                    link.error("distance sensor " + ("OK again" if reading.ok else
                               "FAULT: no echo for %d pings - check the HC-SR04 wires and the ECHO divider"
                               % cfg.NO_ECHO_FAULT_COUNT))

            if due(now, t_batt):
                t_batt = time.ticks_add(now, cfg.BATTERY_EVERY_MS)
                batt.read()
                if batt.state != battery_state_sent and batt.state in ("low", "critical"):
                    link.error("battery %s: %.2f V" % (batt.state, batt.volts))
                battery_state_sent = batt.state

            alerts.update(now, reading.dist_cm, reading.ok, batt.state)

            link.poll(now)
            # cloud dashboard: a new HTTPS connection is only opened while the buzzer is silent
            link.cloud.poll(now, link.connected, alerts.mode == "silent", feed)
            if link.just_connected:
                link.just_connected = False
                alerts.wifi_connected()

            if due(now, t_send):
                t_send = time.ticks_add(now, cfg.SEND_EVERY_MS)
                link.send("dist",
                          {"dist_cm": None if reading.dist_cm is None else round(reading.dist_cm, 1),
                           "raw_cm": None if reading.raw_cm is None else round(reading.raw_cm, 1),
                           "status": reading.status, "buzzer": alerts.mode},
                          {"ultrasonic": reading.ok, "battery": batt.ok})
                link.flush_errors()

            if due(now, t_hb):
                t_hb = time.ticks_add(now, cfg.HEARTBEAT_EVERY_MS)
                link.send("hb",
                          {"uptime_s": time.ticks_diff(now, boot_ms) // 1000,
                           "batt_v": None if batt.volts is None else round(batt.volts, 2),
                           "batt_state": batt.state, "rssi": link.rssi(), "errors": link.error_count,
                           "fw": VERSION, "watchdog": wdt is not None},
                          {"ultrasonic": reading.ok, "battery": batt.ok, "wifi": link.connected,
                           "laptop": link.laptop is not None, "cloud": link.cloud.online(now)})

            # status LED: fast blink = no Wi-Fi, slow blink = Wi-Fi but no laptop / cloud, on = connected
            if link.laptop or link.cloud.online(now):
                led.value(1)
            elif link.connected:
                led.value(1 if (now // 500) % 2 else 0)
            else:
                led.value(1 if (now // 100) % 2 else 0)

            if cfg.DEBUG and due(now, t_print):
                t_print = time.ticks_add(now, 1000)
                print("dist", reading.dist_cm, reading.status, "| batt", batt.volts and round(batt.volts, 2),
                      batt.state, "| wifi", link.connected, "| laptop", link.laptop,
                      "| cloud", link.cloud.online(now) if link.cloud.enabled else "off")
        except Exception as e:          # never let one error stop the buzzer
            link.error("main loop: %r" % e)
            time.sleep_ms(20)

        if wdt:
            wdt.feed()
        loops += 1
        if max_loops is not None and loops >= max_loops:
            return {"alerts": alerts, "sonar": sonar, "battery": batt, "link": link}
        time.sleep_ms(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        Pin(cfg.BUZZER_PIN, Pin.OUT, value=0)   # stopped from the console: buzzer off
        print("stopped")
