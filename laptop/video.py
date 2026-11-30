"""video.py - reads the camera's MJPEG stream with automatic reconnect, plus a fake camera for --demo.

The MJPEG stream is read directly (JPEG start/end markers) instead of through cv2.VideoCapture:
it never buffers old frames, so the picture YOLO sees is always the newest one.
"""
import logging
import threading
import time
import urllib.request

import cv2
import numpy as np

log = logging.getLogger("video")


class MjpegReader(threading.Thread):
    def __init__(self, url_source, timeout_s=5.0):
        """url_source: a function that returns the stream URL, or None while it is not known yet."""
        super().__init__(daemon=True, name="mjpeg")
        self.url_source = url_source
        self.timeout_s = timeout_s
        self.lock = threading.Lock()
        self.frame = None
        self.frame_time = 0.0
        self.frame_id = 0
        self.fps = 0.0
        self.running = True
        self.state = "waiting for camera"
        self.url = None

    def run(self):
        waited = False
        while self.running:
            url = self.url_source()
            if not url:
                if not waited:
                    log.info("waiting for the camera to announce itself ...")
                    waited = True
                time.sleep(0.5)
                continue
            waited = False
            self.url = url
            try:
                self._read(url)
            except Exception as e:
                if self.running:
                    if self.state != "error":
                        log.warning("camera stream error (%s): %s - reconnecting", url, e)
                    self.state = "error"
                    time.sleep(1.0)

    def _read(self, url):
        resp = urllib.request.urlopen(url, timeout=self.timeout_s)
        log.info("camera stream open: %s", url)
        self.state = "streaming"
        buf = b""
        count, t0 = 0, time.time()
        while self.running:
            chunk = resp.read(8192)
            if not chunk:
                raise ConnectionError("stream ended")
            buf += chunk
            a = buf.find(b"\xff\xd8")
            b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
            last = None
            while a >= 0 and b >= 0:          # keep only the newest complete JPEG in this chunk
                last = buf[a:b + 2]
                buf = buf[b + 2:]
                a = buf.find(b"\xff\xd8")
                b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
            if len(buf) > 2_000_000:
                buf = b""
            if last is None:
                continue
            img = cv2.imdecode(np.frombuffer(last, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            with self.lock:
                self.frame, self.frame_time = img, time.time()
                self.frame_id += 1
            count += 1
            if time.time() - t0 >= 2.0:
                self.fps = count / (time.time() - t0)
                count, t0 = 0, time.time()
        resp.close()

    def latest(self):
        with self.lock:
            return self.frame, self.frame_time, self.frame_id

    def stop(self):
        self.running = False


class FakeScene:
    """--demo: a scripted 30-second loop of obstacles and distances that exercises every command.

    The boxes are drawn on the frame AND returned as detections (so no YOLO is needed),
    and fake_distance() plays the role of the Pico."""

    # (start s, end s, label, [(name, x1, y1, x2, y2), ...], distance cm or None)
    SCRIPT = [
        (0, 6, "open corridor", [], None),
        (6, 12, "person walking toward you, center", [("person", 0.40, None, 0.62, None)], "approach"),
        (12, 16, "person center + chair left", [("person", 0.38, 0.15, 0.62, 0.85),
                                                 ("chair", 0.02, 0.35, 0.30, 0.95)], 95),
        (16, 20, "plain wall (YOLO cannot see walls)", [], 40),
        (20, 26, "parked car on the right, center free", [("car", 0.70, 0.30, 1.00, 0.95)], 260),
        (26, 30, "blocked everywhere", [("person", 0.05, 0.2, 0.30, 0.9), ("person", 0.38, 0.2, 0.62, 0.9),
                                        ("bicycle", 0.70, 0.3, 0.98, 0.9)], 120),
    ]
    PERIOD = 30.0

    def __init__(self, width=640, height=480):
        self.w, self.h = width, height
        self.t0 = time.time()
        self.frame_id = 0

    def _now(self):
        return (time.time() - self.t0) % self.PERIOD

    def _step(self, t):
        for start, end, label, boxes, dist in self.SCRIPT:
            if start <= t < end:
                return start, end, label, boxes, dist
        return self.SCRIPT[0]

    def detections(self, t=None):
        from navigator import Detection
        t = self._now() if t is None else t
        start, end, _, boxes, _ = self._step(t)
        out = []
        for name, x1, y1, x2, y2 in boxes:
            if y1 is None:                    # growing box: the object comes closer
                f = (t - start) / (end - start)
                hgt = 0.2 + 0.55 * f
                y2 = 0.92
                y1 = y2 - hgt
            out.append(Detection(name, 0.9, x1, y1, x2, y2))
        return out

    def fake_distance(self, t=None):
        t = self._now() if t is None else t
        start, end, _, _, dist = self._step(t)
        if dist == "approach":
            f = (t - start) / (end - start)
            return 220 - 150 * f              # 220 cm -> 70 cm
        return dist

    def frame(self):
        t = self._now()
        _, _, label, _, _ = self._step(t)
        img = np.full((self.h, self.w, 3), (60, 60, 60), np.uint8)
        cv2.rectangle(img, (0, int(self.h * 0.55)), (self.w, self.h), (90, 90, 90), -1)     # floor
        for d in self.detections(t):
            p1 = (int(d.x1 * self.w), int(d.y1 * self.h))
            p2 = (int(d.x2 * self.w), int(d.y2 * self.h))
            cv2.rectangle(img, p1, p2, (150, 120, 200), -1)
        cv2.putText(img, "DEMO: " + label, (10, self.h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        self.frame_id += 1
        return img, time.time(), self.frame_id


class FileVideo:
    """--demo --video file.mp4: plays a recorded walk in a loop (real YOLO runs on it)."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise SystemExit("Cannot open video file: %s" % path)
        self.frame_id = 0
        fps = self.cap.get(cv2.CAP_PROP_FPS) or 15
        self.dt = 1.0 / fps
        self.next_t = time.time()

    def frame(self):
        ok, img = self.cap.read()
        if not ok:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, img = self.cap.read()
        delay = self.next_t - time.time()
        if delay > 0:
            time.sleep(delay)
        self.next_t = time.time() + self.dt
        self.frame_id += 1
        return img, time.time(), self.frame_id
