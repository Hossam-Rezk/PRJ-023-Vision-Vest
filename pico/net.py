# net.py - Wi-Fi with auto-reconnect, UDP sender with laptop auto-discovery, heartbeat, error relay.
#
# Nothing here ever waits: poll() is called from the main loop, so the buzzer keeps working while
# Wi-Fi connects, drops or is missing altogether.
#
# The same packets also go to the cloud dashboard over HTTPS when CLOUD_URL is set (cloud.py).
#
# Discovery: packets go to the network's broadcast address until the laptop answers with an "ack".
# From then on they go straight to the laptop's IP. No ack for ACK_TIMEOUT_MS -> broadcast again.
#
# Every packet is JSON: {"type", "src", "seq", "ts", "values": {...}, "ok": {...}}
import time
import json
import socket

from cloud import Cloud

try:
    import network
except ImportError:          # a Pico without Wi-Fi: the link stays off, the buzzer still works
    network = None

try:
    import secrets
    WIFI_SSID = secrets.WIFI_SSID
    WIFI_PASSWORD = secrets.WIFI_PASSWORD
except (ImportError, AttributeError):
    WIFI_SSID = ""
    WIFI_PASSWORD = ""

STATUS_TEXT = {-3: "wrong password", -2: "network not found", -1: "connection failed",
               0: "idle", 1: "connecting", 2: "connected, no IP yet", 3: "connected"}


class Link:
    def __init__(self, cfg):
        self.cfg = cfg
        self.wlan = None
        self.sock = None
        self.seq = 0
        self.connected = False
        self.ip = None
        self.broadcast = None
        self.laptop = None                 # (ip, port) once the laptop has answered
        self.last_ack_ms = None
        self.last_try_ms = None
        self.errors = []                   # waiting to be sent to the laptop
        self.error_count = 0
        self.sent = 0
        self.send_fail = 0
        self.just_connected = False        # main.py reads this to play the "connected" beeps
        self.last_status = None
        self.cloud = Cloud(cfg, self.error)   # HTTPS to the cloud dashboard (off unless CLOUD_URL is set)
        if network is None:
            self.error("network module missing: this Pico has no Wi-Fi")
        elif not WIFI_SSID:
            self.error("no Wi-Fi name in secrets.py: run setup.bat")
        else:
            self.wlan = network.WLAN(network.STA_IF)
            self.wlan.active(True)
            if not cfg.WIFI_POWER_SAVE:
                pm = getattr(network.WLAN, "PM_PERFORMANCE", None)
                try:
                    if pm is not None:
                        self.wlan.config(pm=pm)
                except Exception:
                    pass
            self._start_connect(time.ticks_ms())

    # ------------------------------------------------------------------ errors
    def error(self, msg):
        """Record an error. It is printed now (DEBUG) and sent to the laptop's log when possible."""
        self.error_count += 1
        if self.cfg.DEBUG:
            print("ERROR:", msg)
        if len(self.errors) < 20:
            self.errors.append(str(msg))

    # ------------------------------------------------------------------ Wi-Fi
    def _start_connect(self, now):
        self.last_try_ms = now
        try:
            self.wlan.disconnect()
        except Exception:
            pass
        try:
            self.wlan.connect(WIFI_SSID, WIFI_PASSWORD)
            if self.cfg.DEBUG:
                print("Wi-Fi: connecting to", WIFI_SSID)
        except Exception as e:
            self.error("Wi-Fi connect failed: %s" % e)

    def _open_socket(self):
        self._close_socket()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_BROADCAST", 0x20), 1)
        except Exception:
            pass
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except Exception:
            pass
        s.bind(("0.0.0.0", self.cfg.PICO_PORT))
        s.setblocking(False)
        self.sock = s

    def _close_socket(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
        self.sock = None

    @staticmethod
    def broadcast_of(ip, mask):
        a = [int(x) for x in ip.split(".")]
        m = [int(x) for x in mask.split(".")]
        return ".".join(str((a[i] & m[i]) | (~m[i] & 255)) for i in range(4))

    def rssi(self):
        try:
            return self.wlan.status("rssi")
        except Exception:
            return None

    def poll(self, now):
        """Call often. Keeps Wi-Fi up and reads acks from the laptop."""
        if self.wlan is None:
            return
        up = self.wlan.isconnected()
        if up and not self.connected:
            ip, mask = self.wlan.ifconfig()[0:2]
            self.ip = ip
            self.broadcast = self.broadcast_of(ip, mask)
            try:
                self._open_socket()
                self.connected = True
                self.just_connected = True
                if self.cfg.DEBUG:
                    print("Wi-Fi: connected, IP", ip, "broadcast", self.broadcast)
            except Exception as e:
                self.error("UDP socket failed: %s" % e)
        elif not up and self.connected:
            self.connected = False
            self.laptop = None
            self._close_socket()
            self.error("Wi-Fi lost, reconnecting")
            self._start_connect(now)
        elif not up:
            st = self.wlan.status()
            if st != self.last_status:
                self.last_status = st
                if st in (-3, -2, -1):
                    self.error("Wi-Fi: " + STATUS_TEXT.get(st, str(st)) + " (" + WIFI_SSID + ")")
            if time.ticks_diff(now, self.last_try_ms) > self.cfg.WIFI_RETRY_MS:
                self._start_connect(now)

        if self.connected:
            self._read_acks(now)
            if self.laptop and time.ticks_diff(now, self.last_ack_ms) > self.cfg.ACK_TIMEOUT_MS:
                if self.cfg.DEBUG:
                    print("Link: laptop silent, broadcasting again")
                self.laptop = None

    def _read_acks(self, now):
        for _ in range(4):
            try:
                data, addr = self.sock.recvfrom(256)
            except OSError:
                return
            try:
                msg = json.loads(data)
            except Exception:
                continue
            if msg.get("type") == "ack":
                if self.laptop is None and self.cfg.DEBUG:
                    print("Link: laptop found at", addr[0])
                self.laptop = (addr[0], self.cfg.LAPTOP_PORT)
                self.last_ack_ms = now

    # ------------------------------------------------------------------ sending
    def send(self, kind, values, ok):
        """Send one packet (UDP to the laptop, and queued for the cloud). Returns True if it left the Pico."""
        if not self.connected or self.sock is None:
            return False
        self.seq += 1
        pkt = {"type": kind, "src": "pico", "seq": self.seq, "ts": time.ticks_ms(),
               "values": values, "ok": ok}
        self.cloud.add(pkt)
        fixed = getattr(self.cfg, "LAPTOP_IP", None)
        dest = self.laptop or ((fixed, self.cfg.LAPTOP_PORT) if fixed else (self.broadcast, self.cfg.LAPTOP_PORT))
        try:
            self.sock.sendto(json.dumps(pkt).encode(), dest)
            self.sent += 1
            return True
        except OSError as e:
            self.send_fail += 1
            if self.send_fail % 50 == 1 and self.cfg.DEBUG:
                print("Link: send failed", e)
            return False

    def flush_errors(self):
        while self.errors and self.connected:
            msg = self.errors[0]
            if not self.send("error", {"msg": msg}, {}):
                return
            self.errors.pop(0)
