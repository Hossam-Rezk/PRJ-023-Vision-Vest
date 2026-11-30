"""stream_test.py - can the laptop open the camera stream, and how many frames per second arrive?

    .venv\\Scripts\\python tests\\stream_test.py                     find the camera automatically (10 s)
    .venv\\Scripts\\python tests\\stream_test.py http://IP/stream     a fixed address
    .venv\\Scripts\\python tests\\stream_test.py --self               no hardware: a fake camera on this laptop

PASS: frames arrive at 5 fps or more and the picture decodes.
"""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "laptop"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import settings as S  # noqa: E402
from video import MjpegReader  # noqa: E402


class FakeCam(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace;boundary=frame")
        self.end_headers()
        i = 0
        try:
            while True:
                img = np.full((480, 640, 3), (i * 7) % 255, np.uint8)
                cv2.putText(img, str(i), (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 3, (255, 255, 255), 5)
                jpg = cv2.imencode(".jpg", img)[1].tobytes()
                self.wfile.write(b"\r\n--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg))
                self.wfile.write(jpg)
                i += 1
                time.sleep(1 / 15)
        except (BrokenPipeError, ConnectionResetError):
            pass


def discover(seconds=10):
    from link import DeviceLink
    link = DeviceLink(S)
    try:
        link.open()
    except OSError as e:
        print("cannot listen on UDP %d (%s) - close start.bat, or give the URL" % (S.LISTEN_PORT, e))
        return None
    link.start()
    print("Waiting up to %d s for the camera's announcement ..." % seconds)
    t0 = time.time()
    url = None
    while time.time() - t0 < seconds and not url:
        time.sleep(0.5)
        url = link.camera_url()
    link.stop()
    return url


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--self" in sys.argv:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeCam)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/stream" % srv.server_address[1]
    else:
        url = args[0] if args else (S.CAMERA_URL or discover())
    if not url:
        print("FAIL camera not found. Is it powered, on the same Wi-Fi, and does its LED blink green?")
        print("RESULT: FAIL")
        return 1
    print("Opening %s for 10 s ..." % url)
    r = MjpegReader(lambda: url, S.CAMERA_TIMEOUT_S)
    r.start()
    t0 = time.time()
    first = None
    while time.time() - t0 < 10:
        time.sleep(1)
        f, ft, fid = r.latest()
        if f is not None and first is None:
            first = time.time() - t0
        print("  %2.0f s  frames %4d  fps %4.1f  %s" % (time.time() - t0, fid, r.fps, r.state))
    f, ft, fid = r.latest()
    r.stop()
    fps = fid / (10 - (first or 10) + 1e-6) if first else 0
    results = [("stream opens", f is not None, r.state),
               ("picture decodes", f is not None and f.ndim == 3, str(None if f is None else f.shape)),
               ("frame rate >= 5 fps", fps >= 5, "%.1f fps" % fps)]
    for name, good, detail in results:
        print("%-4s %-24s %s" % ("PASS" if good else "FAIL", name, detail))
    if f is not None and "--self" not in sys.argv:
        cv2.imwrite(os.path.join(ROOT, "tests", "stream_test_frame.jpg"), f)
        print("INFO last frame saved to tests/stream_test_frame.jpg (check the camera is the right way up)")
    good = all(g for _, g, _ in results)
    print("RESULT: %s" % ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
