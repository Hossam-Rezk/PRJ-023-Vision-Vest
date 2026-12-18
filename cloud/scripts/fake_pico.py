"""fake_pico.py - a stand-in Pico for testing the setup page's installer (public/mpy.js) without hardware.

It speaks MicroPython's REPL protocol on stdin/stdout the way shared/runtime/pyexec.c does:
  friendly REPL (a busy main.py that only stops on Ctrl-C), Ctrl-A -> raw REPL ("raw REPL; CTRL-B to exit\r\n>"),
  code ... Ctrl-D -> "OK" + output + \x04 + error + \x04 + ">", globals kept between blocks,
  Ctrl-B -> friendly REPL, Ctrl-D in the friendly REPL -> soft reboot and main.py runs again.
Files are written in the current directory. Run: python fake_pico.py   (the test starts it)
"""
import contextlib
import io
import os
import sys
import threading
import time
import traceback

out = sys.stdout.buffer
lock = threading.Lock()


def tx(s):
    with lock:
        out.write(s.encode() if isinstance(s, str) else s)
        out.flush()


state = {"mode": "main", "stop": threading.Event()}


def main_py():
    """A busy program: prints a line now and then until Ctrl-C."""
    tx("MPY: soft reboot\r\n")
    if os.path.exists("main.py"):
        tx("Vision Vest Pico 1.1 | watchdog off (USB power)\r\nWi-Fi: connecting to %s\r\n" % read_ssid())
    n = 0
    while not state["stop"].wait(0.05):
        n += 1
        if n == 8 and read_ssid() == "Missing Net":
            tx("ERROR: Wi-Fi: network not found (Missing Net)\r\n")
            continue
        if n == 8 and os.path.exists("main.py"):
            tx("Wi-Fi: connected, IP 192.168.43.20 broadcast 192.168.43.255\r\nCloud: connected to vision-vest.vercel.app\r\n")
        if n % 10 == 0:
            tx("dist 123.4 warn | batt 3.9 ok | wifi True | laptop None | cloud %s\r\n" % (n > 8))


def read_ssid():
    try:
        ns = {}
        exec(open("secrets.py").read(), ns)
        return ns.get("WIFI_SSID", "?")
    except Exception:
        return "?"


def run_main():
    state["mode"] = "main"
    state["stop"].clear()
    threading.Thread(target=main_py, daemon=True).start()


def friendly_prompt():
    tx("\r\nMicroPython v1.29.0 on fake; Raspberry Pi Pico 2 W with RP2350\r\nType \"help()\" for more information.\r\n>>> ")


glb = {"__name__": "__main__"}


def execute(code):
    buf = io.StringIO()
    err = ""
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code, "<stdin>", "exec"), glb)
    except BaseException:
        err = traceback.format_exc()
    tx(buf.getvalue().replace("\n", "\r\n"))
    tx("\x04")
    tx(err)
    tx("\x04")


def raw_repl():
    tx("raw REPL; CTRL-B to exit\r\n>")
    line = bytearray()
    while True:
        c = sys.stdin.buffer.read(1)
        if not c:
            sys.exit(0)
        c = c[0]
        if c == 0x01:
            line = bytearray()
            tx("raw REPL; CTRL-B to exit\r\n>")
        elif c == 0x02:
            tx("\r\n")
            return
        elif c == 0x03:
            line = bytearray()
        elif c == 0x04:
            tx("OK")
            if not line:
                tx("\r\n")
                return "reset"
            execute(line.decode())
            tx(">")
            line = bytearray()
        else:
            line.append(c)


def friendly():
    while True:
        c = sys.stdin.buffer.read(1)
        if not c:
            sys.exit(0)
        c = c[0]
        if state["mode"] == "main":
            if c == 0x03:                       # KeyboardInterrupt in main.py
                state["stop"].set()
                time.sleep(0.08)
                tx("stopped\r\n")
                state["mode"] = "repl"
                friendly_prompt()
            continue
        if c == 0x01:
            raw_repl()
            friendly_prompt()
        elif c == 0x04:
            run_main()


run_main()
friendly()
