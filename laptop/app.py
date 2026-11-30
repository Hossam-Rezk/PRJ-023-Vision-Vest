"""app.py - Vision Vest laptop program.

    start.bat                    normal run: Pico + camera over Wi-Fi
    start.bat --demo             no hardware: fake camera and fake distance
    start.bat --demo --video walk.mp4   no hardware: a recorded video through the real YOLO model
    start.bat --mute             no voice (text only)
    start.bat --no-window        no dashboard window
    start.bat --no-web           no web dashboard (it is at http://localhost:8080 by default)

Press Q or Esc in the window to quit (or Ctrl+C in the console).
"""
import argparse
import ctypes
import logging
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import settings as S  # noqa: E402
from navigator import decide, CommandFilter, zone_bounds  # noqa: E402
from speech import Speaker  # noqa: E402

log = logging.getLogger("app")

COLORS = {"STOP": (40, 40, 230), "LEFT": (0, 200, 255), "RIGHT": (0, 200, 255), "FORWARD": (60, 200, 60),
          None: (160, 160, 160)}


def setup_logging(level="INFO"):
    path = os.path.join(HERE, S.LOG_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fmt = "%(asctime)s %(levelname)-7s %(name)-8s %(message)s"
    logging.basicConfig(level=getattr(logging, level), format=fmt,
                        handlers=[logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler()])
    log.info("log file: %s", path)


def keep_awake():
    """Windows: do not let the laptop sleep while the program runs (closing the lid is a separate
    Windows setting, see README)."""
    if os.name == "nt":
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception:
            pass


def draw_overlay(frame, dets, decision, s):
    """The camera picture with the three zones (red = blocked) and the YOLO boxes.
    Used by the window and by the web dashboard."""
    h, w = frame.shape[:2]
    out = frame.copy()
    for z, (lo, hi) in zone_bounds(s).items():
        if decision.blocked.get(z):
            ov = out.copy()
            cv2.rectangle(ov, (int(lo * w), 0), (int(hi * w), h), (0, 0, 200), -1)
            out = cv2.addWeighted(ov, 0.18, out, 0.82, 0)
        cv2.putText(out, z, (int(lo * w) + 6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    for x in s.ZONE_SPLIT:
        cv2.line(out, (int(x * w), 0), (int(x * w), h), (255, 255, 255), 1)
    for d in dets:
        p1, p2 = (int(d.x1 * w), int(d.y1 * h)), (int(d.x2 * w), int(d.y2 * h))
        cv2.rectangle(out, p1, p2, (0, 255, 255), 2)
        cv2.putText(out, "%s %.2f" % (d.name, d.conf), (p1[0] + 3, max(15, p1[1] - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    return out


def draw(out, decision, cmd, info, s):
    """Window: the overlay picture plus a bottom bar with the command, distance and link status."""
    w = out.shape[1]
    # bottom bar
    bar = np.zeros((112, w, 3), np.uint8)
    cv2.putText(bar, cmd or "...", (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.2, COLORS.get(cmd, (200, 200, 200)), 3)
    dist = decision.dist_cm
    dtxt = "dist: --" if not info["dist_fresh"] else ("dist: clear" if dist is None else "dist: %.0f cm" % dist)
    if info["dist_fresh"] and not info["dist_ok"]:
        dtxt = "dist: SENSOR FAULT"
    cv2.putText(bar, dtxt, (int(w * 0.42), 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    cv2.putText(bar, "batt: %s" % info["batt"], (int(w * 0.42), 58), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (255, 255, 255), 1)
    cv2.putText(bar, "pico: %s  cam: %s %.1f fps  yolo: %.0f ms" % (info["pico"], info["cam"], info["fps"],
                info["yolo_ms"]), (10, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
    cv2.putText(bar, "why: " + decision.reason[:90], (10, 102), cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                (180, 180, 180), 1)
    if dist is not None and info["dist_ok"]:
        frac = max(0.0, min(1.0, 1 - dist / 300.0))
        col = (40, 40, 230) if dist < s.STOP_CM else ((0, 200, 255) if dist < s.WARN_CM else (60, 200, 60))
        cv2.rectangle(bar, (int(w * 0.75), 20), (int(w * 0.75 + frac * w * 0.23), 38), col, -1)
    return np.vstack([out, bar])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Vision Vest laptop program")
    ap.add_argument("--demo", action="store_true", help="run without hardware (fake camera and distance)")
    ap.add_argument("--video", help="with --demo: play this recorded video through the real YOLO model")
    ap.add_argument("--mute", action="store_true", help="no voice, text only")
    ap.add_argument("--no-window", action="store_true", help="do not open the dashboard window")
    ap.add_argument("--no-web", action="store_true", help="do not start the web dashboard")
    ap.add_argument("--web-port", type=int, default=S.WEB_PORT, help="web dashboard port (default %d)" % S.WEB_PORT)
    ap.add_argument("--duration", type=float, default=0, help="stop after this many seconds (tests)")
    ap.add_argument("--camera-url", help="fixed stream URL instead of automatic discovery")
    ap.add_argument("--log-level", default="INFO")
    a = ap.parse_args(argv)
    setup_logging(a.log_level.upper())
    if a.camera_url:
        S.CAMERA_URL = a.camera_url
    keep_awake()

    speaker = Speaker(S, mute=a.mute)
    speaker.start()
    link = scene = reader = None
    if a.demo:
        from video import FakeScene, FileVideo
        if a.video:
            from detector import YoloDetector
            source, detector = FileVideo(a.video), YoloDetector(S)
            scene = FakeScene()          # still used for the fake distance
        else:
            from detector import SceneDetector
            scene = FakeScene()
            source, detector = scene, SceneDetector(scene)
        log.info("DEMO MODE: no hardware is used")
    else:
        from link import DeviceLink
        from video import MjpegReader
        from detector import YoloDetector
        link = DeviceLink(S)
        try:
            link.open()
        except OSError as e:
            log.error("cannot open UDP port %d (%s). Is start.bat already running in another window?",
                      S.LISTEN_PORT, e)
            return 2
        link.start()
        reader = MjpegReader(link.camera_url, S.CAMERA_TIMEOUT_S)
        reader.start()
        detector = YoloDetector(S)

    show = S.SHOW_WINDOW and not a.no_window
    dash = None
    if S.WEB_DASHBOARD and not a.no_web:
        from web import Dashboard
        dash = Dashboard(S, speaker, mode=("demo (video file)" if a.video else "demo") if a.demo else "live")
        try:
            url = dash.start(S.WEB_HOST, a.web_port)
            if S.WEB_OPEN_BROWSER and not a.duration:
                import webbrowser
                webbrowser.open(url)
        except OSError as e:
            log.error("web dashboard: cannot use port %d (%s). Change WEB_PORT in settings.py.", a.web_port, e)
            dash = None
    filt = CommandFilter(S)
    speaker.say("READY")
    t_start = time.time()
    last_id = -1
    last_cmd = None
    cam_lost_said = sensor_lost_said = False
    blank = np.zeros((480, 640, 3), np.uint8)
    stats = {"frames": 0, "commands": {}}

    try:
        while True:
            if a.duration and time.time() - t_start > a.duration:
                break
            # ---------------------------------------------------------- inputs
            if a.demo:
                frame, ftime, fid = source.frame()
                d = scene.fake_distance()
                dist, dist_ok, dist_fresh = d, True, True
                batt, batt_state = 3.85, "ok"
                fps, pico_txt, cam_txt = 15.0, "demo", "demo"
                time.sleep(0.04 if not a.video else 0)
            else:
                frame, ftime, fid = reader.latest()
                dist, dist_ok, dist_fresh = link.distance()
                batt, batt_state = link.battery()
                fps = reader.fps
                pico_txt = "ok" if dist_fresh else "waiting"
                cam_txt = reader.state
            cam_fresh = frame is not None and time.time() - ftime < S.CAMERA_STALE_S

            # ---------------------------------------------------------- device-lost messages
            if not a.demo and time.time() - t_start > 10:
                if not dist_fresh and not sensor_lost_said:
                    speaker.say("SENSOR_LOST"); sensor_lost_said = True
                    log.warning("no distance packets from the Pico (Wi-Fi? power?)")
                if dist_fresh and sensor_lost_said:
                    sensor_lost_said = False; log.info("Pico back")
                if not cam_fresh and not cam_lost_said:
                    speaker.say("CAMERA_LOST"); cam_lost_said = True
                    log.warning("no video from the camera")
                if cam_fresh and cam_lost_said:
                    cam_lost_said = False; log.info("camera back")
                if dist_fresh and not dist_ok:
                    speaker.say("SENSOR_LOST", "Distance sensor fault.")
            if batt_state in ("low", "critical"):
                speaker.say("BATTERY_LOW")

            # ---------------------------------------------------------- decide
            new_frame = cam_fresh and fid != last_id
            if new_frame:
                last_id = fid
                dets = detector.detect(frame)
            elif not cam_fresh:
                dets = []
            else:
                if show:
                    cv2.waitKey(5)
                else:
                    time.sleep(0.005)
                continue
            if not cam_fresh and not (dist_fresh and dist_ok):
                cmd_raw = None                      # nothing to go on: say nothing new (buzzer still works)
                decision = decide([], None, False, S)
                decision.command, decision.reason = None, "no camera and no distance"
            else:
                decision = decide(dets, dist, dist_ok and dist_fresh, S)
                cmd_raw = decision.command
            cmd = filt.update(cmd_raw) if cmd_raw else None
            if cmd and (cmd != last_cmd or cmd in ("STOP", "LEFT", "RIGHT")):
                if cmd != "FORWARD" or S.SPEAK_FORWARD:
                    speaker.say(cmd)
                if cmd != last_cmd:
                    log.info("command %-7s | %s", cmd, decision.reason)
                last_cmd = cmd
            stats["frames"] += 1
            if cmd:
                stats["commands"][cmd] = stats["commands"].get(cmd, 0) + 1

            # ---------------------------------------------------------- window and web dashboard
            if show or dash:
                overlay = draw_overlay(frame if frame is not None else blank, dets, decision, S)
            if dash:
                dash.update(overlay if cam_fresh else None, {
                    "command": cmd, "command_raw": cmd_raw, "reason": decision.reason,
                    "dist_cm": dist, "dist_ok": bool(dist_ok), "dist_fresh": bool(dist_fresh),
                    "batt_v": batt, "batt_state": batt_state, "fps": fps, "yolo_ms": detector.ms,
                    "pico": pico_txt, "cam": cam_txt, "cam_fresh": bool(cam_fresh),
                    "blocked": decision.blocked, "scores": decision.scores,
                    "detections": [{"name": d.name, "conf": d.conf, "x1": d.x1, "y1": d.y1, "x2": d.x2,
                                    "y2": d.y2, "ignored": d.name in S.IGNORE_CLASSES} for d in dets],
                    "frames": stats["frames"], "counts": dict(stats["commands"])})
            if show:
                info = {"dist_fresh": dist_fresh, "dist_ok": dist_ok, "fps": fps, "pico": pico_txt,
                        "cam": cam_txt, "yolo_ms": detector.ms,
                        "batt": "--" if batt is None else "%.2f V (%s)" % (batt, batt_state)}
                img = draw(overlay, decision, cmd, info, S)
                scale = S.WINDOW_WIDTH / img.shape[1]
                img = cv2.resize(img, None, fx=scale, fy=scale)
                cv2.imshow("Vision Vest", img)
                k = cv2.waitKey(1) & 0xFF
                if k in (ord("q"), 27):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        speaker.stop()
        if dash:
            dash.stop()
        if link:
            link.stop()
        if reader:
            reader.stop()
        if show:
            cv2.destroyAllWindows()
        log.info("stopped. frames: %d, commands: %s", stats["frames"], stats["commands"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
