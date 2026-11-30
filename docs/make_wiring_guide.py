"""make_wiring_guide.py - builds docs/PRJ-023_Hardware_Wiring_Guide.pdf from hardware.json.

    python docs/make_wiring_guide.py
Every pin, hole, wire and part in the PDF comes from hardware.json or pico/config.py, so the
guide cannot disagree with the code (tests/config_match_test.py checks the code side).
"""
import json
import os
import re
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle, Image,
                                KeepTogether, PageBreak, CondPageBreak)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import figures  # noqa: E402

HW = json.load(open(os.path.join(ROOT, "hardware.json"), encoding="utf-8"))
CFG = {}
exec(open(os.path.join(ROOT, "pico", "config.py"), encoding="utf-8").read(), CFG)
OUT = os.path.join(HERE, "PRJ-023_Hardware_Wiring_Guide.pdf")
TITLE = "PRJ-023 Vision Vest - Hardware wiring guide"

BLUE = colors.HexColor("#2a5d9f")
HEAD_BG = colors.HexColor("#dce8f6")
GRID = colors.HexColor("#9db7d8")
GREY = colors.HexColor("#efefef")
RED = colors.HexColor("#b00000")

base = ParagraphStyle("b", fontName="Helvetica", fontSize=9.2, leading=12.2, spaceAfter=4, alignment=TA_LEFT)
small = ParagraphStyle("s", parent=base, fontSize=8, leading=10, spaceAfter=0)
cell = ParagraphStyle("c", parent=base, fontSize=7.8, leading=9.6, spaceAfter=0)
cellb = ParagraphStyle("cb", parent=cell, fontName="Helvetica-Bold")
h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=BLUE,
                    spaceAfter=8)
h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=BLUE,
                    spaceBefore=8, spaceAfter=5)
h3 = ParagraphStyle("h3", parent=base, fontName="Helvetica-BoldOblique", fontSize=10.5, leading=13, textColor=BLUE,
                    spaceBefore=6, spaceAfter=3)
cap = ParagraphStyle("cap", parent=base, fontName="Helvetica-Oblique", fontSize=7.8, leading=9.5,
                     textColor=colors.HexColor("#444"), spaceAfter=8)
bullet = ParagraphStyle("bl", parent=base, leftIndent=11, bulletIndent=2, spaceAfter=2.5)
num = ParagraphStyle("n", parent=base, leftIndent=13, bulletIndent=0, spaceAfter=2)
code = ParagraphStyle("code", parent=base, fontName="Courier", fontSize=8.6, leading=11, spaceAfter=0)
warn = ParagraphStyle("w", parent=base, textColor=RED)

S = []          # the story


def P(t, st=base):
    S.append(Paragraph(t, st))


def B(items):
    for t in items:
        S.append(Paragraph(t, bullet, bulletText="•"))


def N(items, start=1):
    for i, t in enumerate(items, start):
        S.append(Paragraph(t, num, bulletText="%d" % i))


def check(t):
    S.append(Paragraph("<b>Check:</b> " + t, base))


def codebox(lines):
    t = Table([[Paragraph("<br/>".join(l.replace("&", "&amp;").replace("<", "&lt;").replace(" ", "&nbsp;")
                                       for l in lines), code)]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREY), ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    S.append(t)
    S.append(Spacer(1, 4))


def notebox(title, lines, color="#fff6d6", edge="#c99a00"):
    content = [Paragraph("<b>%s</b>" % title, small)] + [Paragraph(l, small) for l in lines]
    t = Table([[content]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(color)),
                           ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(edge)),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    S.append(t)
    S.append(Spacer(1, 6))


def table(header, rows, widths, keep_with=None):
    data = [[Paragraph(h, cellb) for h in header]]
    data += [[Paragraph(str(c), cell) for c in r] for r in rows]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("GRID", (0, 0), (-1, -1), 0.5, GRID),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2), ("LEFTPADDING", (0, 0), (-1, -1), 3)]))
    if keep_with:
        S.append(KeepTogether(keep_with + [t, Spacer(1, 6)]))
    else:
        S.append(t)
        S.append(Spacer(1, 6))


def fig(path, width_mm, caption, max_h_mm=None, head=None):
    from PIL import Image as PI
    w, h = PI.open(path).size
    W = width_mm * mm
    H = W * h / w
    if max_h_mm and H > max_h_mm * mm:
        H = max_h_mm * mm
        W = H * w / h
    S.append(KeepTogether((head or []) + [Image(path, width=W, height=H), Paragraph(caption, cap)]))


def heading(t, st=h2):
    """Headings are kept with what follows: a heading never sits alone at the bottom of a page."""
    S.append(CondPageBreak(45 * mm))
    S.append(Paragraph(t, st))


def hole_text(h):
    if h.startswith("R+"):
        return "right red (+) rail, row %s" % h[2:]
    if h.startswith("R-"):
        return "right blue (-) rail, row %s" % h[2:]
    if h.startswith("L+"):
        return "LEFT red (+) rail, row %s" % h[2:]
    if h.startswith("L-"):
        return "LEFT blue (-) rail, row %s" % h[2:]
    m = re.fullmatch(r"([a-j])(\d+)", h)
    if m:
        pin = pico_pin_at(h)
        return "<b>%s</b>%s" % (h, " (next to Pico pin %d)" % pin if pin else "")
    return h


def pico_pin_at(h):
    m = re.fullmatch(r"([a-j])(\d+)", h)
    col, row = m.group(1), int(m.group(2))
    if row > 20:
        return None
    return row if col <= "e" else 41 - row


# ============================================================================ build
def build():
    figs = figures.all_figures()
    b = figures.budget()
    wires = HW["wires"]
    comps = HW["components"]
    off = HW["offboard"]
    by_step = lambda lst, s: [x for x in lst if x["step"] == s]  # noqa: E731

    P("PRJ-023 Vision Vest: Hardware Wiring Guide", h1)
    P("How to wire the Raspberry Pi Pico 2 W, the HC-SR04 distance sensor, the buzzer, the ESP32-S3-CAM camera and "
      "the battery power (one 18650 cell, TP4056 charger, MT3608 boost converter) on a BB-01 830-point breadboard. "
      "The cell, the TP4056, the MT3608 and the battery indicator are soldered together OFF the breadboard "
      "(Figure 7); only three wires from them go into the board. "
      "It uses <b>only the parts you already have</b>, plus resistors from your supplies. Written for a first-time "
      "builder. The pin numbers are the ones in <b>pico/config.py</b>. Do not move a wire without changing the code too.")
    P("After the wiring, run <b>setup.bat</b> once, then <b>start.bat</b>. That is all (Section 12).")
    heading("Read this first")
    B(["<b>This vest is an aid, not a replacement for a white cane.</b> The distance sensor looks straight ahead at "
       "chest height. It does not see steps down, kerbs, holes or things at head height.",
       "Read the whole guide once before you connect anything.",
       "<b>Lithium cells are dangerous when shorted.</b> Never let a bare + wire touch a - wire. Tape every bare end. "
       "Charge on a table, never while the vest is worn. Stop at once if a cell gets hot, swells or smells.",
       "<b>P1 and P2 (cell to B+ / B-) come straight from the cell, before the TP4056's protection.</b> Nothing "
       "limits the current there. Solder both ends (no push-on jumper sockets) and tape them, so they can never slip "
       "off and touch each other.",
       "<b>Do not use the black 2-cell holder.</b> It is wired for two cells in series (7.4-8.4 V): wrong for this "
       "project. The cell's own tabs are used instead.",
       "<b>The MT3608 can output far more than 5 V out of the box.</b> Set it to 5.0 V with a meter <b>before</b> its "
       "output touches the breadboard (Step B).",
       "<b>Polarity:</b> the TP4056 has no reverse-battery protection. Cell + goes to B+, cell - to B-. Check twice.",
       "<b>Wire with the power off:</b> power link PL pulled apart (P4 off P5) and the Pico's USB cable unplugged.",
       "The Pico's pins take 3.3 V at most. The HC-SR04's Echo output (5 V) reaches the Pico only through its divider.",
       "<b>Never connect anything to Pico pin 40 (VBUS).</b> Power goes in at pin 39 (VSYS) through D1 + D2.",
       "<b>Never plug the ESP32's programmer base board into USB while the camera is on the vest's 5 V wires.</b> "
       "Upload with the camera off the vest.",
       "Heat: the MT3608 gets warm in use, the TP4056 gets warm while charging. Give both air in the final box.",
       "The battery current (up to about 1.2 A) passes through the power link PL (P4's socket on P5's pin). Push it "
       "fully together. For the finished vest, replace it with a soldered joint or a switch (Section 11)."])

    # ------------------------------------------------------------------ 1 parts
    heading("1. Parts list")
    P("<b>Parts in the build.</b> Everything here is in your photos, except the resistors (from your supplies).")
    table(["Qty", "Ref", "Part", "Used for"], [[p["qty"], p["ref"], p["part"], p["use"]] for p in HW["parts"]],
          [10, 16, 66, 78])
    table(["Qty", "Ref", "Part", "Only if ..."], [[p["qty"], p["ref"], p["part"], p["use"]] for p in HW["parts_optional"]],
          [10, 16, 66, 78], keep_with=[Paragraph("<b>Optional.</b> Only without a multimeter (Step B box).", base)])
    table(["Part you have", "Why it is not used"], [[p["part"], p["why"]] for p in HW["not_used"]], [50, 120],
          keep_with=[Paragraph("<b>Parts you have that stay out.</b>", base)])
    P("A <b>multimeter</b> is strongly recommended for Steps A, B and Section 10. Without one, Step B shows how to "
      "use the Pico as a voltmeter. Find the cell's + tab by its end: the + end has the raised cap.")

    # ------------------------------------------------------------------ 2 overview
    fig(figs["system"], 170, head=[Paragraph("2. How the parts work together", h2)], caption="Figure 1. The parts and how they talk. Red = power. The Pico and the camera both use Wi-Fi; "
        "the buzzer is wired straight to the Pico so it works with no Wi-Fi and no laptop.")
    B(["The <b>Pico</b> pings the HC-SR04 every %d ms and takes the median of the last %d readings. It beeps the buzzer "
       "faster as you get closer: from %d cm, fast from %d cm, a continuous tone below %d cm." % (
           CFG["PING_EVERY_MS"], CFG["MEDIAN_WINDOW"], CFG["WARN_CM"], CFG["FAST_CM"], CFG["STOP_CM"]),
       "The Pico sends the distance to the laptop 10 times a second over Wi-Fi (UDP port %d). It finds the laptop "
       "by itself: no IP address to type." % CFG["LAPTOP_PORT"],
       "The <b>ESP32-S3-CAM</b> streams video. It sits on the breadboard but only its 5V and GND pins are wired: "
       "the video goes by Wi-Fi.",
       "The <b>laptop</b> runs YOLO on the video, splits it into left / center / right, adds the distance and speaks "
       "\"Stop\", \"Go left\", \"Go right\" or \"Path clear\"."])

    # ------------------------------------------------------------------ 3 Pico
    heading("3. Know the Pico pins")
    P("Figure 2 shows the Pico from above with the USB socket at the top. Every pin used by this project is coloured.")
    fig(figs["pico"], 168, "Figure 2. Pico 2 W pins used by this project. Compare it with the official Raspberry Pi "
        "pinout for your board.", max_h_mm=135)
    rows = [[p["pin"], p["gp"], p["config"] or "-", p["use"]] for p in sorted(HW["pico_pins"], key=lambda p: p["pin"])]
    table(["Pin", "Name", "In pico/config.py", "Connected to"], rows, [14, 18, 40, 98])

    # ------------------------------------------------------------------ 4 ESP32
    fig(figs["esp32"], 165, head=[Paragraph("4. Know the ESP32-S3-CAM", h2)], caption="Figure 3. ESP32-S3-CAM header pins, as printed on your board. Only 5V and GND are wired.")
    B(["<b>On the breadboard:</b> it straddles the middle gap with its left pins in column b and its right pins in "
       "column i, rows 40-47, camera end toward the Pico. The two pin rows of this board type are 0.9 inch apart, "
       "which is exactly b to i. Check yours with a ruler first (22.9 mm between the rows). If it does not fit, "
       "do not force it: leave it off the board and connect its 5V and GND pins with two female-male jumpers to "
       "the same rail rows.","The camera ribbon goes into the connector at the top: lift the dark latch, slide the ribbon in with the "
       "contacts facing the board, press the latch down.",
       "The camera pin map in esp32cam/camera_pins.h is the ESP32-S3-EYE map. Every GPIO it uses is hidden "
       "under your board, which fits this board type. It is <b>not confirmed</b> with a schematic: if the camera "
       "console says \"camera init failed\", ask the seller for the pin table.",
       "The camera sensor type (OV2640 / OV3660 / OV5640) is printed by the board at start-up; setup.bat shows it. "
       "The board makes the sensor's supply voltages itself from 5 V."])

    # ------------------------------------------------------------------ 5 power
    fig(figs["power"], 170, head=[Paragraph("5. Power plan", h2)], caption="Figure 4. Power plan. Battery -> TP4056 -> power link -> MT3608 (5.0 V) -> 5 V rail -> "
        "each part. One common ground for everything.")
    rows = [[r["load"], r["avg_ma"], r["peak_ma"]] for r in HW["power_budget"]]
    rows.append(["<b>Total on the 5 V rail</b>", "<b>%d</b>" % b["avg"], "<b>%d</b>" % b["peak"]])
    rows.append(["Battery side, 85 %% efficient, at 3.7 V (+ indicator)", "%.0f" % b["i_nom"], "-"])
    rows.append(["Battery side at 3.3 V (nearly empty)", "%.0f" % b["i_low"], "%.0f" % b["i_peak_low"]])
    table(["Load", "Average mA", "Peak mA"], rows, [110, 30, 30])
    B(["<b>One MT3608 is enough, but with little spare.</b> It gives about 1 A at 5 V from a 3-4 V cell. The vest "
       "needs about %d mA, with Wi-Fi peaks of about %d mA. To keep margin the camera sketch streams at 640x480, "
       "15 fps, Wi-Fi power 15 dBm, and its RGB LED is dimmed." % (b["avg"], b["peak"]),
       "If the camera restarts by itself (\"Brownout detector\" on its console), lower CAM_FRAME_SIZE to "
       "FRAMESIZE_QVGA and WIFI_TX_POWER to WIFI_POWER_11dBm at the top of esp32cam.ino, then run setup.bat esp32.",
       "<b>Run time:</b> about 2.5 W from the cell. One good 2500 mAh cell (about 9 Wh) gives about 3 hours. "
       "The printed mAh on cheap cells is often too high: measure it once (Walkthrough guide test).",
       "The 1000 uF capacitor C1 covers the short Wi-Fi current bursts. The 100 nF C2 filters fast noise.",
       "D1 and D2 (two 1N4148 side by side) feed the Pico's VSYS and stop USB power from the Pico flowing back into "
       "the vest. Each 1N4148 is rated 200-300 mA; the Pico draws under 150 mA."])

    # ------------------------------------------------------------------ 6 circuits
    fig(figs["circuits"], 172, head=[Paragraph("6. The four small circuits", h2)], caption="Figure 5. (a) Pico power input. (b) HC-SR04 Echo divider: 5 V -> 3.33 V. "
        "(c) The buzzer is switched by the S8050; D3 absorbs the switch-off spike. (d) Battery sense: half the cell "
        "voltage goes to GP28.")
    P("<b>Know your transistor:</b> hold the S8050 with the flat, printed face toward you and the legs down. "
      "The legs are <b>E, B, C</b> from left to right. (The BC547 is different: C, B, E. It is not used.)")
    P("<b>Know your diodes:</b> the black band is the cathode (k). In this guide the band end is always named.")
    P("<b>Resistor colours:</b> 1 kohm = brown-black-red. 100 kohm = brown-black-yellow. 10 kohm = brown-black-orange.")

    # ------------------------------------------------------------------ 7 board
    S.append(PageBreak())
    P("7. The breadboard layout", h2)
    P("Every hole has a name: a letter (a-j across) and a row (1-63 down). Holes a-e of one row are joined, and so are "
      "f-j. Both pairs of rails (+ red, - blue) run the full length: check this with the meter, because some "
      "boards break the rails in the middle. W2 and W3 join the left rails to the right rails. "
      "Each circuit sits next to the Pico pin it uses: the distance sensor on the left, the buzzer on the right, "
      "the camera below.", small)
    fig(figs["breadboard"], 170, "Figure 6. Complete layout. W = jumper wire. P8, P9, P10 come from the off-board power assembly (Figure 7). "
        "The Pico sits in columns c and h, rows 1-20, USB toward row 1. The ESP32-S3-CAM sits in columns b and i, "
        "rows 40-47.", max_h_mm=218)

    # ------------------------------------------------------------------ 8 steps
    heading("8. Step-by-step wiring")
    P("Do Steps A to H in order. Power link out and USB unplugged the whole time, except where a step says otherwise.")

    # Step A
    fig(figs["offboard"], 170, head=[Paragraph("Step A: " + HW["steps"]["A"], h3)],
        caption="Figure 7. The off-board power assembly, soldered together away from the breadboard. Pad names are "
                "printed on each board. The MT3608 is drawn turned round so its VIN pads face the TP4056.")
    N(["Find the + tab: it is welded to the end with the raised cap. Meter on DC volts across the two tabs: "
       "+3.0 to +4.2 V means the red probe is on +. Mark the + tab with red tape.",
       "Solder P1 (red) from the + tab to the TP4056's <b>B+</b> pad, and P2 (black or brown) from the - tab to "
       "<b>B-</b>. One tab at a time, and tape the first before you start the second.",
       "Heat the tab end only, 2-3 seconds, away from the cell. Do not nick or melt the purple wrapper.",
       "Do not use push-on jumper sockets here: they can slip off and short the cell. Solder both ends.",
       "Plug USB-C into the TP4056: red LED = charging, blue or green = full. Charge it full before Step B."])
    table(["Wire", "Colour", "From", "To", "Note"], [[o["id"], o["color"], o["from"], o["to"], o["note"]]
                                                   for o in by_step(off, "A")], [14, 18, 32, 28, 78])
    check("B+ to B- reads the cell voltage, 3.0 - 4.2 V (positive with the red probe on B+). The red LED lights "
          "with USB-C in.")

    # Step B
    heading("Step B: " + HW["steps"]["B"], h3)
    N(["Solder P3 (black) from the TP4056's <b>OUT-</b> to the MT3608's <b>VIN-</b>.",
       "Power link: cut a female-male jumper in half. Solder the half with the <b>female socket</b> to <b>OUT+</b> "
       "(P4) and the half with the <b>male pin</b> to the MT3608's <b>VIN+</b> (P5). The live side gets the covered "
       "socket, so it cannot short when unplugged.",
       "Battery indicator: its + pad to <b>VIN+</b> (P6), its - pad to <b>VIN-</b> (P7). It now shows the level only "
       "while the power link is plugged in.",
       "Solder P8 (purple) to <b>VIN+</b> with <b>R5 (100 kohm) soldered into its middle</b>: cut the wire, solder "
       "one resistor leg to each end, tape over it. Solder P9 (red) to <b>VOUT+</b> and P10 (black) to <b>VOUT-</b>. "
       "Give the free ends of P8, P9 and P10 a male pin (the other halves of cut jumpers) so they fit the breadboard. Keep them OUT of the board "
       "for now, ends apart.",
       "Plug P4 onto P5. The indicator lights up and the MT3608 is on.",
       "Measure between the pins of P9 (+) and P10 (-). Turn the MT3608's brass screw slowly until the meter reads "
       "<b>5.00 V</b> (4.95 - 5.10 V is fine). It may take many turns. Watch the meter, not the direction.",
       "Pull P4 off P5. The MT3608 is set: do not touch the screw again."])
    table(["Wire", "Colour", "From", "To", "Note"], [[o["id"], o["color"], o["from"], o["to"], o["note"]]
                                                   for o in by_step(off, "B")], [14, 16, 32, 40, 68])
    notebox("No multimeter? Use the Pico as a voltmeter (do Step C first, then come back).", [
        "1. Pico on the board (Step C), W1 in, USB to the laptop. Copy pico/config.py to the Pico (setup.bat pico).",
        "2. Wire the 11:1 divider: " + "; ".join(HW["meter_option"]["parts"]) + ". P10 goes in R-11 as normal.",
        "3. In Thonny open tests/mt3608_meter.py and press Run. Plug P4 onto P5. Turn the screw until it shows "
        "5.00 V. Even 28 V is safe for the Pico through this divider.",
        "4. Pull P4 off P5. Remove R7, R8, M1, M2. Continue with Step D."])
    check("power link apart, the indicator is dark, and the MT3608 output measured 4.95 - 5.10 V. Tape every "
          "solder joint of the assembly.")

    CLOSEUP = {"C": 8, "E": 9, "F": 10, "G": 11, "H": 12}
    for st in "CDEFGH":
        head = Paragraph("Step %s: %s" % (st, HW["steps"][st]), h3)
        if st in CLOSEUP:
            S.append(CondPageBreak(95 * mm))
            fig(figs["steps"][st], 165, "Figure %s. Step %s close-up. This step's parts in full colour; the rest is "
                "faded." % (CLOSEUP[st], st), head=[head])
        else:
            S.append(CondPageBreak(45 * mm))
            S.append(head)
        if st == "C":
            N(["Push the Pico in with its USB socket toward row 1: pins 1-20 in column c (rows 1-20), pins 21-40 in "
               "column h. Press evenly on both sides.",
               "D1 and D2: band (cathode) end into i2 and j2 (the VSYS row), the other leg into the red rail at rows "
               "1 and 3.",
               "W1 from j8 (GND pin 33) to the blue rail."])
        if st == "D":
            N(["Push P9 (MT3608 VOUT+) into the right red (+) rail at row 10 and P10 (VOUT-) into the right blue (-) "
               "rail at row 11.",
               "C2 (104) across the right rails at row 13. C1: long leg (+) in the red rail, stripe (-) in the blue "
               "rail, at row 49 (next to the camera, the biggest load).",
               "W2 and W3 at the bottom: right red to left red (row 60), right blue to left blue (row 61).",
               "Keep the power link apart."])
        if st == "E":
            N(["Push P8 (purple, with R5 inside) into <b>j7</b>, the GP28 row.",
               "R6 (100 kohm) stands upright: one leg in i7, the other in i8 (the GND pin 33 row)."])
        if st == "F":
            N(["The HC-SR04 stays off the board on four female-male jumpers, so it can face forward.",
               "Read the labels on its pins: Vcc, Trig, Echo, Gnd (your module also prints SCL/Rx and Tx/SDA).",
               "Everything in this step is on the LEFT half (columns a-e) and the left rails."])
        if st == "G":
            N(["Find E, B and C on the S8050 first (flat face toward you, legs down: E B C). Put E in h22, B in h23, "
               "C in h24.",
               "R4 from i20 (GP16 row) to i23 (base row). D3: plain end in i24, band in the red rail.",
               "The buzzer straddles the middle gap: its + leg (longer, '+' on the sticker) in e24, the other in f24. "
               "Put it in last, it covers the holes around it.",
               "W10 from a24 to the LEFT red rail. Peel the 'remove seal after washing' sticker off only if it is too "
               "quiet."])
        if st == "H":
            N(["Take the ESP32-S3-CAM off its programmer base board. The camera ribbon stays in.",
               "Push it into the board: left pins in column b, right pins in column i, rows 40-47, camera end up "
               "toward the Pico. Its 5V pin lands in i47 and its GND pin in i46.",
               "W11 from j47 to the red rail, W12 from j46 to the blue rail."])
        cs = by_step(comps, st)
        ws = by_step(wires, st)
        if cs:
            rows = []
            for c in cs:
                legs = "; ".join("%s %s" % (k.upper() if c["kind"] == "npn" else
                                            {"a": "leg 1" if c["kind"] in ("res", "cap") else
                                             ("+ leg" if c["kind"] in ("ecap", "buzzer") else "anode"),
                                             "k": "leg 2" if c["kind"] in ("res", "cap") else
                                             ("band (cathode)" if c["kind"] == "diode" else "- leg")}[k],
                                            hole_text(c[k]))
                                 for k in ("e", "b", "c", "a", "k") if k in c)
                rows.append([c["ref"], c["value"], legs, c["note"]])
            table(["Part", "Value", "Legs go into", "Note"], rows, [12, 24, 80, 54])
        if ws:
            rows = [[w["id"], w["type"], w["color"], hole_text(w["from"]), hole_text(w["to"]), w["note"]] for w in ws]
            table(["Wire", "Type", "Colour", "From", "To", "Note"], rows, [12, 16, 15, 42, 42, 43])
        checks = {
            "C": "meter on continuity: Pico pin 33 GND beeps with the blue rail; pin 40 VBUS beeps with nothing.",
            "D": "meter on resistance between the red and blue rails: more than 1 kohm (no short). The left red rail "
                 "beeps with the right red rail, and the left blue with the right blue. C1's stripe faces the blue rail.",
            "E": "GP28 (j7) to the blue rail reads about 100 kohm; the MT3608 VIN+ pad to j7 also about 100 kohm.",
            "F": "a20 (GP15) to the blue rail reads about 2 kohm; the Echo wire's end to a20 about 1 kohm; the Trig "
                 "wire beeps with GP14 (b19). Echo does not beep with any Pico pin.",
            "G": "E (h22) beeps with the blue rail; the buzzer's + leg beeps with the red rail; D3's band is in the "
                 "red rail; i20 to i23 reads 1 kohm.",
            "H": "the ESP32's 5V pin beeps with the red rail and its GND pin with the blue rail. No other ESP32 pin "
                 "beeps with anything.",
        }
        check(checks[st])

    # ------------------------------------------------------------------ 9 list
    heading("9. Complete connection list")
    P("Use this table to check every connection one by one. The same data draws Figure 6.")
    rows = [[o["id"], "soldered", o["color"], o["from"], o["to"]] for o in off]
    rows += [[w["id"], w["type"], w["color"], hole_text(w["from"]), hole_text(w["to"])] for w in wires]
    for c in comps:
        legs = [c[k] for k in ("e", "b", "c", "a", "k") if k in c]
        rows.append([c["ref"], "part", c["value"], hole_text(legs[0]), " / ".join(hole_text(x) for x in legs[1:])])
    table(["Ref", "Type", "Colour / value", "From", "To"], rows, [14, 20, 28, 54, 54])

    # ------------------------------------------------------------------ 10 checks
    heading("10. Checks before power-on")
    P("<b>Without power</b> (power link apart, USB unplugged), multimeter on continuity / resistance:")
    B(["Red rail to blue rail: no beep, more than 1 kohm.",
       "The P4 socket to the P5 pin: no beep while the power link is apart. B+ to OUT-: no beep (no short).",
       "Pico pin 40 (VBUS): beeps with nothing. Pin 39 (VSYS) to the red rail: the diode test shows about 0.6 V one "
       "way and nothing the other way.",
       "Every row of Section 9 checked once."])
    P("<b>USB only</b> (Pico's USB to the laptop, power link still apart):")
    B(["The Pico's green LED blinks after setup.bat has copied the firmware. Nothing gets warm.",
       "Red rail to blue rail: 0 V (the diodes stop USB power reaching the rail). If you read about 4-5 V, D1/D2 are "
       "the wrong way round."])
    P("<b>Battery power</b> (plug P4 onto P5):")
    B(["Red rail to blue rail: 4.95 - 5.10 V. The indicator shows the battery level.",
       "One short beep from the buzzer at start, two short beeps when the Pico joins the Wi-Fi.",
       "Hold your hand 30 cm in front of the HC-SR04: the buzzer sounds. Take it away: silence.",
       "The ESP32's RGB LED blinks blue (joining Wi-Fi) then green. Red = camera problem.",
       "After 5 minutes: touch the MT3608, TP4056 and the Pico. Warm is fine, too hot to hold is not."])

    # ------------------------------------------------------------------ 11 trouble
    heading("11. Troubleshooting")
    rows = [
        ["Nothing happens with the power link plugged", "Cell flat, or the TP4056 protection tripped after a short", "Plug USB-C into the "
         "TP4056 for a few seconds: this resets the protection. Measure the cell."],
        ["Rail is far above 5.1 V", "MT3608 not set", "Pull the power link apart at once. Redo Step B with P9/P10 out of the board."],
        ["Rail below 4.8 V under load", "Cell nearly empty, or a loose power link", "Charge. Push P4 fully onto P5."],
        ["Camera restarts again and again", "Wi-Fi current peaks too big for the MT3608 at a low cell", "Charge; then lower "
         "frame size and Wi-Fi power (Section 5)."],
        ["Buzzer always on", "C and E swapped, or BZ1 - in the wrong row", "Check Q1 legs (E h22, B h23, C h24) and BZ1 - in f24."],
        ["Buzzer never sounds", "R4 or W10 missing; left rails not linked; buzzer backwards", "Check R4 i20-i23, W10, W2/W3; + leg in e24."],
        ["Pico says 'no_echo' / sensor fault", "Echo or Trig wire, or the divider", "Trig to b19, Echo to a23, W8 b26-b20. a20 to "
         "ground must read about 2 kohm."],
        ["Distance jumps around", "Soft or angled target, loose jumper", "Test against a flat wall; push the F-M jumpers on."],
        ["Battery shows 0 V on the laptop", "Power link apart, or P8 / R5 / R6 missing", "Check Step E."],
        ["Pico not found by setup.bat", "Charge-only USB cable, or Thonny open", "Use a data cable; close Thonny."],
        ["ESP32 upload fails", "Board not in download mode", "Hold IO0, press RST, release IO0, run setup.bat esp32."],
        ["'camera init failed'", "Ribbon not seated, or other pin map", "Reseat the ribbon. If it stays, ask the seller "
         "for the pin table and edit camera_pins.h."],
    ]
    table(["Symptom", "Likely cause", "Fix"], rows, [45, 55, 70])
    P("<b>For the finished vest:</b> once everything works on the breadboard, move the same circuit to perfboard and "
      "solder it (walking shakes jumpers loose). Keep a removable power link or solder in a switch you already have.")

    # ------------------------------------------------------------------ 12 next
    heading("12. Next: setup and start")
    P("Double-click <b>setup.bat</b> in the project folder once. It asks for the Wi-Fi name and password, installs "
      "everything, puts the firmware on the Pico and the camera, and tests the voice. Then:")
    codebox(["setup.bat               (once; repeat one part with: setup.bat pico / esp32 / wifi)",
             "setup.bat test-pico     (optional: buzzer, distance at 30 cm and 100 cm, battery)",
             "start.bat               (every time: the vest program with voice and the video window)",
             "start.bat --demo        (no hardware needed)"])
    check("start.bat shows 'pico: ok' and the video, and says 'Vision Vest ready'.")

    heading("Sources and limits")
    P("<b>Checked:</b> every pin, hole and wire in this guide comes from hardware.json. tests/config_match_test.py "
      "traces the breadboard into nets and checks every circuit (Echo divider, buzzer driver, VSYS diodes, battery "
      "sense, rails) and that pico/config.py, laptop/settings.py and the camera sketch use the same pins and ports. "
      "Board labels were read from your photos: ESP32-S3-CAM headers, S3-N16R8 module, MT3608 VIN/VOUT pads, TP4056 "
      "B+/B-/OUT+/OUT- pads, S8050 and BC547 markings, TMB12 active buzzer, Nichicon 1000 uF 16 V, 104 ceramic.")
    P("<b>Run on a computer, not on hardware:</b> the Pico firmware on simulated hardware with the real laptop "
      "receiver (17 checks), the navigation logic (17 cases), the UDP link and the MJPEG reader with fake devices, "
      "and the demo mode.")
    P("<b>Not tested on real hardware:</b> nothing in this guide has been built and measured. The current figures "
      "are typical datasheet-level values, not measurements. The ESP32-S3-CAM camera pin map is not confirmed with "
      "the seller's schematic. The ESP32 sketch was not compiled here (no Arduino toolchain available). The glass "
      "diodes are assumed to be 1N4148: read the print with a magnifier ('4148'). The 18650 capacity is unknown.")
    P("Datasheets used: Raspberry Pi Pico 2 W datasheet (VSYS input, ADC, VBUS), MT3608 (4 A switch limit), "
      "TP4056 / DW01A, HC-SR04, S8050, 1N4148.", small)

    doc = BaseDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=16 * mm,
                          bottomMargin=16 * mm, title="PRJ-023 Vision Vest Hardware Wiring Guide",
                          author="PRJ-023 team")

    def footer(c, d):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.grey)
        c.drawString(20 * mm, 9 * mm, TITLE)
        c.drawRightString(190 * mm, 9 * mm, "Page %d" % d.page)
        c.restoreState()

    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=footer)])
    doc.build(S)
    return OUT


if __name__ == "__main__":
    print(build())
