"""link.py - receives the Pico's distance packets and the camera's announcements over UDP.

Packets are JSON: {"type", "src", "seq", "ts", "values": {...}, "ok": {...}}
  type "dist"       Pico, 10 per second: distance
  type "hb"         Pico, once a second: battery, Wi-Fi signal, uptime, error count
  type "error"      Pico or camera: written to the laptop log
  type "cam_hello"  camera, every 2 s: its stream URL
The laptop answers the Pico with {"type": "ack"} once a second so the Pico stops broadcasting.
"""
import json
import logging
import socket
import threading
import time

log = logging.getLogger("link")


class DeviceLink(threading.Thread):
    def __init__(self, s, port=None):
        super().__init__(daemon=True, name="udp-link")
        self.s = s
        self.port = port if port is not None else s.LISTEN_PORT
        self.lock = threading.Lock()
        self.running = True
        self.sock = None
        # latest state
        self.dist = None            # dict from the last "dist" packet
        self.dist_time = 0.0
        self.hb = None
        self.hb_time = 0.0
        self.cam = None             # dict from the last "cam_hello"
        self.cam_time = 0.0
        self.pico_addr = None
        self.last_ack = 0.0
        self.last_seq = None
        self.received = 0
        self.lost = 0
        self.ack_seq = 0
        self.errors = []            # (time, src, msg) for the window

    def open(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except OSError:
            pass
        s.bind(("0.0.0.0", self.port))
        s.settimeout(0.5)
        self.sock = s
        self.port = s.getsockname()[1]
        log.info("listening for the Pico and the camera on UDP port %d", self.port)

    def run(self):
        if self.sock is None:
            self.open()
        while self.running:
            try:
                data, addr = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError as e:
                if self.running:
                    log.warning("UDP receive error: %s", e)
                    time.sleep(0.5)
                continue
            self.handle(data, addr)

    def handle(self, data, addr):
        try:
            msg = json.loads(data.decode("utf-8", "replace"))
            kind = msg["type"]
        except (ValueError, KeyError, TypeError):
            log.debug("ignored a non-Vision-Vest packet from %s", addr[0])
            return
        now = time.time()
        src = msg.get("src", "?")
        with self.lock:
            self.received += 1
            if src == "pico":
                if self.pico_addr is None or self.pico_addr[0] != addr[0]:
                    log.info("Pico found at %s", addr[0])
                self.pico_addr = addr
                seq = msg.get("seq")
                if isinstance(seq, int) and self.last_seq is not None and seq > self.last_seq + 1:
                    self.lost += seq - self.last_seq - 1
                if isinstance(seq, int):
                    self.last_seq = seq
            if kind == "dist":
                self.dist, self.dist_time = msg, now
            elif kind == "hb":
                self.hb, self.hb_time = msg, now
            elif kind == "cam_hello":
                url = msg.get("values", {}).get("url")
                if self.cam is None or self.cam.get("values", {}).get("url") != url:
                    log.info("camera found: %s (sensor %s)", url, msg.get("values", {}).get("sensor"))
                self.cam, self.cam_time = msg, now
            elif kind == "error":
                text = msg.get("values", {}).get("msg", "")
                log.warning("[%s] %s", src, text)
                self.errors.append((now, src, text))
                self.errors = self.errors[-5:]
        if src == "pico" and now - self.last_ack >= self.s.ACK_EVERY_S:
            self.send_ack(addr)

    def send_ack(self, addr):
        self.last_ack = time.time()
        self.ack_seq += 1
        pkt = {"type": "ack", "src": "laptop", "seq": self.ack_seq, "ts": int(time.time() * 1000),
               "values": {"port": self.port}, "ok": {"laptop": True}}
        try:
            self.sock.sendto(json.dumps(pkt).encode(), (addr[0], self.s.PICO_PORT))
        except OSError as e:
            log.debug("ack failed: %s", e)

    # ------------------------------------------------------------------ for the main loop
    def distance(self):
        """(dist_cm or None, sensor_ok, fresh). sensor_ok is False if stale or the Pico reports a fault."""
        with self.lock:
            msg, t = self.dist, self.dist_time
        fresh = msg is not None and time.time() - t < self.s.DIST_STALE_S
        if not fresh:
            return None, False, False
        ok = bool(msg.get("ok", {}).get("ultrasonic", False))
        return msg.get("values", {}).get("dist_cm"), ok, True

    def battery(self):
        with self.lock:
            hb = self.hb
        if hb is None or time.time() - self.hb_time > 5:
            return None, "unknown"
        v = hb.get("values", {})
        return v.get("batt_v"), v.get("batt_state", "unknown")

    def camera_url(self):
        if self.s.CAMERA_URL:
            return self.s.CAMERA_URL
        with self.lock:
            return None if self.cam is None else self.cam.get("values", {}).get("url")

    def stop(self):
        self.running = False
        try:
            self.sock.close()
        except Exception:
            pass
