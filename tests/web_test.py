"""web_test.py - the web dashboard, with no hardware.

Starts the real app in demo mode (no window, no voice) and checks every web address.

    .venv\\Scripts\\python tests\\web_test.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8099
URL = "http://127.0.0.1:%d" % PORT
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("%-4s %s%s" % ("PASS" if ok else "FAIL", name, ("  (" + detail + ")") if detail else ""))


def get(path, timeout=3):
    with urllib.request.urlopen(URL + path, timeout=timeout) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read()


def post(path, body):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read())


def main():
    app = subprocess.Popen([sys.executable, "laptop/app.py", "--demo", "--no-window", "--mute",
                            "--duration", "25", "--web-port", str(PORT)], cwd=ROOT,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        st = None
        for _ in range(50):                      # wait for the server (up to 10 s)
            try:
                st = json.loads(get("/api/state")[2])
                if "command" in st:
                    break
            except OSError:
                pass
            time.sleep(0.2)
        check("server answers /api/state", st is not None and "command" in st)
        if not st:
            return finish(app)

        code, ctype, html = get("/")
        check("/ serves the dashboard page", code == 200 and b"Vision Vest" in html and "text/html" in ctype)
        check("page says it is an aid, not a replacement for a white cane", b"not a replacement for a white cane" in html)
        check("page loads nothing from the internet (works offline)",
              b"http://" not in html.replace(b"http://localhost", b"") and b"https://" not in html)

        keys = {"command", "reason", "dist_cm", "dist_ok", "dist_fresh", "batt_v", "batt_state", "fps", "yolo_ms",
                "pico", "cam", "blocked", "scores", "detections", "counts", "history", "log", "limits", "muted"}
        check("state has every field the page uses", keys <= set(st), ", ".join(sorted(keys - set(st))))
        check("mode is demo", st.get("mode") == "demo", st.get("mode"))
        check("limits match settings (STOP 50, WARN 150)",
              st["limits"]["stop_cm"] == 50 and st["limits"]["warn_cm"] == 150)

        seen = set()
        t_end = time.time() + 20                 # the demo scene goes FORWARD -> RIGHT -> STOP ...
        while time.time() < t_end and not {"FORWARD", "RIGHT", "STOP"} <= seen:
            st = json.loads(get("/api/state")[2])
            if st.get("command"):
                seen.add(st["command"])
            time.sleep(0.2)
        check("commands reach the page (FORWARD, RIGHT, STOP)", {"FORWARD", "RIGHT", "STOP"} <= seen,
              ", ".join(sorted(seen)))
        check("distance history is filled", len(st["history"]) > 10, "%d points" % len(st["history"]))
        check("event log reaches the page", any("command" in l["msg"] for l in st["log"]))

        with urllib.request.urlopen(URL + "/video", timeout=5) as r:
            ctype = r.headers.get("Content-Type", "")
            chunk = r.read(60000)
        check("/video is an MJPEG stream", ctype.startswith("multipart/x-mixed-replace"), ctype)
        check("/video sends JPEG pictures", b"\xff\xd8" in chunk and b"Content-Type: image/jpeg" in chunk)

        with urllib.request.urlopen(URL + "/events", timeout=5) as r:
            line = r.readline()
        check("/events sends live state", line.startswith(b"data: {"))

        check("voice can be muted from the page", post("/api/mute", {"mute": True})["muted"] is True)
        check("voice can be turned back on", post("/api/mute", {"mute": False})["muted"] is False)
        check("voice test button works", post("/api/say", {}).get("ok") is True)
        try:
            get("/nothing-here")
            check("unknown address gives 404", False)
        except urllib.error.HTTPError as e:
            check("unknown address gives 404", e.code == 404)
    finally:
        out = finish(app)
    return out


def finish(app):
    try:
        app.wait(timeout=30)
    except subprocess.TimeoutExpired:
        app.kill()
    bad = results.count(False)
    print("\nRESULT: %s" % ("PASS" if not bad else "FAIL (%d)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
