"""detector.py - YOLO object detection (ultralytics). Boxes are returned as shares of the picture."""
import logging
import os
import time

from navigator import Detection

log = logging.getLogger("detector")
HERE = os.path.dirname(os.path.abspath(__file__))


class YoloDetector:
    def __init__(self, s):
        try:
            from ultralytics import YOLO
        except ImportError:
            raise SystemExit("The 'ultralytics' package is missing. Run setup.bat (or setup.sh) first.")
        path = os.path.join(HERE, s.YOLO_MODEL)
        if not os.path.exists(path):
            log.info("model %s not found locally, ultralytics will download it", s.YOLO_MODEL)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            cwd = os.getcwd()
            os.chdir(os.path.dirname(path))
            try:
                self.model = YOLO(os.path.basename(path))
            finally:
                os.chdir(cwd)
        else:
            self.model = YOLO(path)
        self.s = s
        self.names = self.model.names
        self.ms = 0.0
        log.info("YOLO model loaded: %s (input %d px)", s.YOLO_MODEL, s.YOLO_IMGSZ)

    def detect(self, frame):
        h, w = frame.shape[:2]
        t0 = time.time()
        res = self.model.predict(frame, imgsz=self.s.YOLO_IMGSZ, conf=self.s.YOLO_CONF,
                                 device=self.s.YOLO_DEVICE, verbose=False)[0]
        self.ms = (time.time() - t0) * 1000
        out = []
        for box, cls, conf in zip(res.boxes.xyxy.tolist(), res.boxes.cls.tolist(), res.boxes.conf.tolist()):
            x1, y1, x2, y2 = box
            out.append(Detection(self.names[int(cls)], float(conf), x1 / w, y1 / h, x2 / w, y2 / h))
        return out


class SceneDetector:
    """--demo without a video file: returns the fake scene's scripted boxes (no AI needed)."""

    def __init__(self, scene):
        self.scene = scene
        self.ms = 0.0

    def detect(self, frame):
        return self.scene.detections()
