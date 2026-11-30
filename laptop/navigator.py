"""navigator.py - fuses YOLO detections with the ultrasonic distance and picks a command.

Commands: STOP, LEFT, RIGHT, FORWARD.

Rules, in order (the first that matches wins):
  1. Ultrasonic distance closer than STOP_CM                   -> STOP   (the camera cannot overrule it)
  2. Nothing ahead: CENTER zone free AND distance >= WARN_CM    -> FORWARD
  3. Something ahead: pick the free side (LEFT / RIGHT); both free -> the less crowded one,
     a tie -> PREFER_SIDE
  4. Something ahead and both sides blocked                     -> STOP

"Something ahead" = a near object in the CENTER zone, or the ultrasonic distance below WARN_CM.
YOLO only knows 80 everyday object classes (people, cars, chairs ...). It does NOT see walls, doors,
poles or stairs. That is why the ultrasonic distance always takes part and always wins for STOP.
"""
from dataclasses import dataclass, field

ZONES = ("LEFT", "CENTER", "RIGHT")


@dataclass
class Detection:
    name: str
    conf: float
    x1: float          # box edges as a share of the picture: 0.0 = left/top, 1.0 = right/bottom
    y1: float
    x2: float
    y2: float

    @property
    def height(self):
        return max(0.0, self.y2 - self.y1)


@dataclass
class Decision:
    command: str
    reason: str
    scores: dict = field(default_factory=dict)     # zone -> score 0..1 (height of nearest object)
    blocked: dict = field(default_factory=dict)    # zone -> True / False
    dist_cm: float = None
    sensor_used: bool = False


def zone_bounds(s):
    a, b = s.ZONE_SPLIT
    return {"LEFT": (0.0, a), "CENTER": (a, b), "RIGHT": (b, 1.0)}


def zone_scores(dets, s):
    """Score of each zone = height of the tallest (closest) object that covers enough of it."""
    scores = {z: 0.0 for z in ZONES}
    for z, (lo, hi) in zone_bounds(s).items():
        width = hi - lo
        for d in dets:
            if d.name in s.IGNORE_CLASSES:
                continue
            overlap = max(0.0, min(hi, d.x2) - max(lo, d.x1))
            if overlap / width >= s.ZONE_MIN_OVERLAP:
                scores[z] = max(scores[z], d.height)
    return scores


def decide(dets, dist_cm, sensor_ok, s):
    """dets: list of Detection. dist_cm: filtered distance or None (= nothing in range).
    sensor_ok: False when the distance is missing, stale or the Pico reports a sensor fault."""
    scores = zone_scores(dets, s)
    blocked = {z: scores[z] >= s.NEAR_HEIGHT for z in ZONES}
    use_dist = sensor_ok and dist_cm is not None
    d = Decision("FORWARD", "", scores, blocked, dist_cm if sensor_ok else None, sensor_ok)

    if use_dist and dist_cm < s.STOP_CM:
        d.command, d.reason = "STOP", "ultrasonic %.0f cm < %d cm" % (dist_cm, s.STOP_CM)
        return d

    near_sonar = use_dist and dist_cm < s.WARN_CM
    if not blocked["CENTER"] and not near_sonar:
        d.command = "FORWARD"
        d.reason = "center free" + ("" if sensor_ok else " (camera only: distance sensor not available)")
        return d

    why = []
    if blocked["CENTER"]:
        why.append("camera: object in center")
    if near_sonar:
        why.append("ultrasonic %.0f cm" % dist_cm)
    free = [z for z in ("LEFT", "RIGHT") if not blocked[z]]
    if not free:
        d.command, d.reason = "STOP", ", ".join(why) + "; left and right blocked"
    elif len(free) == 1:
        d.command, d.reason = free[0], ", ".join(why) + "; only %s is free" % free[0].lower()
    else:
        l, r = scores["LEFT"], scores["RIGHT"]
        if abs(l - r) < 0.02:
            d.command = s.PREFER_SIDE.upper()
            d.reason = ", ".join(why) + "; both sides free, preferred side"
        else:
            d.command = "LEFT" if l < r else "RIGHT"
            d.reason = ", ".join(why) + "; %s is clearer" % d.command.lower()
    return d


class CommandFilter:
    """Stops the voice from flipping between commands. A new command must be seen STABLE_FRAMES
    frames in a row before it is accepted. STOP is accepted at once."""

    def __init__(self, s):
        self.s = s
        self.current = None
        self.candidate = None
        self.count = 0

    def update(self, command):
        if command == "STOP":
            self.current, self.candidate, self.count = "STOP", None, 0
            return self.current
        if command == self.current:
            self.candidate, self.count = None, 0
            return self.current
        if command == self.candidate:
            self.count += 1
        else:
            self.candidate, self.count = command, 1
        if self.count >= self.s.STABLE_FRAMES:
            self.current, self.candidate, self.count = command, None, 0
        return self.current
