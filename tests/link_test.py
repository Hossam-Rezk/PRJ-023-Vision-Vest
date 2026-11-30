"""link_test.py - does the laptop receive the Pico's distance packets over Wi-Fi?

    .venv\\Scripts\\python tests\\link_test.py            listen 15 s for the real Pico (and camera)
    .venv\\Scripts\\python tests\\link_test.py --self     no hardware: a fake Pico on this laptop

Stop start.bat first (both use UDP port 5005).
PASS: at least 8 distance packets per second, the Pico got our ack, packet loss under 5 %.
"""
import json
import os
import socket
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "laptop"))
import settings as S  # noqa: E402
from link import DeviceLink  # noqa: E402

SECONDS = 15


def fake_pico(port, stop):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    S.PICO_PORT = s.getsockname()[1]
    seq = 0
    while not stop.is_set():
        seq += 1
        pkt = {"type": "dist", "src": "pico", "seq": seq, "ts": int(time.time() * 1000),
               "values": {"dist_cm": 123.4, "raw_cm": 123.0, "status": "ok", "buzzer": "beeping"},
               "ok": {"ultrasonic": True, "battery": True}}
        s.sendto(json.dumps(pkt).encode(), ("127.0.0.1", port))
        time.sleep(0.1)


def main():
    self_test = "--self" in sys.argv
    link = DeviceLink(S, port=0 if self_test else None)
    try:
        link.open()
    except OSError as e:
        print("FAIL cannot open UDP port %d: %s (is start.bat running? close it)" % (S.LISTEN_PORT, e))
        return 1
    link.start()
    stop = threading.Event()
    secs = 4 if self_test else SECONDS
    if self_test:
        threading.Thread(target=fake_pico, args=(link.port, stop), daemon=True).start()
    print("Listening %d s on UDP %d. Pico on, Wi-Fi on, same network as this laptop ..." % (secs, link.port))
    t0 = time.time()
    while time.time() - t0 < secs:
        time.sleep(1)
        d, ok, fresh = link.distance()
        print("  %2.0f s  packets %4d  lost %3d  distance %s  sensor %s" %
              (time.time() - t0, link.received, link.lost, d, "OK" if ok else ("FAULT" if fresh else "--")))
    stop.set()
    link.stop()
    with link.lock:
        n = link.received
        lost = link.lost
        cam = link.cam
    rate = n / secs
    loss = lost / max(1, n + lost)
    results = [
        ("distance packets arrive (>= 8 per s)", rate >= 8, "%.1f per s" % rate),
        ("packet loss < 5 %", loss < 0.05, "%.1f %%" % (loss * 100)),
        ("Pico address known (ack sent)", link.pico_addr is not None, str(link.pico_addr)),
    ]
    for name, good, detail in results:
        print("%-4s %-40s %s" % ("PASS" if good else "FAIL", name, detail))
    if not self_test:
        print("INFO camera announcement: %s" % (cam["values"]["url"] if cam else "none heard (camera off?)"))
        if n == 0:
            print("  -> nothing received: same Wi-Fi network? Windows firewall (setup.bat firewall)? "
                  "Pico LED blinking fast = no Wi-Fi (setup.bat wifi).")
    good = all(g for _, g, _ in results)
    print("RESULT: %s" % ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
