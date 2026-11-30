# settings.py - every laptop setting in one place. Edit here, then run start.bat again.

# --------------------------------------------------------------------------- network
LISTEN_PORT = 5005          # UDP: the Pico and the camera send here (pico/config.py LAPTOP_PORT, sketch LAPTOP_PORT)
PICO_PORT = 5006            # the laptop's "ack" goes to this Pico port (pico/config.py PICO_PORT)
ACK_EVERY_S = 1.0           # how often the laptop tells the Pico "I am here"
CAMERA_URL = None           # None = found automatically. Or fixed, e.g. "http://192.168.43.120/stream"

# --------------------------------------------------------------------------- staleness
DIST_STALE_S = 1.5          # no distance packet for this long -> "distance sensor lost"
CAMERA_STALE_S = 3.0        # no video frame for this long -> "camera lost"
CAMERA_TIMEOUT_S = 5.0      # HTTP timeout while reading the stream; then reconnect

# --------------------------------------------------------------------------- AI detector
YOLO_MODEL = "models/yolo11n.pt"   # downloaded by setup.bat (path is relative to the laptop folder)
YOLO_IMGSZ = 320            # 320 = fast on a laptop CPU. 416 or 640 = better, slower.
YOLO_CONF = 0.35            # ignore detections below this confidence
YOLO_DEVICE = None          # None = automatic (GPU if available). "cpu" to force the CPU.
# Classes that are never obstacles (they are on the wall or too small to block the path)
IGNORE_CLASSES = {"tv", "clock", "kite", "frisbee", "sports ball", "cell phone", "remote", "mouse",
                  "keyboard", "book", "scissors", "toothbrush", "hair drier", "airplane", "bird"}

# --------------------------------------------------------------------------- navigation
# The picture is split into three zones: LEFT | CENTER | RIGHT.
ZONE_SPLIT = (1 / 3, 2 / 3)
# A detection blocks a zone when its box covers at least this share of the zone's width ...
ZONE_MIN_OVERLAP = 0.30
# ... and its box height is at least this share of the picture height (tall box = close object).
NEAR_HEIGHT = 0.35
# Ultrasonic distance zones (cm). Same meaning as in pico/config.py.
STOP_CM = 50                # closer -> "Stop" no matter what the camera sees
WARN_CM = 150               # closer -> find a way around (left / right) or stop
PREFER_SIDE = "right"       # when left and right are equally free
STABLE_FRAMES = 2           # a new command must repeat this many frames before it is spoken (STOP: at once)

# --------------------------------------------------------------------------- speech
SPEECH_RATE = 190           # words per minute
SPEECH_VOLUME = 1.0         # 0.0 - 1.0
COOLDOWN_S = {              # the same message is not repeated sooner than this
    "STOP": 2.0, "LEFT": 3.0, "RIGHT": 3.0, "FORWARD": 8.0,
    "SENSOR_LOST": 20.0, "CAMERA_LOST": 20.0, "BATTERY_LOW": 120.0, "READY": 9999.0,
}
SPEAK_FORWARD = True        # False = stay quiet when the path is clear
PHRASES = {
    "STOP": "Stop. Obstacle ahead.",
    "LEFT": "Obstacle ahead. Go left.",
    "RIGHT": "Obstacle ahead. Go right.",
    "FORWARD": "Path clear.",
    "SENSOR_LOST": "Distance sensor lost.",
    "CAMERA_LOST": "Camera lost.",
    "BATTERY_LOW": "Battery low. Please charge.",
    "READY": "Vision Vest ready.",
}
BATTERY_LOW_V = 3.40        # same as pico/config.py BATTERY_LOW_V

# --------------------------------------------------------------------------- window and log
SHOW_WINDOW = True          # the dashboard window (video, zones, boxes, distance, command)
WINDOW_WIDTH = 800
WEB_DASHBOARD = True        # the web dashboard: open http://localhost:8080 while the program runs
WEB_PORT = 8080
WEB_HOST = "127.0.0.1"      # this laptop only. "0.0.0.0" = also other devices on the same Wi-Fi (no password!)
WEB_OPEN_BROWSER = True     # open the dashboard in the browser at start
LOG_FILE = "logs/visionvest.log"   # every command, every device error, every connect / disconnect
