"""run_all.py - every test that needs NO hardware, one after the other.

    .venv\\Scripts\\python tests\\run_all.py
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = [
    ("config, pins and breadboard netlist agree", ["tests/config_match_test.py"]),
    ("navigation logic", ["tests/logic_test.py"]),
    ("Pico firmware on simulated hardware + real laptop receiver", ["tests/sim_pico_test.py"]),
    ("UDP link with a fake Pico", ["tests/link_test.py", "--self"]),
    ("MJPEG reader with a fake camera", ["tests/stream_test.py", "--self"]),
    ("demo mode, one full 30 s scenario", ["laptop/app.py", "--demo", "--no-window", "--no-web", "--mute",
                                           "--duration", "31"]),
    ("web dashboard in demo mode", ["tests/web_test.py"]),
]

failed = 0
for name, cmd in TESTS:
    r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
    out = r.stdout + r.stderr
    good = r.returncode == 0 and ("RESULT: FAIL" not in out)
    if cmd[0].endswith("app.py"):
        good = good and all(c in out for c in ("command FORWARD", "command STOP", "command RIGHT"))
    failed += not good
    print("%-4s %s" % ("PASS" if good else "FAIL", name))
    if not good:
        print("\n".join("     " + l for l in out.strip().splitlines()[-15:]))
print("\nRESULT: %s" % ("PASS" if not failed else "FAIL (%d)" % failed))
sys.exit(1 if failed else 0)
