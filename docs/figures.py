"""figures.py - every wiring-guide figure, drawn from hardware.json (and pico/config.py values)."""
import json
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle, Polygon  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HW = json.load(open(os.path.join(ROOT, "hardware.json"), encoding="utf-8"))
OUT = os.path.join(ROOT, "docs", "fig")
os.makedirs(OUT, exist_ok=True)
DPI = 220
WCOL = {"red": "#d62828", "black": "#222222", "purple": "#8e44ad", "yellow": "#e0b000", "green": "#2e9e44",
        "orange": "#f08a00", "white": "#9a9a9a", "blue": "#1f6fd1"}
BLUE = "#2a5d9f"


def box(ax, x, y, w, h, text, fc="#eef4fb", ec=BLUE, fs=7, bold=False, tc="#111"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", linespacing=1.25)


def arrow(ax, x1, y1, x2, y2, color="#444", lw=1.2, text=None, fs=6, style="-|>"):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle=style, color=color, lw=lw))
    if text:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.08, text, fontsize=fs, ha="center", va="bottom", color=color)


def save(fig, name):
    p = os.path.join(OUT, name)
    fig.savefig(p, dpi=DPI, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    return p


# ============================================================================ 1 system
def fig_system():
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.6)
    ax.axis("off")
    box(ax, 0.1, 3.4, 1.6, 0.9, "one 18650\ncell (1S)\n3.0-4.2 V", fc="#fde8e8", ec="#d62828")
    box(ax, 2.1, 3.4, 1.5, 0.9, "TP4056\ncharger +\nprotection", fc="#fde8e8", ec="#d62828")
    box(ax, 4.0, 3.55, 0.9, 0.6, "power link\nP4 + P5", fc="#fff6d6", ec="#c99a00")
    box(ax, 5.3, 3.4, 1.5, 0.9, "MT3608\nboost\nset to 5.0 V", fc="#fde8e8", ec="#d62828")
    box(ax, 7.2, 3.4, 2.6, 0.9, "5 V rail (breadboard)\nC1 1000 uF + C2 100 nF", fc="#fde8e8", ec="#d62828")
    arrow(ax, 1.7, 3.85, 2.1, 3.85, "#d62828")
    arrow(ax, 3.6, 3.85, 4.0, 3.85, "#d62828")
    arrow(ax, 4.9, 3.85, 5.3, 3.85, "#d62828")
    arrow(ax, 6.8, 3.85, 7.2, 3.85, "#d62828")
    ax.text(2.85, 3.25, "USB-C in: charging", fontsize=6, ha="center", color="#666")
    box(ax, 4.0, 2.75, 0.9, 0.45, "level\nindicator", fs=6, fc="#f4f4f4", ec="#999")
    ax.plot([4.45, 4.45], [3.2, 3.55], color="#999", lw=0.8)

    box(ax, 0.2, 1.3, 2.3, 1.15, "HC-SR04\ndistance ahead\n(about 15 degree beam)", fc="#eaf6ec", ec="#2e9e44")
    box(ax, 3.1, 1.15, 2.4, 1.45, "Pico 2 W\nMicroPython\nmedian filter, buzzer,\nbattery check", fc="#e8f1fb", ec=BLUE,
        bold=False)
    box(ax, 3.3, 0.15, 2.0, 0.6, "Buzzer (S8050)\nlocal fail-safe", fc="#fff1e0", ec="#f08a00")
    box(ax, 6.1, 0.15, 1.9, 1.05, "ESP32-S3-CAM\nMJPEG video\nhttp://ip/stream", fc="#f3eafa", ec="#8e44ad")
    box(ax, 8.35, 0.5, 1.55, 2.3, "Laptop\nYOLO11n\nL / C / R zones\n+ distance\n-> command\n-> voice", fc="#eef0f2",
        ec="#555")
    arrow(ax, 2.5, 1.9, 3.1, 1.9, "#2e9e44", text="Trig / Echo")
    arrow(ax, 4.3, 1.15, 4.3, 0.75, "#f08a00")
    for x, y0 in ((1.35, 2.45), (3.5, 2.6), (6.3, 1.2)):
        ax.plot([x, x], [y0, 3.4], color="#d62828", lw=0.8, ls=":")
    arrow(ax, 5.5, 2.3, 8.35, 2.3, "#1f6fd1", text="Wi-Fi UDP: distance 10/s", fs=6)
    arrow(ax, 8.0, 0.7, 8.35, 0.7, "#8e44ad")
    ax.text(8.17, 0.95, "video", fontsize=5.5, ha="center", color="#8e44ad")
    arrow(ax, 8.35, 1.6, 5.5, 1.6, "#1f6fd1", text="ack", fs=6)
    ax.text(5.0, 4.45, "Power (red, dotted = 5 V to each board)", fontsize=6.5, ha="center", color="#d62828")
    return save(fig, "system.png")


# ============================================================================ 2 Pico pinout
PICO_NAMES = {1: "GP0", 2: "GP1", 3: "GND", 4: "GP2", 5: "GP3", 6: "GP4", 7: "GP5", 8: "GND", 9: "GP6", 10: "GP7",
              11: "GP8", 12: "GP9", 13: "GND", 14: "GP10", 15: "GP11", 16: "GP12", 17: "GP13", 18: "GND", 19: "GP14",
              20: "GP15", 21: "GP16", 22: "GP17", 23: "GND", 24: "GP18", 25: "GP19", 26: "GP20", 27: "GP21", 28: "GND",
              29: "GP22", 30: "RUN", 31: "GP26", 32: "GP27", 33: "GND", 34: "GP28", 35: "ADC_VREF", 36: "3V3",
              37: "3V3_EN", 38: "GND", 39: "VSYS", 40: "VBUS"}


def fig_pico():
    used = {p["pin"]: p for p in HW["pico_pins"]}
    fig, ax = plt.subplots(figsize=(7.2, 5.6))
    ax.set_xlim(-6.2, 12.5)
    ax.set_ylim(21.5, -1.2)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 0), 4.2, 20.6, boxstyle="round,pad=0,rounding_size=0.3", fc="#1f7a3d", ec="#0f4f26"))
    ax.add_patch(Rectangle((1.5, -0.9), 1.2, 1.1, fc="#c8c8c8", ec="#777"))
    ax.text(2.1, -0.35, "USB", fontsize=6, ha="center", va="center")
    ax.text(-0.3, -0.6, "Raspberry Pi Pico 2 W, top view, USB up", fontsize=7, ha="right", va="center",
            fontweight="bold")
    for i in range(1, 21):
        for pin, x, ha, tx in ((i, 0.35, "left", 0.7), (41 - i, 3.85, "right", 3.5)):
            p = used.get(pin)
            fc = p["color"] if p else "#d8d8d8"
            ec = "#000" if p else "#999"
            if pin == 40:
                fc, ec = "#ffffff", "#d62828"
            ax.add_patch(Rectangle((x - 0.28, i - 0.32), 0.56, 0.64, fc=fc, ec=ec, lw=1.2 if p else 0.6))
            ax.text(tx, i, "%d %s" % (pin, PICO_NAMES[pin]) if ha == "left" else "%s %d" % (PICO_NAMES[pin], pin),
                    ha=ha, va="center", fontsize=5.3, color="white")
    # labels on the right for used pins
    for pin, p in sorted(used.items()):
        row = pin if pin <= 20 else 41 - pin
        tx = 5.0
        ax.plot([4.15, tx - 0.1], [row, row], color=p["color"] if p["color"] != "#ffffff" else "#d62828", lw=1)
        label = "%s (pin %d): %s" % (p["gp"], pin, p["use"])
        ax.text(tx, row, label, fontsize=6.2, va="center", color="#111",
                bbox=dict(fc="white", ec=p["color"] if p["color"] != "#ffffff" else "#d62828", lw=0.8,
                          boxstyle="round,pad=0.2"))
    ax.text(-5.9, 2, "Pins 1-40 are the physical\npin numbers printed under\nthe Pico. Pin 1 is top-left.\n\n"
            "GPxx is the name used in\npico/config.py.\n\nColoured = used.\nGrey = leave empty.\n\n"
            "Pin 40 VBUS: never\nconnect anything.\nPin 39 VSYS: power in\nthrough D1 + D2.", fontsize=6.3,
            va="top", color="#222")
    return save(fig, "pico_pinout.png")


# ============================================================================ 3 ESP32-S3-CAM
def fig_esp32():
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    ax.set_xlim(-4.5, 11)
    ax.set_ylim(9.6, -1.3)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, -0.8), 5, 10, boxstyle="round,pad=0,rounding_size=0.25", fc="#1b1b1b", ec="#000"))
    ax.text(2.5, -0.35, "ESP32-S3-CAM", color="white", fontsize=7, ha="center", fontweight="bold")
    ax.add_patch(Rectangle((1.2, 0.2), 2.6, 1.0, fc="#555", ec="#888"))
    ax.text(2.5, 0.7, "camera\nconnector", color="white", fontsize=5, ha="center", va="center")
    ax.add_patch(Rectangle((1.3, 4.2), 2.4, 3.2, fc="#9a9a9a", ec="#ccc"))
    ax.text(2.5, 5.8, "micro-SD\n(not used)", fontsize=5.5, ha="center", va="center")
    ax.add_patch(Circle((0.7, 0.4), 0.22, fc="#e0e0ff", ec="white"))
    ax.text(-0.1, 0.0, "RGB LED", fontsize=5, color="white", ha="right")
    used = {"5V": "#d62828"}
    for i, (l, r) in enumerate(zip(HW["esp32_left"], HW["esp32_right"])):
        y = 1.6 + i
        for name, x, ha, tx in ((l, 0.3, "left", 0.65), (r, 4.7, "right", 4.35)):
            c = "#d62828" if name == "5V" else ("#111" if (name == "GND" and x > 2) else "#c8c8c8")
            ax.add_patch(Circle((x, y), 0.2, fc=c, ec="white" if c == "#111" else "#666"))
            ax.text(tx, y, name, color="white", fontsize=5.6, ha=ha, va="center")
    ax.plot([4.9, 6.0], [8.6, 8.6], color="#d62828", lw=1.5)
    ax.text(6.1, 8.6, "5V  (i47) -> W11 -> red rail, row 47", fontsize=6.5, va="center")
    ax.plot([4.9, 6.0], [7.6, 7.6], color="#111", lw=1.5)
    ax.text(6.1, 7.6, "GND (i46) -> W12 -> blue rail, row 46", fontsize=6.5, va="center")
    ax.text(6.1, 1.6, "On the breadboard: left pins in\ncolumn b, right pins in column i,\nrows 40-47. Only 5V and GND\nare wired: video goes by Wi-Fi.\n\n"
            "Free pins (not used here):\nIO14, IO47, IO41.\nIO38-40 = micro-SD.\nIO19/20 = native USB.\n"
            "IO0 = boot button. TXD/RXD =\nupload through the base board.", fontsize=6.2, va="top")
    ax.text(-4.4, 1.6, "Upload: pull the board\nout of the breadboard and\nplug it onto its programmer\n"
            "base board (micro-USB,\nRST and IO0 buttons).\n\nNever plug the base\nboard's USB in while the\n"
            "camera is on the\nbreadboard: it would push\nUSB power into the vest.",
            fontsize=6.2, va="top", color="#b00000")
    return save(fig, "esp32cam.png")


# ============================================================================ 4 power plan
def budget():
    rows = HW["power_budget"]
    n = HW["power_notes"]
    avg = sum(r["avg_ma"] for r in rows)
    peak = sum(r["peak_ma"] for r in rows)
    p_in_avg = n["rail_v"] * avg / 1000 / n["efficiency"]
    p_in_peak = n["rail_v"] * peak / 1000 / n["efficiency"]
    return {"avg": avg, "peak": peak, "w_avg": n["rail_v"] * avg / 1000, "w_peak": n["rail_v"] * peak / 1000,
            "in_avg_w": p_in_avg, "in_peak_w": p_in_peak,
            "i_nom": p_in_avg / n["pack_v_nominal"] * 1000 + n["indicator_ma"],
            "i_low": p_in_avg / n["pack_v_low"] * 1000 + n["indicator_ma"],
            "i_peak_low": p_in_peak / n["pack_v_low"] * 1000 + n["indicator_ma"]}


def fig_power():
    b = budget()
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.4)
    ax.axis("off")
    box(ax, 0.1, 3.9, 1.7, 1.2, "B1\none 18650\ncell", fc="#fde8e8", ec="#d62828", fs=6.5)
    box(ax, 2.3, 3.9, 1.7, 1.2, "TP4056\nB+ B-  |  OUT+ OUT-\nUSB-C = charge", fc="#fde8e8", ec="#d62828", fs=6.5)
    box(ax, 4.5, 4.15, 1.0, 0.7, "PL\nP4 + P5", fc="#fff6d6", ec="#c99a00", fs=6.5)
    box(ax, 6.0, 3.9, 1.6, 1.2, "MT3608\nVIN+ VIN-\nVOUT+ VOUT-\n= 5.0 V", fc="#fde8e8", ec="#d62828", fs=6.5)
    box(ax, 5.8, 2.85, 1.3, 0.6, "indicator + / -\n(P6, P7)", fc="#f4f4f4", ec="#999", fs=6)
    arrow(ax, 1.8, 4.6, 2.3, 4.6, "#d62828", text="P1", fs=6)
    arrow(ax, 1.8, 4.2, 2.3, 4.2, "#222", text="P2", fs=6, style="-")
    arrow(ax, 4.0, 4.6, 4.5, 4.6, "#d62828", text="P4", fs=6)
    arrow(ax, 5.5, 4.6, 6.0, 4.6, "#d62828", text="P5", fs=6)
    ax.plot([4.0, 6.0], [4.0, 4.0], color="#222", lw=1.2)
    ax.text(5.0, 3.82, "P3 (OUT- to VIN-)", fontsize=6, ha="center")
    ax.plot([6.45, 6.45], [3.45, 3.9], color="#999", lw=0.8)
    # rails
    ax.add_patch(Rectangle((0.3, 1.95), 9.4, 0.22, fc="#d62828"))
    ax.text(0.35, 2.25, "5 V rail (R+)", fontsize=6.5, color="#d62828")
    ax.add_patch(Rectangle((0.3, 0.12), 9.4, 0.22, fc="#222"))
    ax.text(0.35, 0.4, "ground rail (R-), common to EVERY part", fontsize=6.5)
    ax.plot([7.6, 8.0, 8.0], [4.7, 4.7, 2.17], color="#d62828", lw=1.5)
    ax.text(8.08, 3.6, "P9 VOUT+ -> R+10", fontsize=6, color="#d62828")
    ax.plot([7.6, 8.4, 8.4], [4.2, 4.2, 0.34], color="#222", lw=1.5, ls="--")
    ax.text(8.48, 2.9, "P10 VOUT- -> R-11", fontsize=6)
    ax.add_patch(Rectangle((9.0, 0.34), 0.22, 1.6, fc="#3a3a3a"))
    ax.text(9.28, 1.1, "C1\nC2", fontsize=6, va="center")
    loads = [("Pico 2 W VSYS\nvia D1+D2 (1N4148)", 0.6), ("HC-SR04", 2.4), ("Buzzer via S8050\n(D3 flyback)", 4.0),
             ("ESP32-S3-CAM\n5V pin", 5.8)]
    for name, x in loads:
        box(ax, x, 0.75, 1.55, 0.9, name, fc="#e8f1fb", fs=6)
        ax.plot([x + 0.5, x + 0.5], [1.65, 1.95], color="#d62828", lw=1.2)
        ax.plot([x + 1.05, x + 1.05], [0.75, 0.34], color="#222", lw=1.2)
    txt = ("Current budget (5 V rail, worst case):\naverage %d mA = %.2f W, peaks %d mA\n"
           "battery side at %d %% efficiency:\n%.0f mA at 3.7 V, %.0f mA at 3.3 V,\npeaks about %.0f mA at 3.3 V" % (
               b["avg"], b["w_avg"], b["peak"], HW["power_notes"]["efficiency"] * 100, b["i_nom"], b["i_low"],
               b["i_peak_low"]))
    ax.text(0.1, 3.55, txt, fontsize=6.2, va="top", bbox=dict(fc="white", ec="#999", boxstyle="round,pad=0.3"))
    return save(fig, "power.png")


# ============================================================================ 5 breadboard
COLX = {c: i for i, c in enumerate("abcde")}
COLX.update({c: i + 7 for i, c in enumerate("fghij")})
RPLUS, RMINUS = 13.2, 14.2          # right rails: red inner, blue outer
LMINUS, LPLUS = -2.2, -3.2          # left rails: blue inner, red outer


def hole_xy(h):
    for prefix, x in (("R+", RPLUS), ("R-", RMINUS), ("L+", LPLUS), ("L-", LMINUS)):
        if h.startswith(prefix):
            return x, int(h[2:])
    m = re.fullmatch(r"([a-j])(\d+)", h)
    return COLX[m.group(1)], int(m.group(2))


def draw_board(ax, rows=63):
    ax.add_patch(Rectangle((-4.0, -0.7), 18.9, rows + 1.4, fc="#f7f4ec", ec="#bbb", lw=0.8))
    ax.add_patch(Rectangle((4.6, 0.3), 1.8, rows, fc="#ebe7dd", ec="none"))
    for r in range(1, rows + 1):
        for c, x in COLX.items():
            ax.add_patch(Rectangle((x - 0.16, r - 0.16), 0.32, 0.32, fc="#cfcfcf", ec="none"))
        if r % 6 != 0:
            for x in (RPLUS, RMINUS, LPLUS, LMINUS):
                ax.add_patch(Rectangle((x - 0.16, r - 0.16), 0.32, 0.32, fc="#cfcfcf", ec="none"))
        if r % 5 == 0 or r == 1:
            ax.text(-0.75, r, str(r), fontsize=4.3, ha="right", va="center", color="#888")
    for c, x in COLX.items():
        ax.text(x, -0.1, c, fontsize=5.2, ha="center", va="bottom", color="#555")
    for x, col, sign in ((RPLUS, "#d62828", "+"), (RMINUS, "#1f6fd1", "-"), (LPLUS, "#d62828", "+"),
                         (LMINUS, "#1f6fd1", "-")):
        off = {RPLUS: -0.45, RMINUS: 0.45, LMINUS: 0.45, LPLUS: -0.45}[x]
        ax.plot([x + off] * 2, [0.3, rows + 0.3], color=col, lw=0.8)
        ax.text(x, -0.25, sign, color=col, fontsize=8, ha="center", fontweight="bold")


def fig_breadboard(rows_from=None, rows_to=None, name="breadboard.png", only_steps=None, title=None):
    """The complete layout (or, with rows_from/rows_to/only_steps, a close-up for one step)."""
    full = rows_from is None
    r0, r1 = (1, 63) if full else (rows_from, rows_to)
    height = (r1 - r0 + 6) * 0.16
    fig, ax = plt.subplots(figsize=(7.4, max(2.4, height if not full else 10.4)))
    ax.set_xlim(-10.5, 25.5)
    ax.set_ylim(r1 + (1.5 if full else 1.8), r0 - 2.2)
    ax.set_aspect("equal")
    ax.axis("off")
    draw_board(ax)
    show = (lambda st: True) if only_steps is None else (lambda st: st in only_steps)
    faded = 0.25

    # ---------------------------------------------------------------- Pico
    ax.add_patch(FancyBboxPatch((1.45, 0.35), 8.1, 20.3, boxstyle="round,pad=0,rounding_size=0.3",
                                fc="#1f7a3d", ec="#0f4f26", alpha=0.95, zorder=3))
    ax.add_patch(Rectangle((4.8, -0.45), 1.4, 1.0, fc="#c8c8c8", ec="#666", zorder=3))
    ax.text(5.5, 10.5, "Pico 2 W\nUSB up\nrows 1-20,\ncolumns c and h", color="white", fontsize=6, ha="center",
            va="center", zorder=4)
    used_pins = {p["pin"]: p for p in HW["pico_pins"]}
    for i in range(1, 21):
        for pin, x, tx, ha in ((i, 2, 2.45, "left"), (41 - i, 9, 8.55, "right")):
            p = used_pins.get(pin)
            col = p["color"] if p and pin != 40 else "#e6c35c"
            ax.add_patch(Circle((x, i), 0.24, fc=col, ec="black" if p else "none", lw=0.5, zorder=4))
            if p and pin != 31:
                ax.text(tx, i, "%s %d" % (p["gp"], pin) if ha == "left" else "%d %s" % (pin, p["gp"]),
                        fontsize=4.3, color="white", ha=ha, va="center", zorder=5)

    # ---------------------------------------------------------------- ESP32-S3-CAM on the board
    EB = HW["esp32_board"]
    xl, xr, fr = COLX[EB["left_col"]], COLX[EB["right_col"]], EB["first_row"]
    esp_alpha = 1.0 if show("H") else faded
    ax.add_patch(FancyBboxPatch((xl - 0.85, fr - 4.2), xr - xl + 1.7, 13.2, boxstyle="round,pad=0,rounding_size=0.3",
                                fc="#1b1b1b", ec="#000", zorder=3, alpha=esp_alpha))
    ax.add_patch(Rectangle((xl + 2.3, fr - 3.6), 3.4, 1.3, fc="#555", ec="#888", zorder=4, alpha=esp_alpha))
    ax.text((xl + xr) / 2, fr - 2.95, "camera connector", fontsize=4.2, color="white", ha="center", va="center",
            zorder=5, alpha=esp_alpha)
    ax.text((xl + xr) / 2, fr + 4.0, "ESP32-S3-CAM\n(camera end up)", fontsize=5.6, color="white", ha="center",
            va="center", zorder=5, alpha=esp_alpha)
    for i, (l, r) in enumerate(zip(HW["esp32_left"], HW["esp32_right"])):
        y = fr + i
        for pname, x, ha, tx in ((l, xl, "left", xl + 0.4), (r, xr, "right", xr - 0.4)):
            c = "#d62828" if pname == "5V" else ("#555" if pname == "GND" and x == xr else "#bbb")
            ax.add_patch(Circle((x, y), 0.22, fc=c, ec="white", lw=0.4, zorder=5, alpha=esp_alpha))
            ax.text(tx, y, pname, fontsize=4.0, color="white", ha=ha, va="center", zorder=5, alpha=esp_alpha)

    def wire(pts, color, label, lab_t=0.5, alpha=1.0, lw=1.7):
        c = WCOL.get(color, color)
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=c, lw=lw, solid_capstyle="round", solid_joinstyle="round", zorder=6, alpha=alpha)
        for x, y in (pts[0], pts[-1]):
            ax.add_patch(Circle((x, y), 0.2, fc=c, ec="black", lw=0.4, zorder=7, alpha=alpha))
        if label:
            seg = max(range(len(pts) - 1), key=lambda k: abs(pts[k + 1][0] - pts[k][0]) + abs(pts[k + 1][1] - pts[k][1]))
            (x1, y1), (x2, y2) = pts[seg], pts[seg + 1]
            ax.text(x1 + (x2 - x1) * lab_t, y1 + (y2 - y1) * lab_t, label, fontsize=4.8, ha="center", va="center",
                    zorder=9, alpha=alpha, bbox=dict(fc="white", ec=c, lw=0.6, boxstyle="round,pad=0.12"))

    # ---------------------------------------------------------------- off-board parts
    hc_alpha = 1.0 if show("F") else faded
    ax.add_patch(FancyBboxPatch((-10.2, 16.4), 3.6, 10.2, boxstyle="round,pad=0,rounding_size=0.3", fc="#2d6fb3",
                                ec="#123", zorder=3, alpha=hc_alpha))
    ax.text(-10.2, 15.7, "HC-SR04 (off board)", fontsize=5.0, ha="left", alpha=hc_alpha)
    hc = {"HC-SR04 Vcc": 18, "HC-SR04 Trig": 19, "HC-SR04 Echo": 23, "HC-SR04 Gnd": 25}
    for n, y in hc.items():
        ax.add_patch(Circle((-6.9, y), 0.22, fc="silver", ec="black", lw=0.4, zorder=5, alpha=hc_alpha))
        ax.text(-7.3, y, n.split()[1], fontsize=5, va="center", ha="right", color="white", zorder=5, alpha=hc_alpha)
    ob_alpha = 1.0 if show("B") or show("D") or show("E") else faded
    ax.add_patch(FancyBboxPatch((17.0, 4.6), 7.8, 8.6, boxstyle="round,pad=0,rounding_size=0.3", fc="#1d4fa6",
                                ec="#0b2a63", zorder=3, alpha=ob_alpha))
    ax.text(20.9, 6.3, "off-board power\nassembly\n(Figure 7)", fontsize=5.4, color="white", ha="center",
            va="center", fontweight="bold", zorder=5, alpha=ob_alpha)
    ax.text(20.9, 9.9, "MT3608:\nVIN+ -> P8 (R5 inside)\nVOUT+ -> P9\nVOUT- -> P10", fontsize=4.6, color="white",
            ha="center", va="center", zorder=5, alpha=ob_alpha)

    ends = {k: (-6.9, y) for k, y in hc.items()}
    ends.update({"P8": (17.0, 7.0), "P9": (17.0, 10.0), "P10": (17.0, 11.0)})
    # ---------------------------------------------------------------- off-board wire ends
    for pid, hole in HW["offboard_ends"].items():
        st = {"P8": "E"}.get(pid, "D")
        col = {"P8": "purple", "P9": "red"}.get(pid, "black")
        b = hole_xy(hole)
        wire([ends[pid], (b[0], ends[pid][1]) if ends[pid][1] == b[1] else (ends[pid][0] - 1.0, b[1]), b], col, pid,
             lab_t=0.3, alpha=1.0 if show(st) else faded, lw=2.0)
    # ---------------------------------------------------------------- jumper wires
    LANE = {"W8": 1.5}
    for w in HW["wires"]:
        a = ends.get(w["from"]) or hole_xy(w["from"])
        b = ends.get(w["to"]) or hole_xy(w["to"])
        if w["id"] in LANE:                          # runs beside its column, past the holes in between
            x = LANE[w["id"]]
            pts = [a, (x, a[1]), (x, b[1]), b]
        elif w["id"] in ("W2", "W3"):                 # rail links: straight across the bottom
            pts = [a, b]
        elif a[1] != b[1] and w["from"].startswith("HC"):
            pts = [a, (a[0] + 1.2, a[1]), (b[0] - 1.0, b[1]), b]
        else:
            pts = [a, b]
        wire(pts, w["color"], w["id"], lab_t={"W2": 0.25, "W3": 0.75}.get(w["id"], 0.5),
             alpha=1.0 if show(w["step"]) else faded)

    # ---------------------------------------------------------------- parts
    for c in HW["components"]:
        al = 1.0 if show(c["step"]) else faded
        if c["kind"] == "npn":
            pts = [hole_xy(c[k]) for k in ("e", "b", "c")]
            ax.add_patch(Rectangle((pts[0][0] - 0.5, pts[0][1] - 0.45), 1.0, 2.9, fc="#222", ec="black", zorder=7,
                                   alpha=al))
            for (x, y), lab in zip(pts, "EBC"):
                ax.text(x, y, lab, fontsize=4.6, ha="center", va="center", zorder=8, color="white", fontweight="bold",
                        alpha=al)
            ax.text(pts[0][0], pts[0][1] - 0.95, "Q1", fontsize=4.8, ha="center", va="center", alpha=al)
            continue
        (x1, y1), (x2, y2) = hole_xy(c["a"]), hole_xy(c["k"])
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if c["kind"] == "buzzer":
            ax.add_patch(Circle((mx, y1), 2.2, fc="#111", ec="black", alpha=0.88 * al, zorder=7))
            ax.text(mx, y1 - 1.0, "BZ1", color="white", fontsize=5.2, ha="center", zorder=8, alpha=al)
            ax.text(x1, y1 + 0.85, "+", color="white", fontsize=7, ha="center", zorder=8, fontweight="bold", alpha=al)
            ax.text(x2, y1 + 0.85, "-", color="white", fontsize=8, ha="center", zorder=8, fontweight="bold", alpha=al)
            for x in (x1, x2):
                ax.add_patch(Circle((x, y1), 0.2, fc="#888", ec="white", lw=0.4, zorder=8, alpha=al))
            continue
        ax.plot([x1, x2], [y1, y2], color="#777", lw=1.0, zorder=6, alpha=al)
        for x, y in ((x1, y1), (x2, y2)):
            ax.add_patch(Circle((x, y), 0.16, fc="#666", ec="none", zorder=7, alpha=al))
        if c["kind"] == "res":
            vertical = abs(y2 - y1) > abs(x2 - x1)
            w_, h_ = (0.55, min(1.5, abs(y2 - y1) * 0.6)) if vertical else (1.5, 0.55)
            ax.add_patch(Rectangle((mx - w_ / 2, my - h_ / 2), w_, h_, fc="#e2c28b", ec="#7a5b22", zorder=7, alpha=al))
            lx = mx + (0.45 if vertical else 0)
            ly = my + (0 if vertical else -0.65)
            if c["ref"] in ("R3",):
                lx, ly = mx, my - 0.65
            ax.text(lx, ly, c["ref"], fontsize=4.8, ha="left" if vertical and c["ref"] != "R3" else "center",
                    va="center", zorder=8, alpha=al)
        elif c["kind"] == "diode":
            ax.add_patch(Rectangle((mx - 0.4, my - 0.25), 0.8, 0.5, fc="#d98b6a", ec="#7a3b22", zorder=7, alpha=al))
            bx = mx + (0.27 if x2 > x1 else -0.27)
            ax.add_patch(Rectangle((bx - 0.09, my - 0.25), 0.18, 0.5, fc="black", zorder=8, alpha=al))
            ax.text(mx, my + (-0.6 if c["ref"] != "D2" else 0.65), c["ref"], fontsize=4.8, ha="center", zorder=8,
                    alpha=al)
        elif c["kind"] in ("ecap", "cap"):
            cx = (RPLUS + RMINUS) / 2
            rr = 0.55 if c["kind"] == "ecap" else 0.35
            ax.add_patch(Circle((cx, my), rr, fc="#1c2b4a" if c["kind"] == "ecap" else "#d97b3a", ec="black",
                                zorder=7, alpha=al))
            ax.text(15.0, my, c["ref"], fontsize=4.8, va="center", alpha=al)

    if not full:                                   # close-up: hide everything outside the window
        for t in list(ax.texts):
            y = t.get_position()[1]
            if y < r0 - 1.5 or y > r1 + 1.0:
                t.remove()
            else:
                t.set_clip_on(True)
    if title:
        ax.set_title(title, loc="left", fontsize=7, fontweight="bold", color=BLUE, pad=3)
    if full:
        ax.text(-10.3, 31, "How to read it\n\nEach dot is a hole:\nletters a-j across,\nrows 1-63 down.\n\n"
                "a-e of one row\nare joined. f-j of\none row are joined.\nThe middle gap\nseparates them.\n\n"
                "Rails: + red, - blue,\nfull length. W2 and\nW3 join the left\nrails to the right.\n\n"
                "W = jumper wire\nP = soldered wire\nfrom the power\nassembly\n\nFaded parts belong\nto other steps.",
                fontsize=5.2, va="top")
    return save(fig, name)


def step_closeups():
    """One close-up per breadboard step: the step's parts in full colour, the rest faded."""
    spec = {"C": (1, 12), "D": (1, 63), "E": (1, 12), "F": (14, 31), "G": (14, 31), "H": (34, 51)}
    return {st: fig_breadboard(a, b, "step_%s.png" % st, only_steps={st})
            for st, (a, b) in spec.items() if st != "D"}


# ============================================================================ 6 small circuits
def fig_circuits():
    fig, axs = plt.subplots(1, 4, figsize=(7.4, 2.7))
    for a in axs:
        a.set_xlim(0, 4)
        a.set_ylim(0, 6)
        a.axis("off")

    def res(a, x, y1, y2, label):
        a.plot([x, x], [y1, y2], color="#333", lw=1)
        m = (y1 + y2) / 2
        a.add_patch(Rectangle((x - 0.18, m - 0.45), 0.36, 0.9, fc="white", ec="#333", lw=1, zorder=3))
        a.text(x + 0.3, m, label, fontsize=6, va="center")

    def gnd(a, x, y):
        a.plot([x - 0.3, x + 0.3], [y, y], color="#333", lw=1)
        a.plot([x - 0.18, x + 0.18], [y - 0.12, y - 0.12], color="#333", lw=1)
        a.plot([x - 0.06, x + 0.06], [y - 0.24, y - 0.24], color="#333", lw=1)

    def diode(a, x1, y, x2, label):
        a.plot([x1, x2], [y, y], color="#333", lw=1)
        m = (x1 + x2) / 2
        a.add_patch(Polygon([[m - 0.2, y + 0.22], [m - 0.2, y - 0.22], [m + 0.15, y]], fc="#333", zorder=3))
        a.plot([m + 0.17, m + 0.17], [y - 0.22, y + 0.22], color="#333", lw=1.5)
        a.text(m, y + 0.35, label, fontsize=5.6, ha="center")

    a = axs[0]
    a.set_title("(a) Pico power in", fontsize=7)
    a.text(0.1, 4.6, "5 V rail", fontsize=6, color="#d62828")
    diode(a, 0.3, 4.2, 2.7, "D1 1N4148")
    diode(a, 0.3, 3.0, 2.7, "D2 1N4148")
    a.plot([0.3, 0.3], [3.0, 4.2], color="#333")
    a.plot([2.7, 2.7], [3.0, 4.2], color="#333")
    a.plot([2.7, 3.3], [3.6, 3.6], color="#333")
    a.text(3.35, 3.6, "VSYS\npin 39", fontsize=6, va="center")
    a.text(0.1, 1.9, "Two side by side share\nthe current. VSYS gets\nabout 4.2 V. USB to\nthe Pico cannot feed\n"
                     "back into the vest.", fontsize=5.4, va="top")

    a = axs[1]
    a.set_title("(b) ECHO divider", fontsize=7)
    a.text(1.0, 5.5, "HC-SR04 Echo (5 V)", fontsize=6, ha="center")
    res(a, 1.0, 5.3, 3.9, "R1 1 k")
    a.plot([1.0, 2.3], [3.9, 3.9], color="#333")
    a.text(2.35, 3.9, "GP15\n(3.3 V)", fontsize=6, va="center")
    res(a, 1.0, 3.9, 2.5, "R2 1 k")
    res(a, 1.0, 2.5, 1.1, "R3 1 k")
    gnd(a, 1.0, 1.1)
    a.text(0.0, 0.55, "5 V x 2 k / 3 k = 3.33 V", fontsize=5.6)

    a = axs[2]
    a.set_title("(c) Buzzer driver", fontsize=7)
    a.text(2.4, 5.6, "5 V", fontsize=6, color="#d62828", ha="center")
    a.add_patch(Circle((2.4, 4.6), 0.45, fc="white", ec="#333"))
    a.text(2.4, 4.6, "BZ1", fontsize=5.5, ha="center", va="center")
    a.plot([2.4, 2.4], [5.45, 5.05], color="#333")
    a.plot([2.4, 2.4], [4.15, 3.5], color="#333")
    a.plot([3.4, 3.4], [5.3, 3.8], color="#333")
    a.plot([2.4, 3.4], [5.3, 5.3], color="#333")
    a.plot([2.4, 3.4], [3.8, 3.8], color="#333")
    a.add_patch(Polygon([[3.18, 4.3], [3.62, 4.3], [3.4, 4.65]], fc="#333"))
    a.plot([3.18, 3.62], [4.68, 4.68], color="#333", lw=1.5)
    a.text(3.65, 4.0, "D3", fontsize=5.6)
    a.add_patch(Circle((2.2, 2.9), 0.6, fc="white", ec="#333"))
    a.plot([2.0, 2.0], [2.55, 3.25], color="#333", lw=1.5)
    a.plot([2.0, 2.4], [3.05, 3.5], color="#333")
    a.plot([2.0, 2.4], [2.75, 2.3], color="#333")
    a.plot([2.4, 2.4], [2.3, 1.5], color="#333")
    gnd(a, 2.4, 1.5)
    a.text(2.55, 2.0, "E", fontsize=5.5)
    a.text(2.55, 3.55, "C", fontsize=5.5)
    a.plot([0.4, 2.0], [2.9, 2.9], color="#333")
    a.add_patch(Rectangle((0.8, 2.72), 0.7, 0.36, fc="white", ec="#333", zorder=3))
    a.text(1.15, 3.2, "R4 1 k", fontsize=5.6, ha="center")
    a.text(0.0, 2.45, "GP16", fontsize=6)
    a.text(1.4, 0.55, "Q1 S8050 (B in the middle)", fontsize=5.6, ha="center")

    a = axs[3]
    a.set_title("(d) Battery sense", fontsize=7)
    a.text(1.0, 5.5, "MT3608 VIN+ (P8)", fontsize=6, ha="center")
    res(a, 1.0, 5.3, 3.6, "R5 100 k\n(inside P8)")
    a.plot([1.0, 2.3], [3.6, 3.6], color="#333")
    a.text(2.35, 3.6, "GP28\nADC2", fontsize=6, va="center")
    res(a, 1.0, 3.6, 1.9, "R6 100 k\n(i7-i8)")
    gnd(a, 1.0, 1.9)
    a.text(0.0, 1.2, "4.2 V -> 2.1 V\n(0 V when PL is unplugged)", fontsize=5.6)
    fig.tight_layout()
    return save(fig, "circuits.png")


# ============================================================================ 7 off-board power assembly
def fig_offboard():
    """Battery, TP4056, power link, MT3608 and indicator, soldered together off the breadboard.
    Pad names as printed on the boards. The MT3608 is drawn turned round so VIN faces the TP4056."""
    O = {o["id"]: o for o in HW["offboard"]}
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    ax.set_xlim(0, 10.6)
    ax.set_ylim(-0.85, 5.5)
    ax.axis("off")

    def line(pts, color, lw=2.2):
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=WCOL.get(color, color), lw=lw, solid_capstyle="round", solid_joinstyle="round",
                zorder=4)

    def tag(x, y, text, color):
        ax.text(x, y, text, fontsize=6.3, ha="center", va="center", zorder=9, color="#111",
                bbox=dict(fc="white", ec=WCOL.get(color, color), lw=0.9, boxstyle="round,pad=0.15"))

    def pad(x, y, name, dy):
        ax.add_patch(Circle((x, y), 0.11, fc="#e8e8e8", ec="#555", lw=0.6, zorder=6))
        if name:
            ax.text(x, y + dy, name, fontsize=5.2, ha="center", va="center", color="white", zorder=7)

    # the cell, lying under the TP4056: - end left, + end right
    ax.add_patch(FancyBboxPatch((1.7, 0.15), 2.0, 0.65, boxstyle="round,pad=0,rounding_size=0.12", fc="#b48be0",
                                ec="#6a3fa0", zorder=3))
    ax.text(2.7, 0.47, "B1  18650", fontsize=6.5, ha="center", va="center", zorder=5)
    ax.add_patch(Rectangle((1.55, 0.3), 0.15, 0.35, fc="#bbb", ec="#666", zorder=4))
    ax.add_patch(Rectangle((3.7, 0.3), 0.15, 0.35, fc="#bbb", ec="#666", zorder=4))
    ax.text(1.85, 0.0, "- tab", fontsize=5.6, ha="center")
    ax.text(3.55, 0.0, "+ tab", fontsize=5.6, ha="center", color="#d62828")

    # TP4056: USB-C up, pads along the bottom edge: OUT-  B-  B+  OUT+
    ax.add_patch(FancyBboxPatch((1.75, 1.85), 2.0, 2.6, boxstyle="round,pad=0,rounding_size=0.08", fc="#1d4fa6",
                                ec="#0b2a63", zorder=3))
    ax.add_patch(Rectangle((2.45, 4.25), 0.6, 0.35, fc="#c8c8c8", ec="#666", zorder=4))
    ax.text(2.75, 4.8, "USB-C = charging", fontsize=5.8, ha="center")
    ax.text(2.75, 3.4, "TP4056\ncharger +\nprotection", fontsize=6.3, ha="center", va="center", color="white", zorder=5)
    for n, x in {"OUT-": 1.95, "B-": 2.5, "B+": 3.0, "OUT+": 3.55}.items():
        pad(x, 2.0, n, 0.27)

    # MT3608 turned round: VIN on the left, VOUT on the right
    ax.add_patch(FancyBboxPatch((5.5, 1.35), 2.1, 2.15, boxstyle="round,pad=0,rounding_size=0.08", fc="#1d4fa6",
                                ec="#0b2a63", zorder=3))
    ax.text(6.55, 2.6, "MT3608", fontsize=6.5, ha="center", va="center", color="white", fontweight="bold", zorder=5)
    ax.add_patch(Rectangle((6.3, 1.75), 0.45, 0.45, fc="#2a62d8", ec="white", lw=0.6, zorder=5))
    ax.text(6.52, 2.32, "screw", fontsize=4.8, ha="center", color="white", zorder=6)
    for n, (x, y, dy) in {"VIN-": (5.75, 3.25, -0.27), "VIN+": (5.75, 1.6, 0.27),
                          "VOUT-": (7.35, 3.25, -0.27), "VOUT+": (7.35, 1.6, 0.27)}.items():
        pad(x, y, n, dy)
    ax.text(7.9, 4.15, "MT3608 drawn turned round:\nVIN faces the TP4056", fontsize=5.3, ha="center", va="center", color="#444")

    # battery level indicator
    ax.add_patch(FancyBboxPatch((4.15, 2.5), 0.8, 0.95, boxstyle="round,pad=0,rounding_size=0.05", fc="#222",
                                ec="#000", zorder=3))
    for i in range(4):
        ax.add_patch(Rectangle((4.27 + i * 0.14, 2.6), 0.1, 0.3, fc="#ddd", zorder=4))
    ax.text(4.55, 3.85, "level\nindicator", fontsize=5.3, ha="center", va="center")
    pad(4.85, 3.3, "", 0)
    pad(4.85, 3.05, "", 0)
    ax.text(4.7, 3.3, "-", fontsize=6.5, ha="right", va="center", color="white", zorder=7)
    ax.text(4.7, 3.05, "+", fontsize=5.5, ha="right", va="center", color="white", zorder=7)

    # P1, P2: cell -> B+ / B-
    line([(3.85, 0.47), (4.15, 0.47), (4.15, 1.4), (3.0, 1.4), (3.0, 2.0)], O["P1"]["color"])
    tag(4.15, 0.95, "P1", O["P1"]["color"])
    line([(1.55, 0.47), (1.3, 0.47), (1.3, 1.4), (2.5, 1.4), (2.5, 2.0)], "black")
    tag(1.3, 0.95, "P2", "black")
    # P3: OUT- -> MT3608 VIN-, over the top
    line([(1.95, 2.0), (1.95, 1.65), (0.9, 1.65), (0.9, 5.2), (5.75, 5.2), (5.75, 3.25)], "black")
    tag(3.3, 5.2, "P3", "black")
    # P4 (female socket) + P5 (male pin) = power link
    line([(3.55, 2.0), (3.55, 1.65), (4.55, 1.65)], "red")
    tag(4.05, 1.65, "P4", "red")
    ax.add_patch(Rectangle((4.55, 1.5), 0.42, 0.3, fc="#111", ec="black", zorder=7))
    ax.plot([4.97, 5.15], [1.65, 1.65], color="#aaa", lw=2.5, zorder=6)
    line([(5.15, 1.65), (5.75, 1.65), (5.75, 1.6)], "red")
    tag(5.4, 1.33, "P5", "red")
    ax.annotate("POWER LINK (PL)\nplugged = ON\npulled apart = OFF", xy=(4.8, 1.48), xytext=(5.4, 0.25),
                fontsize=5.6, ha="center", va="center", color="#8a6d00",
                bbox=dict(fc="#fff6d6", ec="#c99a00", boxstyle="round,pad=0.2"),
                arrowprops=dict(arrowstyle="-|>", color="#c99a00", lw=0.8))
    # P6, P7: indicator on MT3608 VIN (after the link)
    line([(4.85, 3.05), (5.25, 3.05), (5.25, 1.6), (5.75, 1.6)], "red", lw=1.6)
    tag(5.25, 2.35, "P6", "red")
    line([(4.85, 3.3), (5.35, 3.3), (5.35, 3.25), (5.75, 3.25)], "black", lw=1.6)
    tag(5.2, 3.55, "P7", "black")
    # P8, P9, P10 -> breadboard
    ax.add_patch(Rectangle((9.6, 0.5), 0.9, 4.0, fc="#f7f4ec", ec="#bbb"))
    ax.text(10.05, 4.75, "bread-\nboard", fontsize=5.8, ha="center", va="center")
    line([(5.75, 1.6), (6.0, 1.1), (9.6, 1.1)], O["P8"]["color"], lw=1.8)
    tag(8.9, 1.1, "P8 -> j7", O["P8"]["color"])
    ax.add_patch(Rectangle((7.0, 0.96), 0.8, 0.28, fc="#e2c28b", ec="#7a5b22", zorder=6))
    ax.text(7.4, 0.68, "R5 100 k inside P8, taped", fontsize=5.2, ha="center", color="#7a5b22")
    line([(7.35, 1.6), (8.0, 1.6), (8.0, 2.0), (9.6, 2.0)], "red", lw=2.0)
    tag(8.8, 2.0, "P9 -> R+ 10", "red")
    line([(7.35, 3.25), (9.6, 3.25)], "black", lw=2.0)
    tag(8.6, 3.25, "P10 -> R- 11", "black")
    ax.text(0.0, -0.55, "P1 and P2 come straight from the cell, BEFORE the protection:\nsolder both ends and tape them.",
            fontsize=5.6, color="#b00000", va="center")
    return save(fig, "offboard.png")


def all_figures():
    return {"system": fig_system(), "pico": fig_pico(), "esp32": fig_esp32(), "power": fig_power(),
            "breadboard": fig_breadboard(), "circuits": fig_circuits(), "offboard": fig_offboard(),
            "steps": step_closeups()}


if __name__ == "__main__":
    for k, v in all_figures().items():
        print(k, v)
