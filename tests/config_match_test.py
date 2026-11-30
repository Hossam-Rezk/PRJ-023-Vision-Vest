"""config_match_test.py - the wiring (hardware.json), the Pico code, the laptop code and the camera
sketch must agree. Also checks the breadboard layout electrically: every wire and part is traced
into nets, and each circuit must connect exactly as designed (no hole used twice, no short).

    .venv\\Scripts\\python tests\\config_match_test.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "laptop"))
HW = json.load(open(os.path.join(ROOT, "hardware.json"), encoding="utf-8"))
results = []


def check(name, good, detail=""):
    results.append(bool(good))
    print("%-4s %-58s %s" % ("PASS" if good else "FAIL", name, detail))


def load_pico_config():
    ns = {}
    exec(open(os.path.join(ROOT, "pico", "config.py"), encoding="utf-8").read(), ns)
    return ns


cfg = load_pico_config()
import settings as S  # noqa: E402
ino = open(os.path.join(ROOT, "esp32cam", "esp32cam.ino"), encoding="utf-8").read()

# ------------------------------------------------------------------ code vs code
for p in HW["pico_pins"]:
    if p["config"]:
        check("pico/config.py %s = GP%s (hardware.json)" % (p["config"], p["value"]),
              cfg.get(p["config"]) == p["value"], "config has %s" % cfg.get(p["config"]))
check("UDP port: Pico LAPTOP_PORT = laptop LISTEN_PORT", cfg["LAPTOP_PORT"] == S.LISTEN_PORT)
check("UDP port: Pico PICO_PORT = laptop PICO_PORT", cfg["PICO_PORT"] == S.PICO_PORT)
m = re.search(r"#define\s+LAPTOP_PORT\s+(\d+)", ino)
check("UDP port: camera sketch LAPTOP_PORT = laptop LISTEN_PORT", m and int(m.group(1)) == S.LISTEN_PORT)
check("STOP_CM same on Pico and laptop", cfg["STOP_CM"] == S.STOP_CM, "%s / %s" % (cfg["STOP_CM"], S.STOP_CM))
check("WARN_CM same on Pico and laptop", cfg["WARN_CM"] == S.WARN_CM, "%s / %s" % (cfg["WARN_CM"], S.WARN_CM))
check("battery-low voltage same on Pico and laptop", cfg["BATTERY_LOW_V"] == S.BATTERY_LOW_V)
check("zones in order STOP < FAST < WARN", cfg["STOP_CM"] < cfg["FAST_CM"] < cfg["WARN_CM"])

# ------------------------------------------------------------------ breadboard netlist
parent = {}


def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(a, b):
    parent[find(a)] = find(b)


def node(h):
    """hole -> electrical node. a-e and f-j of one row are two separate strips; rails are one node."""
    for prefix, name in (("R+", "RAIL+"), ("R-", "RAIL-"), ("L+", "LRAIL+"), ("L-", "LRAIL-")):
        if h.startswith(prefix):
            return name
    m = re.fullmatch(r"([a-j])(\d+)", h)
    if not m:
        return h                                   # an off-board name, e.g. "HC-SR04 Echo"
    col, row = m.group(1), int(m.group(2))
    assert 1 <= row <= 63, h
    return ("L%d" if col <= "e" else "R%d") % row


def pin_node(pin):
    """Pico on rows 1-20: pins 1-20 in column c, pins 21-40 in column h (USB at row 1)."""
    return "L%d" % pin if pin <= 20 else "R%d" % (41 - pin)


used = {}
pico_holes = {"c%d" % r for r in range(1, 21)} | {"h%d" % r for r in range(1, 21)}
EB = HW["esp32_board"]
esp_holes = {}
for i, (l, r) in enumerate(zip(HW["esp32_left"], HW["esp32_right"])):
    esp_holes["%s%d" % (EB["left_col"], EB["first_row"] + i)] = "ESP32 " + l
    esp_holes["%s%d" % (EB["right_col"], EB["first_row"] + i)] = "ESP32 " + r


def use(h, who):
    if re.fullmatch(r"[a-j]\d+", h):
        if h in pico_holes or h in esp_holes:
            check("hole %s free (used by %s)" % (h, who), False, "a Pico or ESP32 pin is there")
        if h in used:
            check("hole %s used once" % h, False, "%s and %s" % (used[h], who))
        used[h] = who


for h, name in esp_holes.items():               # the ESP32-S3-CAM sits in the board
    used[h] = name
    if name in ("ESP32 5V", "ESP32 GND"):
        union(name, node(h))
for w in HW["wires"]:
    use(w["from"], w["id"])
    use(w["to"], w["id"])
    union(node(w["from"]), node(w["to"]))
for pid, hole in HW["offboard_ends"].items():
    use(hole, pid)
    union(pid + "_end", node(hole))
comp = {}
for c in HW["components"]:
    legs = {k: c[k] for k in ("a", "k", "e", "b", "c") if k in c}
    for k, h in legs.items():
        use(h, c["ref"])
    comp[c["ref"]] = {k: node(h) for k, h in legs.items()}
check("no breadboard hole is used twice", len(results) == 0 or all(results), "%d holes used" % len(used))

N = lambda x: find(x)  # noqa: E731
GND, V5 = N("RAIL-"), N("RAIL+")
C = lambda ref, leg: N(comp[ref][leg])  # noqa: E731
P = lambda pin: N(pin_node(pin))  # noqa: E731

check("5 V rail and ground are separate (no short)", GND != V5)
check("left rails linked to the right rails (W2, W3)", N("LRAIL+") == V5 and N("LRAIL-") == GND)
check("Pico pin 33 GND on the ground rail", P(33) == GND)
check("Pico pin 40 VBUS connected to nothing", all(N(n) != P(40) for n in ("RAIL+", "RAIL-", "P8_end")))
check("VSYS (pin 39) fed by D1 and D2 from the 5 V rail",
      C("D1", "k") == C("D2", "k") == P(39) and C("D1", "a") == C("D2", "a") == V5)
check("MT3608 VOUT+ (P9) on 5 V, VOUT- (P10) on ground", N("P9_end") == V5 and N("P10_end") == GND)
check("C1 + on 5 V, - on ground; C2 across the rails",
      C("C1", "a") == V5 and C("C1", "k") == GND and {C("C2", "a"), C("C2", "k")} == {V5, GND})
off = {o["id"]: o for o in HW["offboard"]}
check("off-board chain: cell -> B+/B- -> OUT+ -> power link -> MT3608 VIN+ (P1, P4, P5)",
      off["P1"]["to"] == "TP4056 B+" and off["P2"]["to"] == "TP4056 B-" and off["P4"]["from"] == "TP4056 OUT+"
      and off["P5"]["from"] == "MT3608 VIN+" and "power link" in off["P4"]["to"] and "power link" in off["P5"]["to"])
check("off-board grounds: OUT- and indicator - on MT3608 VIN- (P3, P7)",
      off["P3"]["from"] == "TP4056 OUT-" and off["P3"]["to"] == "MT3608 VIN-" and off["P7"]["to"] == "MT3608 VIN-")
check("indicator + and battery sense taken AFTER the power link (MT3608 VIN+)",
      off["P6"]["to"] == "MT3608 VIN+" and off["P8"]["from"] == "MT3608 VIN+")
check("battery sense: VIN+ -> R5 (inside P8) -> GP28 -> R6 -> GND pin 33",
      "R5" in off["P8"]["note"] and N("P8_end") == P(34) and {C("R6", "a"), C("R6", "k")} == {P(34), P(33)})
check("HC-SR04 Vcc on 5 V, Gnd on ground", N("HC-SR04 Vcc") == V5 and N("HC-SR04 Gnd") == GND)
check("HC-SR04 Trig straight to GP14 (pin 19)", N("HC-SR04 Trig") == P(19))
check("HC-SR04 Echo -> R1 -> GP15 (pin 20) -> R2 -> R3 -> ground",
      N("HC-SR04 Echo") == C("R1", "a") and C("R1", "k") == C("R2", "a") == P(20)
      and C("R2", "k") == C("R3", "a") and C("R3", "k") == GND)
check("Echo is NOT directly on a Pico pin", N("HC-SR04 Echo") not in {P(p) for p in range(1, 41)})
check("S8050: emitter ground, base via R4 to GP16 (pin 21)",
      C("Q1", "e") == GND and {C("R4", "a"), C("R4", "k")} == {C("Q1", "b"), P(21)})
check("buzzer: + on 5 V, - on the collector", C("BZ1", "a") == V5 and C("BZ1", "k") == C("Q1", "c"))
check("D3 flyback: anode on collector, band on 5 V", C("D3", "a") == C("Q1", "c") and C("D3", "k") == V5)
check("ESP32-S3-CAM 5V and GND pins on the rails", N("ESP32 5V") == V5 and N("ESP32 GND") == GND)
others = [n for n in esp_holes.values() if n not in ("ESP32 5V", "ESP32 GND")]
check("every other ESP32 pin touches nothing", all(
    sum(1 for h, who in used.items() if N(node(h)) == N(node(hh))) == 1
    for hh, nm in esp_holes.items() if nm in others), "%d pins checked" % len(others))
signals = [P(19), P(20), P(21), P(34), C("Q1", "b"), C("Q1", "c"), C("R2", "k"), C("R1", "a"), V5, GND]
check("all signal nets are different (no accidental joins)", len(set(signals)) == len(signals))
check("every used Pico pin has a wire or part in its row", all(
    pin_node(p["pin"]) in {node(w[e]) for w in HW["wires"] for e in ("from", "to")}
    | {node(c[k]) for c in HW["components"] for k in ("a", "k", "b") if k in c}
    | {node(h) for h in HW["offboard_ends"].values()}
    for p in HW["pico_pins"] if p["pin"] in (19, 20, 21, 33, 34, 39)))

print("\nRESULT: %s (%d checks, %d failed)" % ("PASS" if all(results) else "FAIL", len(results),
                                                results.count(False)))
sys.exit(0 if all(results) else 1)
