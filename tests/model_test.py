"""model_test.py - checks the YOLO weights the laptop app uses (laptop/models/yolo11n.pt).

It uses the app's own YoloDetector and laptop/settings.py (imgsz, conf, device), so it tests
exactly what start.bat runs.

    .venv\\Scripts\\python tests\\model_test.py            # parts 1-3, no internet needed
    .venv\\Scripts\\python tests\\model_test.py --map      # also part 4: mAP on coco128 (downloads ~7 MB)

Part 1  the weights file loads, is a detection model, and knows the 80 COCO classes
Part 2  it finds the people and the bus in a known test picture (ultralytics' bus.jpg)
Part 3  speed on a VGA frame (the camera sends VGA); the app needs at least 5 frames a second
Part 4  (--map) mAP50 and mAP50-95 at the app's imgsz and at 640, on coco128
        Note: coco128 images come from COCO train2017, which the model was trained on,
        so these numbers are higher than the real (val2017) result. Use them to compare
        320 vs 640, not as the true accuracy.
"""
import argparse
import hashlib
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "laptop"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import settings as s  # noqa: E402
from detector import HERE as LAPTOP_DIR, YoloDetector  # noqa: E402

MIN_FPS = 5.0           # below this the commands lag behind walking speed
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("%-4s %s%s" % ("PASS" if ok else "FAIL", name, ("  (" + detail + ")") if detail else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", action="store_true", help="also measure mAP on coco128 (needs internet once)")
    ap.add_argument("--runs", type=int, default=50, help="frames to time in part 3")
    args = ap.parse_args()

    # ---------------------------------------------------------------- part 1: load
    path = os.path.join(LAPTOP_DIR, s.YOLO_MODEL)
    print("Part 1: load the weights")
    if not os.path.exists(path):
        check("weights file exists: %s" % path, False, "run setup.bat model")
        return finish()
    size_mb = os.path.getsize(path) / 1e6
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    check("weights file exists", True, "%.1f MB, sha256 %s..." % (size_mb, sha[:12]))
    det = YoloDetector(s)
    m = det.model
    check("model task is 'detect'", m.task == "detect", m.task)
    check("model has the 80 COCO classes", len(det.names) == 80, "%d classes" % len(det.names))
    needed = {"person", "chair", "couch", "dining table", "bicycle", "car", "door"} & set(det.names.values())
    check("obstacle classes present (person, chair, couch, table ...)",
          {"person", "chair", "couch", "dining table"} <= needed)
    unknown = set(s.IGNORE_CLASSES) - set(det.names.values())
    check("every name in settings.IGNORE_CLASSES is a real class", not unknown,
          ("unknown: " + ", ".join(sorted(unknown))) if unknown else "")
    n_params = sum(p.numel() for p in m.model.parameters())
    print("     parameters: %.2f M, device: %s" % (n_params / 1e6, next(m.model.parameters()).device))

    # ---------------------------------------------------------------- part 2: known picture
    print("\nPart 2: known test picture (imgsz %d, conf %.2f)" % (s.YOLO_IMGSZ, s.YOLO_CONF))
    from ultralytics.utils import ASSETS
    img = cv2.imread(str(ASSETS / "bus.jpg"))
    dets = det.detect(img)
    for d in sorted(dets, key=lambda d: -d.conf):
        print("     %-10s %.2f  box x %.2f-%.2f  y %.2f-%.2f" % (d.name, d.conf, d.x1, d.x2, d.y1, d.y2))
    people = [d for d in dets if d.name == "person"]
    bus = [d for d in dets if d.name == "bus"]
    check("finds at least 3 of the 4 people", len(people) >= 3, "%d found" % len(people))
    check("finds the bus", len(bus) >= 1)
    check("boxes are inside the picture (0..1)",
          all(-0.01 <= v <= 1.01 for d in dets for v in (d.x1, d.y1, d.x2, d.y2)))
    blank = det.detect(np.zeros((480, 640, 3), np.uint8))
    check("a black frame gives no detections (no false alarms)", len(blank) == 0, "%d found" % len(blank))

    # ---------------------------------------------------------------- part 3: speed
    print("\nPart 3: speed on a 640x480 frame (%d runs)" % args.runs)
    frame = cv2.resize(img, (640, 480))
    for _ in range(5):                       # warm-up
        det.detect(frame)
    times = []
    for _ in range(args.runs):
        t0 = time.perf_counter()
        det.detect(frame)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    med, p90 = times[len(times) // 2], times[int(len(times) * 0.9)]
    print("     median %.1f ms, 90th percentile %.1f ms, about %.1f frames/s" % (med, p90, 1000 / med))
    check("fast enough: at least %.0f frames/s" % MIN_FPS, 1000 / p90 >= MIN_FPS, "%.1f fps at p90" % (1000 / p90))

    # ---------------------------------------------------------------- part 4: mAP
    if args.map:
        print("\nPart 4: mAP on coco128 (optimistic, see the note at the top)")
        from pathlib import Path
        import ultralytics.data.utils as du
        du.DATASETS_DIR = Path(ROOT) / "datasets"   # keep the download inside the project folder
        for imgsz in sorted({s.YOLO_IMGSZ, 640}):
            r = m.val(data="coco128.yaml", imgsz=imgsz, batch=8, device=s.YOLO_DEVICE or "cpu",
                      plots=False, verbose=False, project=os.path.join(ROOT, "logs", "model_test"), exist_ok=True)
            print("     imgsz %d: mAP50 %.3f  mAP50-95 %.3f" % (imgsz, r.box.map50, r.box.map))
            if imgsz == s.YOLO_IMGSZ:
                check("mAP50-95 at imgsz %d is above 0.30" % imgsz, r.box.map > 0.30, "%.3f" % r.box.map)
    return finish()


def finish():
    bad = results.count(False)
    print("\nRESULT: %s" % ("PASS" if not bad else "FAIL (%d)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
