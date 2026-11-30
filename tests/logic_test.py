"""logic_test.py - fixed example detections and distances -> expected command. No hardware needed.

    .venv\\Scripts\\python tests\\logic_test.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "laptop"))

import settings as S  # noqa: E402
from navigator import Detection as D, decide, CommandFilter  # noqa: E402

# (name, detections, distance cm or None, sensor_ok, expected command)
CASES = [
    ("empty corridor, nothing in range", [], None, True, "FORWARD"),
    ("empty corridor, wall far away", [], 300, True, "FORWARD"),
    ("wall at 40 cm, camera sees nothing", [], 40, True, "STOP"),
    ("person very close but camera says left is free", [D("person", .9, .0, .1, .3, .9)], 45, True, "STOP"),
    ("person close in the center, sides free -> preferred side",
     [D("person", .9, .40, .2, .60, .9)], 120, True, S.PREFER_SIDE.upper()),
    ("person center + chair left -> right", [D("person", .9, .40, .2, .60, .9), D("chair", .8, .02, .3, .30, .9)],
     95, True, "RIGHT"),
    ("person center + car right -> left", [D("person", .9, .40, .2, .60, .9), D("car", .8, .70, .3, 1.0, .9)],
     95, True, "LEFT"),
    ("all three zones blocked", [D("person", .9, .05, .2, .30, .9), D("person", .9, .40, .2, .60, .9),
                                 D("bicycle", .9, .70, .3, .98, .9)], 120, True, "STOP"),
    ("far-away person in center (small box) is not an obstacle", [D("person", .9, .45, .40, .55, .60)], 300, True,
     "FORWARD"),
    ("parked car on the right only", [D("car", .9, .70, .3, 1.0, .95)], 260, True, "FORWARD"),
    ("ultrasonic 120 cm, camera sees a bench on the left -> right", [D("bench", .8, .0, .4, .32, .95)], 120, True,
     "RIGHT"),
    ("sensor lost: camera-only, center free", [], None, False, "FORWARD"),
    ("sensor lost: camera-only, center blocked, left free", [D("person", .9, .40, .2, .60, .9),
                                                            D("car", .9, .70, .3, 1.0, .9)], None, False, "LEFT"),
    ("sensor fault value ignored (would be STOP if trusted)", [], 30, False, "FORWARD"),
    ("ignored class (tv) in center does not block", [D("tv", .9, .40, .1, .60, .9)], 300, True, "FORWARD"),
    ("bigger obstacle on left than right -> right", [D("person", .9, .40, .2, .60, .9),
                                                     D("chair", .8, .02, .55, .30, .9),
                                                     D("dog", .8, .72, .70, .98, .9)], 100, True, "RIGHT"),
]


def main():
    fails = 0
    for name, dets, dist, sok, want in CASES:
        got = decide(dets, dist, sok, S)
        good = got.command == want
        fails += not good
        print("%-4s %-62s want %-7s got %-7s (%s)" % ("PASS" if good else "FAIL", name, want, got.command,
                                                     got.reason))
    # command filter: one odd frame must not change the spoken command; STOP is immediate
    f = CommandFilter(S)
    seq = [f.update(c) for c in ["FORWARD", "FORWARD", "LEFT", "FORWARD", "FORWARD", "STOP", "LEFT", "LEFT"]]
    want = ["FORWARD" if S.STABLE_FRAMES <= 1 else None, "FORWARD", "FORWARD", "FORWARD", "FORWARD", "STOP",
            "STOP", "LEFT"]
    good = seq == want
    fails += not good
    print("%-4s %-62s %s" % ("PASS" if good else "FAIL", "command filter (no flicker, STOP at once)", seq))
    print("\nRESULT: %s (%d cases, %d failed)" % ("PASS" if not fails else "FAIL", len(CASES) + 1, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
