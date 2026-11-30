"""web.py - the web dashboard. A small web server inside app.py (Python standard library only).

Open http://localhost:8080 in a browser while start.bat runs.

    /             the dashboard page (laptop/web/index.html)
    /video        live picture with zones and boxes (MJPEG, like the camera's own /stream)
    /events       live state, 5 times a second (Server-Sent Events, JSON)
    /api/state    the same state once (JSON)
    /api/mute     POST {"mute": true|false}   turn the voice off / on
    /api/say      POST {}                      speak "Vision Vest ready." (voice test)

By default it listens on this laptop only (WEB_HOST = "127.0.0.1" in settings.py).
"""
import collections
import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("web")
PAGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
BOUNDARY = b"vvframe"


class LogBuffer(logging.Handler):
    """Keeps the last log lines for the dashboard's event list."""

    def __init__(self, size=80):
        super().__init__(level=logging.INFO)
        self.lines = collections.deque(maxlen=size)
        self.seq = 0

    def emit(self, record):
        if record.name.startswith(("comtypes", "web")):
            return
        self.seq += 1
        self.lines.append({"n": self.seq, "t": record.created, "level": record.levelname,
                           "src": record.name, "msg": record.getMessage()})


class Dashboard:
    """Shared state between the main loop (writes) and the web server threads (read)."""

    def __init__(self, s, speaker=None, mode="live"):
        self.s = s
        self.speaker = speaker
        self.lock = threading.Lock()
        self.new_frame = threading.Condition(self.lock)
        self.jpeg = None
        self.frame_no = 0
        self.state = {"mode": mode, "started": time.time()}
        self.history = collections.deque(maxlen=600)     # (t, dist or None) for the chart: about 60 s
        self.logs = LogBuffer()
        logging.getLogger().addHandler(self.logs)
        self.viewers = 0
        self.server = None

    # ------------------------------------------------------------------ called by app.py
    def update(self, img, state):
        """img: the picture with zones and boxes drawn (BGR) or None. state: dict for the page."""
        jpeg = None
        if img is not None and self.viewers > 0:       # encode only when someone is watching
            import cv2
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])
            jpeg = buf.tobytes() if ok else None
        with self.lock:
            self.state.update(state)
            self.history.append((time.time(), state.get("dist_cm") if state.get("dist_ok") else None))
            if jpeg is not None:
                self.jpeg = jpeg
                self.frame_no += 1
                self.new_frame.notify_all()

    def snapshot(self):
        with self.lock:
            st = dict(self.state)
            st["uptime_s"] = time.time() - st["started"]
            st["history"] = [[round(t - time.time(), 2), d] for t, d in self.history][::3]
        st["log"] = list(self.logs.lines)[-30:]
        st["muted"] = bool(self.speaker and self.speaker.mute)
        st["voice_engine"] = bool(self.speaker and self.speaker.engine_ok)
        st["limits"] = {"stop_cm": self.s.STOP_CM, "warn_cm": self.s.WARN_CM,
                        "batt_low_v": self.s.BATTERY_LOW_V, "zones": list(self.s.ZONE_SPLIT)}
        return st

    # ------------------------------------------------------------------ server
    def start(self, host, port):
        dash = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):                 # keep the console quiet
                pass

            def send_body(self, code, body, ctype):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split("?")[0]
                try:
                    if path in ("/", "/index.html"):
                        with open(os.path.join(PAGE_DIR, "index.html"), "rb") as f:
                            self.send_body(200, f.read(), "text/html; charset=utf-8")
                    elif path == "/api/state":
                        self.send_body(200, json.dumps(dash.snapshot()).encode(), "application/json")
                    elif path == "/events":
                        self.events()
                    elif path == "/video":
                        self.video()
                    else:
                        self.send_body(404, b"not found", "text/plain")
                except (ConnectionError, OSError):
                    pass                                # the browser closed the tab

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    body = {}
                path = self.path.split("?")[0]
                if path == "/api/mute" and dash.speaker:
                    dash.speaker.mute = bool(body.get("mute", not dash.speaker.mute))
                    log.info("voice %s from the web dashboard", "off" if dash.speaker.mute else "on")
                    self.send_body(200, json.dumps({"muted": dash.speaker.mute}).encode(), "application/json")
                elif path == "/api/say" and dash.speaker:
                    dash.speaker.say("READY", force=True)
                    self.send_body(200, b'{"ok": true}', "application/json")
                else:
                    self.send_body(404, b'{"ok": false}', "application/json")

            def events(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                while dash.server is not None:
                    self.wfile.write(b"data: " + json.dumps(dash.snapshot()).encode() + b"\n\n")
                    self.wfile.flush()
                    time.sleep(0.2)

            def video(self):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=" + BOUNDARY.decode())
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                dash.viewers += 1
                last = -1
                try:
                    while dash.server is not None:
                        with dash.lock:
                            dash.new_frame.wait_for(lambda: dash.frame_no != last, timeout=1.0)
                            jpeg, last = dash.jpeg, dash.frame_no
                        if jpeg is None:
                            continue
                        self.wfile.write(b"--" + BOUNDARY + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                        self.wfile.flush()
                finally:
                    dash.viewers -= 1

        ThreadingHTTPServer.daemon_threads = True
        self.server = ThreadingHTTPServer((host, port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True, name="web").start()
        shown = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
        log.info("web dashboard: http://%s:%d", shown, port)
        return "http://%s:%d" % (shown, port)

    def stop(self):
        if self.server:
            srv, self.server = self.server, None
            srv.shutdown()
            srv.server_close()
        logging.getLogger().removeHandler(self.logs)
