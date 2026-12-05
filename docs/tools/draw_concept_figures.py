import sys
from pathlib import Path

SK = Path(sys.argv[1])
OUT = Path(sys.argv[2])
sys.path.insert(0, str(SK / "scripts"))
import figgen  # noqa: E402

LBL, LBLS, TTL = 3.0, 2.82, 3.2


def w(s, size=LBLS, wide=False):
    return figgen.text_width(s, size, wide)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Fig:
    def __init__(self, name, width, height):
        self.name, self.W, self.H, self.parts = name, width, height, []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, cls="lbl-s", anchor="start"):
        a = "" if anchor == "start" else f' text-anchor="{anchor}"'
        self.add(f'<text class="{cls}" x="{x:g}" y="{y:g}"{a}>{esc(s)}</text>')

    def title(self, s):
        if w(s, TTL, True) > self.W - 4:
            raise SystemExit(f"{self.name}: title too wide: {s}")
        self.text(2, 4, s, "ttl")

    def box(self, x, y, bw, lines, cls="box", first="lbl"):
        """Box with a title line and detail lines, centred, 3.6 mm line pitch."""
        h = 4.2 + 3.6 * len(lines)
        self.add(f'<rect class="{cls}" x="{x:g}" y="{y:g}" width="{bw:g}" height="{h:g}"/>')
        for i, s in enumerate(lines):
            size = LBL if (i == 0 and first == "lbl") else LBLS
            if w(s, size) > bw - 3:
                raise SystemExit(f"{self.name}: '{s}' is {w(s, size):.1f} mm, box is {bw} mm")
            self.text(x + bw / 2, y + 4.6 + 3.6 * i, s, "lbl" if size == LBL else "lbl-s", "middle")
        return h

    def person(self, x, y, bw, lines):
        self.add(f'<circle class="of" cx="{x + bw / 2:g}" cy="{y + 3:g}" r="3"/>')
        return self.box(x, y + 6.4, bw, lines) + 6.4

    def drum(self, x, y, bw, lines):
        h = 6 + 3.6 * len(lines)
        cx, rx = x + bw / 2, bw / 2
        self.add(
            f'<path class="box" d="M{x:g},{y + 2:g} L{x:g},{y + h:g} A{rx:g},2 0 0 0 {x + bw:g},{y + h:g} L{x + bw:g},{y + 2:g}"/>'
        )
        self.add(f'<ellipse class="box" cx="{cx:g}" cy="{y + 2:g}" rx="{rx:g}" ry="2"/>')
        for i, s in enumerate(lines):
            size = LBL if i == 0 else LBLS
            if w(s, size) > bw - 3:
                raise SystemExit(f"{self.name}: '{s}' too wide for drum {bw}")
            self.text(cx, y + 8.2 + 3.6 * i, s, "lbl" if i == 0 else "lbl-s", "middle")
        return h + 2

    def arrow(self, pts, above=None, below=None, at=None, room=None):
        """Arrow through pts, stopping 0.4 short. Labels centred on segment `at` (default: longest)."""
        (x2, y2), (x1, y1) = pts[-1], pts[-2]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5
        pts = pts[:-1] + [(x2 - dx / n * 0.4, y2 - dy / n * 0.4)]
        if len(pts) == 2:
            self.add(f'<line class="wa" x1="{pts[0][0]:g}" y1="{pts[0][1]:g}" x2="{pts[1][0]:g}" y2="{pts[1][1]:g}"/>')
        else:
            self.add('<polyline class="wa" points="' + " ".join(f"{a:g},{b:g}" for a, b in pts) + '"/>')
        if above is None and below is None:
            return
        segs = list(zip(pts, pts[1:]))
        seg = segs[at] if at is not None else max(segs, key=lambda s: abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))
        (ax, ay), (bx, by) = seg
        if ay == by:
            span = abs(bx - ax) - 1.2 if room is None else room
            mx = (ax + bx) / 2
            for s, yy in ((above, ay - 1.3), (below, ay + 3.3)):
                if s:
                    if w(s) > span:
                        raise SystemExit(f"{self.name}: arrow label '{s}' {w(s):.1f} mm > {span:.1f}")
                    self.text(mx, yy, s, "lbl-s", "middle")
        else:
            my = (ay + by) / 2
            lines = [s for s in (above, below) if s]
            for i, s in enumerate(lines):
                self.text(ax + 1.4, my - 1.8 * (len(lines) - 1) + 3.6 * i + 1, s, "lbl-s")

    def write(self):
        body = "\n".join(self.parts)
        (OUT / f"{self.name}.svg").write_text(
            f'<svg viewBox="0 0 {self.W:g} {self.H:g}" xmlns="http://www.w3.org/2000/svg">\n{body}\n</svg>\n',
            encoding="utf-8",
        )
        print("wrote", self.name)


def key(f, x, y, items):
    """C4 key: (cls, label) pairs, one row each, 6 mm apart."""
    f.text(x, y, "KEY", "lbl-s")
    for i, (kind, s) in enumerate(items):
        yy = y + 2 + 5.6 * i
        if kind == "arrow":
            f.add(f'<line class="wa" x1="{x:g}" y1="{yy + 2:g}" x2="{x + 7.6:g}" y2="{yy + 2:g}"/>')
        elif kind == "drum":
            f.add(
                f'<path class="box" d="M{x:g},{yy + 0.8:g} L{x:g},{yy + 3.6:g} A4,0.8 0 0 0 {x + 8:g},{yy + 3.6:g} L{x + 8:g},{yy + 0.8:g}"/>'
            )
            f.add(f'<ellipse class="box" cx="{x + 4:g}" cy="{yy + 0.8:g}" rx="4" ry="0.8"/>')
        else:
            f.add(f'<rect class="{kind}" x="{x:g}" y="{yy:g}" width="8" height="4"/>')
        f.text(x + 10, yy + 3.2, s, "lbl-s")


def system_context():
    f = Fig("system-context", 180, 104)
    f.title("DKOI AND THE SYSTEMS AROUND IT")
    f.person(2, 36, 34, ["DEVELOPER", "[PERSON]", "WRITES SCHEMAS,", "RUNS DKOI"])
    f.box(64, 40, 48, ["DKOI SIMULATOR", "[SOFTWARE SYSTEM]", "SIMULATES DEVICES", "FROM YAML SCHEMAS"])
    f.arrow([(36, 52), (64, 52)], "RUNS", "[CLI]")
    xs, bw = 136, 42
    f.box(xs, 10, bw, ["CLIENT APPLICATION", "[SOFTWARE SYSTEM]", "READS TELEMETRY,", "SENDS CONTROLS"])
    f.box(xs, 34, bw, ["MQTT BROKER", "[SOFTWARE SYSTEM]", "ROUTES TELEMETRY", "AND CONTROLS"])
    f.box(xs, 58, bw, ["WEBHOOK RECEIVER", "[SOFTWARE SYSTEM]", "STORES POSTED", "TELEMETRY"])
    f.box(xs, 82, bw, ["PROMETHEUS", "[SOFTWARE SYSTEM]", "SCRAPES METRICS"])
    # relationships, all routed through a vertical lane at x=124
    f.arrow([(136, 20), (124, 20), (124, 43), (112.0, 43)])
    f.text(122.6, 27.6, "REQUESTS", "lbl-s", "end")
    f.text(122.6, 31.2, "[REST, WS]", "lbl-s", "end")
    f.arrow([(112, 48), (136, 48)], "PUBLISHES", "[MQTT]")
    f.arrow([(112, 53), (120, 53), (120, 68), (136, 68)])
    f.text(121.4, 64.6, "POSTS", "lbl-s")
    f.text(121.4, 72.4, "[HTTP]", "lbl-s")
    f.arrow([(136, 92), (108, 92), (108, 58.6)], "SCRAPES", "[HTTP]")
    f.box(52, 80, 52, ["CONTRACT CONSUMER", "[SOFTWARE SYSTEM]", "BUILDS AGAINST THE", "EXPORTED CONTRACTS"])
    f.arrow([(80, 58.6), (80, 80)])
    f.text(81.4, 67.4, "EXPORTS", "lbl-s")
    f.text(81.4, 71.0, "[FILES]", "lbl-s")
    key(f, 4, 80, [("box", "SOFTWARE SYSTEM"), ("arrow", "RELATIONSHIP")])
    f.write()


def containers():
    f = Fig("layered-architecture", 180, 112)
    f.title("THE PARTS OF DKOI")
    f.add('<rect class="panel" x="40" y="8" width="86" height="46"/>')
    f.text(42, 12, "DKOI SIMULATOR [SOFTWARE SYSTEM]", "lbl-s")
    f.drum(2, 12, 28, ["SCHEMAS", "[YAML FILES]", "DEVICES,", "PROJECT,", "SCENARIOS"])
    f.box(44, 14, 38, ["COMMAND LINE", "[CONTAINER: TYPER]", "VALIDATE, STEP,", "EXPORT, SNAPSHOT"])
    f.box(86, 14, 38, ["SERVER", "[CONTAINER: FASTAPI]", "TICK ENGINE, REST,", "WEBSOCKET, MQTT"])
    f.add('<polyline class="w" points="16,38 16,46 105,46"/>')
    f.add('<circle class="dot" cx="52" cy="46" r="0.6"/>')
    f.arrow([(52, 46), (52, 32.6)])
    f.arrow([(105, 46), (105, 32.6)])
    f.text(18, 44.7, "LOADS [YAML]", "lbl-s")
    f.drum(44, 66, 38, ["CONTRACT FILES", "[JSON, CSV, TEXT]"])
    f.arrow([(63, 32.6), (63, 66)])
    f.text(64.4, 59.6, "WRITES", "lbl-s")
    f.text(64.4, 63.2, "[FILES]", "lbl-s")
    f.drum(86, 66, 30, ["TELEMETRY", "[JSONL FILE]"])
    f.arrow([(95, 32.6), (95, 66)])
    f.text(96.4, 59.6, "APPENDS", "lbl-s")
    f.text(96.4, 63.2, "[FILE]", "lbl-s")
    f.box(144, 12, 34, ["WEB CONSOLE", "[CONTAINER: SVELTEKIT]", "SHOWS DEVICES"])
    f.arrow([(144, 19), (124, 19)], "READS", "[REST, WS]")
    f.box(144, 36, 34, ["MQTT BROKER", "[SOFTWARE SYSTEM]"])
    f.arrow([(124, 29), (129, 29), (129, 41), (144, 41)], "PUBLISHES", "[MQTT]")
    f.box(144, 62, 34, ["WEBHOOK RECEIVER", "[SOFTWARE SYSTEM]"])
    f.arrow([(120, 32.6), (120, 67.7), (144, 67.7)], "POSTS", "[HTTP]", at=1)
    key(
        f,
        4,
        88,
        [
            ("box", "CONTAINER OR SYSTEM"),
            ("drum", "DATA STORE"),
            ("panel", "SYSTEM BOUNDARY"),
            ("arrow", "RELATIONSHIP"),
        ],
    )
    f.write()


def proc(f, cx, y, bw, text, term=False):
    """ISO 5807 process box (or terminator) 9 mm high, one lbl-s line; returns bottom y."""
    if w(text) > bw - 3:
        raise SystemExit(f"{f.name}: '{text}' {w(text):.1f} > box {bw}")
    rx = ' rx="4.5"' if term else ""
    f.add(f'<rect class="box" x="{cx - bw / 2:g}" y="{y:g}" width="{bw:g}" height="9"{rx}/>')
    f.text(cx, y + 5.6, text, "lbl-s", "middle")
    return y + 9


def decision(f, cx, y, hw, text, hh=7):
    if w(text) > 2 * hw - 12:
        raise SystemExit(f"{f.name}: '{text}' too wide for decision")
    f.add(
        f'<path class="box" d="M{cx:g},{y:g} L{cx + hw:g},{y + hh:g} L{cx:g},{y + 2 * hh:g} L{cx - hw:g},{y + hh:g} Z"/>'
    )
    f.text(cx, y + hh + 1, text, "lbl-s", "middle")
    return y + 2 * hh


def tick_loop():
    f = Fig("tick-loop", 180, 112)
    f.title("ONE ENGINE TICK")
    L, R, BW = 45, 135, 64
    proc(f, L, 8, BW, "TICK (STEP)", term=True)
    f.arrow([(L, 17), (L, 22)])
    proc(f, L, 22, BW, "LOAD RANDOM STATE IF SEEDED")
    f.add('<rect class="panel" x="6" y="36" width="78" height="54"/>')
    f.text(8, 40, "FOR EACH DEVICE", "lbl-s")
    f.arrow([(L, 31), (L, 42)])
    decision(f, L, 42, 22, "IN DROPOUT?")
    f.arrow([(L, 56), (L, 62)])
    f.text(L + 1.4, 60.4, "NO", "lbl-s")
    proc(f, L, 62, BW, "ADVANCE EACH GENERATOR")
    f.arrow([(L, 71), (L, 76)])
    proc(f, L, 76, BW, "EVALUATE FORMULAS, ALARMS")
    f.arrow([(L + 22, 49), (80, 49), (80, 94), (L, 94), (L, 98)])
    f.text(L + 23.4, 47.7, "YES", "lbl-s")
    f.add(f'<line class="w" x1="{L:g}" y1="85" x2="{L:g}" y2="94"/>')
    f.add(f'<circle class="dot" cx="{L:g}" cy="94" r="0.6"/>')
    proc(f, L, 98, BW, "ADD STEP TO ELAPSED TIME")
    f.arrow([(L + BW / 2, 102.5), (92, 102.5), (92, 12.5), (R - BW / 2, 12.5)])
    proc(f, R, 8, BW, "APPLY DUE SCENARIO STEPS")
    f.arrow([(R, 17), (R, 22)])
    proc(f, R, 22, BW, "APPLY ACTIVE RAMPS, SPIKES")
    f.arrow([(R, 31), (R, 36)])
    proc(f, R, 36, BW, "EVALUATE DUE ASSERTIONS")
    f.arrow([(R, 45), (R, 50)])
    proc(f, R, 50, BW, "SAVE RANDOM STATE IF SEEDED")
    f.arrow([(R, 59), (R, 64)])
    proc(f, R, 64, BW, "RETURN STATE SNAPSHOT", term=True)
    f.write()


def deterministic_run():
    f = Fig("deterministic-run", 180, 74)
    f.title("A SEEDED TICK")
    xs = {"OTHER CODE": 22, "ENGINE": 78, "RANDOM MODULE": 150}
    for name, x in xs.items():
        f.text(x, 12, name, "lbl", "middle")
        f.add(f'<line class="hid" x1="{x:g}" y1="14" x2="{x:g}" y2="72"/>')
    E, M, OTHER = xs["ENGINE"], xs["RANDOM MODULE"], xs["OTHER CODE"]
    rows = [
        (OTHER, M, 20, "DRAWS VALUES, STATE BECOMES G"),
        (E, M, 30, "GETSTATE: SAVE G"),
        (E, M, 38, "SETSTATE: LOAD ENGINE STATE E"),
        (E, M, 46, "GENERATORS DRAW VALUES FROM E"),
        (E, M, 54, "GETSTATE: KEEP E FOR NEXT TICK"),
        (E, M, 62, "SETSTATE: RESTORE G"),
    ]
    for a, b2, y, label in rows:
        f.arrow([(a, y), (b2, y)])
        if a == OTHER:
            continue
        if w(label) > abs(b2 - a) - 2:
            raise SystemExit(f"seq label {label}")
        f.text((a + b2) / 2, y - 1.3, label, "lbl-s", "middle")
    f.text((OTHER + E) / 2, 18.7, "DRAWS VALUES", "lbl-s", "middle")
    f.text((E + M) / 2, 18.7, "STATE BECOMES G", "lbl-s", "middle")
    f.add(f'<rect class="of" x="{E - 1.4:g}" y="27" width="2.8" height="38"/>')
    f.text(E - 3, 70, "ENGINE.TICK", "lbl-s", "end")
    f.write()


def contract_fanout():
    f = Fig("contract-fanout", 180, 112)
    f.title("ONE SCHEMA, EVERY OUTPUT")
    f.drum(2, 36, 26, ["SCHEMAS", "[YAML]"])
    f.box(36, 38, 30, ["VALIDATE", "AND LOAD"], first="lbl-s")
    f.arrow([(28, 45), (36, 45)])
    f.box(74, 34, 36, ["DEVICE MODEL", "FIELDS, CONTROLS,", "ALARMS, METADATA"])
    f.arrow([(66, 45), (74, 45)])
    f.add('<rect class="panel" x="122" y="6" width="56" height="53"/>')
    f.text(124, 10, "LIVE TRANSPORTS", "lbl-s")
    f.add('<rect class="panel" x="122" y="62" width="56" height="46"/>')
    f.text(124, 66, "CONTRACT FILES", "lbl-s")
    live = [
        "REST",
        "WEBSOCKET",
        "MQTT",
        "JSONL FILE",
        "WEBHOOK",
        "METRICS",
        "MODBUS TCP",
        "OPC UA",
        "KAFKA",
        "INFLUXDB",
    ]
    files = [
        "OPENAPI",
        "ASYNCAPI",
        "OPC UA NODES",
        "MODBUS MAP",
        "KAFKA TOPICS",
        "INFLUX LINES",
        "CAPABILITIES",
        "PROTOCOLS",
    ]
    for i, n in enumerate(live):
        f.box(124 + 27 * (i % 2), 13 + 9.4 * (i // 2), 25, [n], first="lbl-s")
    for i, n in enumerate(files):
        f.box(124 + 27 * (i % 2), 69 + 9.4 * (i // 2), 25, [n], first="lbl-s")
    f.add('<line class="w" x1="110" y1="45" x2="114" y2="45"/>')
    f.add('<line class="w" x1="114" y1="32" x2="114" y2="85"/>')
    f.add('<circle class="dot" cx="114" cy="45" r="0.6"/>')
    f.arrow([(114, 32), (122, 32)])
    f.arrow([(114, 85), (122, 85)])
    f.text(112.6, 30.6, "SERVES", "lbl-s", "end")
    f.text(112.6, 81, "EXPORTS", "lbl-s", "end")
    f.write()


def validation_flow():
    f = Fig("validation-flow", 180, 120)
    f.title("DKOI VALIDATE")
    C = 60
    proc(f, C, 8, 50, "VALIDATE TARGET", term=True)
    f.arrow([(C, 17), (C, 22)])
    decision(f, C, 22, 22, "A FILE?")
    f.arrow([(C + 22, 29), (128, 29), (128, 34)])
    f.text(C + 23.4, 27.7, "YES", "lbl-s")
    decision(f, 128, 34, 24, "SCHEMA KEY?")
    f.arrow([(152, 41), (164, 41), (164, 56)])
    f.text(153.4, 39.7, "SCENARIO", "lbl-s")
    proc(f, 164, 56, 28, "PARSE SCENARIO")
    f.arrow([(128, 48), (128, 56)])
    f.text(129.4, 53.4, "DEVICE", "lbl-s")
    proc(f, 128, 56, 36, "PARSE ONE DEVICE")
    f.arrow([(104, 41), (96, 41), (96, 72), (C + 25, 72)])
    f.text(97.4, 47, "PROJECT", "lbl-s")
    f.arrow([(C, 36), (C, 42)])
    f.text(C + 1.4, 40.4, "NO", "lbl-s")
    decision(f, C, 42, 24, "PROJECT FILE?")
    f.arrow([(C, 56), (C, 68)])
    f.text(C + 1.4, 62.4, "YES", "lbl-s")
    proc(f, C, 68, 50, "LOAD PROJECT, ITS FOLDERS")
    f.arrow([(C - 24, 49), (14, 49), (14, 86), (C - 25, 86)])
    f.text(C - 25.4, 47.7, "NO", "lbl-s", "end")
    proc(f, C, 82, 50, "PARSE EACH *.YAML DEVICE")
    f.arrow([(C, 77), (C, 82)])
    f.arrow([(C, 91), (C, 96)])
    proc(f, C, 96, 64, "CHECK GENERATORS, CONTROLS, ALARMS")
    f.arrow([(128, 65), (128, 100.5), (C + 32, 100.5)])
    f.arrow([(164, 65), (164, 100.5), (128, 100.5)])
    f.arrow([(C, 105), (C, 110)])
    proc(f, C, 110, 64, "PRINT ISSUES; EXIT 1 IF ANY, ELSE 0", term=True)
    f.write()


def scenario_timeline():
    f = Fig("scenario-timeline", 180, 66)
    f.title("AN EXAMPLE SCENARIO")
    x0, sc = 40, 4.4

    def X(t):
        return x0 + sc * t

    f.text(2, 13, "SCENARIO CLOCK, S", "lbl-s")
    f.add(f'<line class="w" x1="{X(0):g}" y1="15" x2="{X(30):g}" y2="15"/>')
    for t in range(0, 31, 5):
        f.add(f'<line class="t" x1="{X(t):g}" y1="15" x2="{X(t):g}" y2="13.4"/>')
        f.text(X(t), 12, str(t), "lbl-s", "middle")
    lanes = [("SET", 22), ("RAMP", 30), ("SPIKE", 38), ("DROPOUT", 46), ("ASSERT", 54)]
    for name, y in lanes:
        f.text(2, y + 2.4, name, "lbl-s")
    f.add(f'<circle class="dot" cx="{X(0):g}" cy="23.5" r="1"/>')
    f.text(X(0) + 2, 24.5, "RUNNING = TRUE", "lbl-s")
    f.add(f'<rect class="of" x="{X(5):g}" y="29" width="{X(25) - X(5):g}" height="3"/>')
    f.add(f'<line class="t" x1="{X(5):g}" y1="32" x2="{X(25):g}" y2="29"/>')
    f.text(X(25) + 1.4, 32, "TARGET TO 9.5", "lbl-s")
    f.add(f'<rect class="solid" x="{X(12):g}" y="37" width="{X(15) - X(12):g}" height="3"/>')
    f.text(X(15) + 1.4, 40, "RUNNING = FALSE FOR 3 S", "lbl-s")
    f.add(f'<rect class="hatch" x="{X(18):g}" y="45" width="{X(22) - X(18):g}" height="3"/>')
    f.text(X(18) - 1.4, 48, "DEVICE SKIPS TICKS", "lbl-s", "end")
    f.add(f'<line class="ev" x1="{X(25):g}" y1="17" x2="{X(25):g}" y2="52"/>')
    f.add(f'<path class="solid" d="M{X(25):g},53 L{X(25) + 1.2:g},55.4 L{X(25):g},57.8 L{X(25) - 1.2:g},55.4 Z"/>')
    f.text(X(25) + 2, 56.4, "CHECK TARGET = 9.5", "lbl-s")
    f.text(2, 64, "BAR: EFFECT ACTIVE. HATCH: DEVICE PAUSED. DOT, DIAMOND: ONE INSTANT", "lbl-s")
    f.write()


def wc(s, size=LBLS):
    """Width in mm of s set in Letter Gothic Code, the face for code in figures."""
    from fontTools.ttLib import TTFont

    font = TTFont(SK / "assets/variants/apollo/fonts/LetterGothicCode-R.ttf")
    cmap, hmtx, upm = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
    return sum(hmtx[cmap[ord(ch)]][0] for ch in s) / upm * size


def message(f, a, b, y, action, code):
    """One sequence message: the action above the arrow, the topic in code below it."""
    span = abs(b - a) - 1.2
    if w(action) > span or wc(code) > span:
        raise SystemExit(f"{f.name}: message label too wide: {action} / {code}")
    f.arrow([(a, y), (b, y)], action)
    f.text((a + b) / 2, y + 3.3, code, "lbl-s code", "middle")


def usecase_mqtt():
    f = Fig("usecase-mqtt", 180, 76)
    f.title("TEST AN MQTT CONSUMER")
    D, B, S = 24, 90, 156
    for x, lines in (
        (D, ["DKOI", "SERVES THE PUMP"]),
        (B, ["MQTT BROKER", "SUCH AS MOSQUITTO"]),
        (S, ["YOUR INGEST SERVICE", "THE CODE UNDER TEST"]),
    ):
        h = f.box(x - 21, 8, 42, lines)
        f.add(f'<line class="hid" x1="{x:g}" y1="{8 + h:g}" x2="{x:g}" y2="74"/>')
    message(f, D, B, 30, "PUBLISH TELEMETRY, EACH SECOND", "dkoi/pump_01/telemetry")
    message(f, B, S, 40, "DELIVER TO THE SUBSCRIBER", "dkoi/+/telemetry")
    message(f, S, B, 50, "PUBLISH A CONTROL WRITE", "dkoi/pump_01/controls/set_pressure/set")
    message(f, B, D, 60, "DELIVER TO THE SUBSCRIBER", "dkoi/+/controls/+/set")
    f.add(f'<rect class="of" x="{D - 1.4:g}" y="64" width="2.8" height="9"/>')
    for i, s in enumerate(["MOVES THE TARGET TO THE", "NEW VALUE AT 0.2 BAR/S"]):
        f.text(D + 3, 67.6 + 3.6 * i, s, "lbl-s")
    f.write()


def usecase_scenario():
    f = Fig("usecase-scenario", 180, 76)
    f.title("PUMP TARGET PRESSURE, OVERPRESSURE SCENARIO")
    x0, x1, base, top = 22, 172, 64, 14

    def X(t):
        return x0 + (x1 - x0) * t / 30

    def Y(v):
        return base - (base - top) * (v - 4) / 6

    f.text(2, 10, "TARGET, BAR", "lbl-s")
    for v in (6, 8, 10):
        f.add(f'<line class="grid" x1="{x0:g}" y1="{Y(v):g}" x2="{x1:g}" y2="{Y(v):g}"/>')
    for v in (4, 6, 8, 10):
        f.text(x0 - 1.4, Y(v) + 1, str(v), "lbl-s", "end")
    f.add(f'<polyline class="w" points="{x0:g},{top - 2:g} {x0:g},{base:g} {x1:g},{base:g}"/>')
    for t in range(0, 31, 5):
        f.add(f'<line class="t" x1="{X(t):g}" y1="{base:g}" x2="{X(t):g}" y2="{base + 1.6:g}"/>')
        f.text(X(t), base + 4.6, str(t), "lbl-s", "middle")
    f.text(x1, base + 9.4, "SCENARIO CLOCK, S", "lbl-s", "end")
    pts = [(0, 4.5), (5, 4.5), (25, 9.5), (30, 9.5)]
    f.add('<polyline class="o" points="' + " ".join(f"{X(t):g},{Y(v):g}" for t, v in pts) + '"/>')
    f.add(f'<line class="ev" x1="{X(5):g}" y1="{Y(4.5):g}" x2="{X(5):g}" y2="{base:g}"/>')
    f.add(f'<circle class="dot" cx="{X(5):g}" cy="{Y(4.5):g}" r="0.8"/>')
    f.text(X(5) - 1.4, Y(4.5) - 2, "RAMP STARTS", "lbl-s", "end")
    a, b = X(25), Y(9.5)
    f.add(f'<line class="ev" x1="{a:g}" y1="{b:g}" x2="{a:g}" y2="{base:g}"/>')
    f.add(f'<path class="solid" d="M{a:g},{b - 1.6:g} L{a + 1.2:g},{b:g} L{a:g},{b + 1.6:g} L{a - 1.2:g},{b:g} Z"/>')
    f.text(a + 2, b + 5, "ASSERT TARGET = 9.5", "lbl-s")
    f.write()


# The values come from signal-gallery/traces.json (signal_traces.py, seed 42).
SIGNALS = [
    (
        "NOMINAL SUPPLY VOLTAGE",
        "constant",
        "nominal_voltage",
        "THE VALUE DOES NOT CHANGE",
        "VALUE 230",
        False,
        0,
        250,
        [(0, "0"), (230, "230")],
        "V",
        [],
    ),
    (
        "PZEM-004T ENERGY REGISTER",
        "counter",
        "energy_register",
        "INCREASES BY THE SAME STEP EACH SECOND",
        "START 0, STEP 0.5 PER S",
        False,
        0,
        30,
        [(0, "0"), (15, "15"), (30, "30")],
        "WH",
        [],
    ),
    (
        "TANK LEVEL, HC-SR04 SENSOR",
        "random_walk",
        "tank_level",
        "CHANGES AT RANDOM, IN A RANGE",
        "MIN 0, MAX 100, STEP 12 PER S",
        False,
        0,
        100,
        [(0, "0"), (50, "50"), (100, "100")],
        "%",
        [],
    ),
    (
        "DS18B20 ROOM TEMPERATURE",
        "target_walk",
        "room_temperature",
        "MOVES TO THE SETPOINT AT A SET SPEED",
        "MIN 10, MAX 30, SPEED 0.2 PER S",
        False,
        17,
        23,
        [(18, "18"), (22, "22")],
        "DEG C",
        [("event", 10, "SETPOINT 22 AT 10 S")],
    ),
    (
        "MAINS VOLTAGE, SLOW TIME SCALE",
        "sine_wave",
        "mains_voltage",
        "INCREASES AND DECREASES AS A SMOOTH WAVE",
        "AMPLITUDE 325, FREQUENCY 0.05 HZ",
        False,
        -325,
        325,
        [(-325, "-325"), (0, "0"), (325, "325")],
        "V",
        [],
    ),
    (
        "STM32 TIMER COUNTER",
        "sawtooth",
        "timer_count",
        "INCREASES AT A CONSTANT RATE, THEN STARTS AGAIN",
        "MIN 0, MAX 1000, PERIOD 20 S",
        False,
        0,
        1000,
        [(0, "0"), (1000, "1000")],
        "COUNT",
        [],
    ),
    (
        "ARDUINO PWM PIN, SLOW TIME SCALE",
        "square_wave",
        "pwm_output",
        "HIGH FOR ONE QUARTER OF EACH PERIOD",
        "LOW 0, HIGH 1, PERIOD 20 S, DUTY CYCLE 0.25",
        True,
        0,
        1,
        [(0, "0"), (1, "1")],
        "",
        [],
    ),
    (
        "ESP32 ADC READING",
        "noise",
        "adc_reading",
        "A NEW RANDOM VALUE ON EACH TICK",
        "MEAN 2048, STDDEV 6",
        False,
        2032,
        2064,
        [(2036, "2036"), (2048, "2048"), (2060, "2060")],
        "COUNT",
        [],
    ),
    (
        "PIR MOTION SENSOR OUTPUT",
        "boolean_flap",
        "motion",
        "CHANGES BETWEEN TRUE AND FALSE AT RANDOM",
        "PROBABILITY 0.1 PER S",
        True,
        0,
        1,
        [(0, "FALSE"), (1, "TRUE")],
        "",
        [],
    ),
    (
        "SUPPLY SURGE",
        "spike",
        "supply_surge",
        "SHORT HIGH PULSES AT RANDOM TIMES",
        "BASE 230, SPIKE 800, PROBABILITY 0.05 PER S, DURATION 2 S",
        True,
        230,
        800,
        [(230, "230"), (800, "800")],
        "V",
        [],
    ),
    (
        "ESP32 WI-FI SIGNAL STRENGTH",
        "dropout",
        "link_rssi",
        "GOES TO A LOW VALUE FOR SHORT PERIODS",
        "NORMAL -60, VALUE -100, PROBABILITY 0.05 PER S, DURATION 4 S",
        True,
        -100,
        -60,
        [(-100, "-100"), (-60, "-60")],
        "DBM",
        [],
    ),
    (
        "DS3231 TIMER, HEATER SETPOINT",
        "schedule",
        "zone_setpoint",
        "A NEW VALUE AT EACH SET TIME",
        "AT 0 S 16, AT 15 S 21, AT 45 S 16",
        True,
        15,
        22,
        [(16, "16"), (21, "21")],
        "DEG C",
        [],
    ),
    (
        "PACKML MACHINE STATE",
        "state_machine",
        "machine_state",
        "CHANGES STATE AT RANDOM",
        "IDLE TO EXECUTE 0.15, EXECUTE TO IDLE 0.08, EXECUTE TO ABORTED 0.04",
        True,
        0,
        2,
        [(0, "IDLE"), (1, "EXECUTE"), (2, "ABORTED")],
        "",
        [],
    ),
    (
        "INSTANTANEOUS POWER",
        "formula",
        "power",
        "CALCULATED FROM OTHER FIELDS ON EACH TICK",
        "MAINS VOLTAGE X LOAD CURRENT",
        False,
        0,
        455,
        [(0, "0"), (455, "455")],
        "W",
        [],
    ),
    (
        "ARDUINO SD CARD LOG",
        "replay_csv",
        "historian_flow",
        "READS ONE CSV ROW ON EACH TICK, THEN STOPS",
        "FILE FLOW.CSV, FIELD FLOW, LOOP FALSE",
        False,
        12,
        17,
        [(12, "12"), (16, "16")],
        "L/MIN",
        [("event", 19, "LAST ROW, VALUE STAYS")],
    ),
    (
        "DKOI FILE RECORDING",
        "replay_jsonl",
        "recorded_temperature",
        "READS ONE JSON LINE ON EACH TICK, THEN STOPS",
        "FILE RECORDING.JSONL, LOOP FALSE",
        False,
        22,
        27,
        [(22, "22"), (26, "26")],
        "DEG C",
        [("event", 35, "LAST LINE, VALUE STAYS")],
    ),
]
STATES = {"IDLE": 0, "EXECUTE": 1, "ABORTED": 2}


def signal_sheet(name, title, panels):
    import json

    values = json.loads((Path(__file__).parent / "signal-gallery/traces.json").read_text())["values"]
    TW, PH, TOP = 62, 40, 11
    f = Fig(name, 183, TOP + len(panels) * PH - 6)
    f.title(title)

    def wrap(s, width, sep=" "):
        """Split s into lines no wider than width, only at sep."""
        out = []
        for part in s.split(sep):
            if out and w(out[-1] + sep + part) <= width:
                out[-1] += sep + part
            else:
                if out:
                    out[-1] += sep.rstrip()
                out.append(part)
        return out

    for i, (head, gen, field, plain, sets, step, lo, hi, ticks, unit, notes) in enumerate(panels):
        x0, y0 = 1.5, TOP + i * PH
        if i:
            f.add(f'<line class="grid" x1="{x0:g}" y1="{y0 - 5:g}" x2="{f.W - 1.5:g}" y2="{y0 - 5:g}"/>')
        if w(head, LBL) > TW:
            raise SystemExit(f"{name}: '{head}' is {w(head, LBL):.1f} mm, text column is {TW} mm")
        lines = wrap(plain, TW) + [""] + wrap("SETTINGS: " + sets, TW, ", ")
        f.text(x0, y0 + 3, head, "lbl")
        f.text(x0, y0 + 7.4, gen, "lbl-s code")
        for j, s in enumerate(lines):
            f.text(x0, y0 + 12.4 + 3.6 * j, s)
        if 12.4 + 3.6 * len(lines) > PH - 6:
            raise SystemExit(f"{name}: text for '{head}' is too long for its row")
        x0 += TW + 6
        PW = f.W - 1.5 - x0
        lm = max(w(t) for p in panels for _, t in p[8]) + 2
        ax, xr, pt, pb = x0 + lm, x0 + PW - 1, y0 + 5, y0 + 27
        pad = 0.08 * (hi - lo)

        def X(t):
            return ax + (xr - ax) * t / 60

        def Y(v):
            return pb - (v - lo + pad) / (hi - lo + 2 * pad) * (pb - pt)

        if unit:
            f.text(ax, pt - 1.6, unit, "lbl-s", "middle")
        for v, s in ticks:
            f.add(f'<line class="grid" x1="{ax:g}" y1="{Y(v):.2f}" x2="{xr:g}" y2="{Y(v):.2f}"/>')
            f.text(ax - 1.2, Y(v) + 1, s, "lbl-s", "end")
        f.add(f'<polyline class="t" points="{ax:g},{pt:g} {ax:g},{pb:g} {xr:g},{pb:g}"/>')
        for t in range(0, 61, 10):
            f.add(f'<line class="t" x1="{X(t):.2f}" y1="{pb:g}" x2="{X(t):.2f}" y2="{pb + 1:g}"/>')
            f.text(X(t), pb + 3.6, f"{t} S" if t == 60 else str(t), "lbl-s", "middle")
        data = [STATES[v] if isinstance(v, str) else float(v) for v in values[field]]
        pts = []
        for t, v in enumerate(data):
            if step and t:
                pts.append((X(t), Y(data[t - 1])))
            pts.append((X(t), Y(v)))
        f.add('<polyline class="o" points="' + " ".join(f"{a:.2f},{b:.2f}" for a, b in pts) + '"/>')
        for _, t, s in notes:
            f.add(f'<line class="ev" x1="{X(t):.2f}" y1="{pt:g}" x2="{X(t):.2f}" y2="{pb:g}"/>')
            f.text(X(t) + 1, pt + 2.4, s)
    f.write()


def signals_1():
    signal_sheet("signal-generators-1", "FIXED, RISING AND REPEATING SIGNALS, 60 TICKS OF 1 S", SIGNALS[:8])


def signals_2():
    signal_sheet("signal-generators-2", "RANDOM, TIMED, CALCULATED AND RECORDED SIGNALS, 60 TICKS OF 1 S", SIGNALS[8:])


def wrap(s, width, size=LBLS):
    """Split s into lines no wider than width, at spaces."""
    out = []
    for word in s.split(" "):
        if out and w(out[-1] + " " + word, size) <= width:
            out[-1] += " " + word
        else:
            out.append(word)
    return out


def named_box(f, x, y, bw, name, *subs, h=None):
    """Box with a name in lbl, then sub lines; a sub line in backticks is set in code font."""
    h = h or 5.2 + 3.8 * len(subs)
    rows = [(name, LBL, "lbl")] + [(t.strip("`"), None, "lbl-s code" if t.startswith("`") else "lbl-s") for t in subs]
    for t, size, cls in rows:
        width = wc(t) if "code" in cls else w(t, size or LBLS)
        if width > bw - 3:
            raise SystemExit(f"{f.name}: '{t}' does not fit box {bw}")
    f.add(f'<rect class="box" x="{x:g}" y="{y:g}" width="{bw:g}" height="{h:g}"/>')
    y0 = y + h / 2 - 3.8 * len(subs) / 2 + 1.1
    for i, (t, _, cls) in enumerate(rows):
        f.text(x + bw / 2, y0 + 3.8 * i, t, cls, "middle")
    return h


def device_anatomy():
    f = Fig("device-anatomy", 183, 72)
    f.title("HOW THE PARTS OF THE PUMP SCHEMA CONNECT")
    f.text(2, 12, "CONTROL", "lbl-s")
    f.text(62, 12, "TELEMETRY FIELDS", "lbl-s")
    f.text(144, 12, "ALARM", "lbl-s")
    named_box(f, 2, 16, 38, "SET_PRESSURE", "YOU WRITE 0 TO 10 BAR", h=15)
    named_box(f, 62, 16, 40, "PRESSURE", "MOVES TO A TARGET", "`target_walk")
    named_box(f, 62, 34, 40, "VIBRATION", "A SMOOTH WAVE", "`sine_wave")
    named_box(f, 62, 52, 40, "RUNNING", "TRUE OR FALSE AT RANDOM", "`boolean_flap")
    named_box(f, 120, 34, 36, "MOTOR_LOAD", "CALCULATED FROM", "ITS INPUTS", "`formula", h=33)
    named_box(f, 144, 16, 37, "HIGH_PRESSURE", "ON WHEN PRESSURE > 9", h=15)
    f.arrow([(40, 23.5), (62, 23.5)], "SETS TARGET")
    f.arrow([(102, 23.5), (144, 23.5)], "CHECKED EACH TICK")
    f.arrow([(102, 41.5), (120, 41.5)], "INPUT")
    f.arrow([(102, 59.5), (120, 59.5)], "INPUT")
    f.write()


def contract_drift():
    f = Fig("contract-drift", 183, 66)
    f.title("ONE RENAMED FIELD, SEVEN CONTRACTS CHECKED")
    rows = [
        ("FAIL", "asyncapi.json"),
        ("PASS", "capabilities.json"),
        ("FAIL", "kafka-topics.json"),
        ("FAIL", "modbus.csv"),
        ("FAIL", "opcua-nodes.json"),
        ("PASS", "openapi.json"),
        ("FAIL", "protocols.json"),
    ]
    named_box(f, 2, 24, 41, "YOU RENAME A FIELD", "`pressure to pressure_bar", h=15)
    f.arrow([(43, 31.7), (68, 31.7)], "CI RUNS")
    f.text(55.5, 35, "snapshot check", "lbl-s code", "middle")
    f.text(70, 12, "STATUS", "lbl-s")
    f.text(86, 12, "CONTRACT FILE", "lbl-s")
    for i, (st, name) in enumerate(rows):
        y = 18 + 6 * i
        f.add(f'<line class="grid" x1="70" y1="{y - 4.2:g}" x2="126" y2="{y - 4.2:g}"/>')
        f.text(70, y, st, "lbl" if st == "FAIL" else "lbl-s")
        f.text(86, y, name, "lbl-s code")
    f.add('<line class="grid" x1="70" y1="55.8" x2="126" y2="55.8"/>')
    f.text(70, 61, "FAIL: THE FILE CHANGED. PASS: THE FILE IS THE SAME.")
    f.arrow([(126, 31.7), (144, 31.7)])
    named_box(f, 144, 24, 37, "THE CI JOB FAILS", "EXIT STATUS 1", "5 OF 7 CHANGED", h=15)
    f.write()


def ci_chain():
    f = Fig("ci-chain", 183, 76)
    f.title("WHERE EACH CONTRACT COMMAND RUNS")
    f.text(2, 12, "IN CI, ON EACH PULL REQUEST", "lbl")
    steps = [
        ("dkoi validate", "EACH SCHEMA PARSES AND EVERY REFERENCE IN IT IS CORRECT", "A SCHEMA HAS AN ISSUE"),
        ("dkoi test-adapters", "ALL CONTRACTS NAME THE SAME DEVICES, FIELDS AND CONTROLS", "TWO CONTRACTS DISAGREE"),
        ("dkoi snapshot check", "THE CONTRACTS MATCH THE COMMITTED SNAPSHOT", "A CONTRACT CHANGED"),
    ]
    BW, GAP, Y = 52, 10.5, 16
    for i, (cmd, checks, fails) in enumerate(steps):
        x = 2 + i * (BW + GAP)
        lines = wrap("CHECKS THAT " + checks, BW - 4)
        f.add(f'<rect class="box" x="{x:g}" y="{Y:g}" width="{BW:g}" height="26"/>')
        f.text(x + 2, Y + 5, cmd, "lbl-s code")
        f.add(f'<line class="grid" x1="{x:g}" y1="{Y + 7.4:g}" x2="{x + BW:g}" y2="{Y + 7.4:g}"/>')
        for j, line in enumerate(lines):
            f.text(x + 2, Y + 11.8 + 3.6 * j, line)
        f.text(x + 2, Y + 22.6, "EXIT 1: " + fails, "lbl-s")
        if w("EXIT 1: " + fails) > BW - 4 or len(lines) > 2:
            raise SystemExit(f"ci-chain: text of {cmd} does not fit")
        if i:
            f.arrow([(x - GAP, Y + 13), (x, Y + 13)])
    f.text(2, 52, "ON YOUR MACHINE, WHEN YOU ACCEPT A CONTRACT CHANGE", "lbl")
    sx = 2 + 2 * (BW + GAP)
    f.add(f'<rect class="box" x="{sx:g}" y="56" width="{BW:g}" height="18"/>')
    f.text(sx + 2, 61, "dkoi snapshot", "lbl-s code")
    f.add(f'<line class="grid" x1="{sx:g}" y1="63.4" x2="{sx + BW:g}" y2="63.4"/>')
    for j, line in enumerate(wrap("WRITES THE CONTRACTS AS FILES. COMMIT THEM.", BW - 4)):
        f.text(sx + 2, 67.8 + 3.6 * j, line)
    f.arrow([(sx + BW / 2, 56), (sx + BW / 2, Y + 26)], "COMMITTED FILES")
    f.write()


PROFILES = [  # src/dkoi/core/profiles.py PROFILE_DEFAULTS
    ("PERSONAL, DEFAULT", "1100000", "", "TEXT"),
    ("DEMO", "1100110", "", "PRETTY"),
    ("QA", "1100110", "MANUAL, SEEDED", "JSON"),
    ("INDUSTRIAL", "1110111", "", "JSON"),
    ("LOAD-TEST", "1000110", "MANUAL", "JSON"),
    ("REPLAY", "1101110", "MANUAL", "JSON"),
    ("EDGE", "1110110", "", "JSON"),
]


def profile_matrix():
    f = Fig("profile-matrix", 183, 82)
    f.title("WHAT EACH PROFILE TURNS ON")
    cols = ["REST", "WEB-|SOCKET", "MQTT", "JSONL|FILE", "METRICS", "ASYNC-|API", "OPC UA,|MODBUS"]
    X0, CW, CLK, LOG = 36, 13.5, 132, 166
    for i, c in enumerate(cols):
        for j, part in enumerate(c.split("|")):
            if w(part) > CW - 1:
                raise SystemExit(f"profile-matrix: '{part}' too wide")
            f.text(X0 + CW * (i + 0.5), 12 + 3.4 * j, part, "lbl-s", "middle")
    f.text(CLK, 15.4, "CLOCK", "lbl-s")
    f.text(LOG, 15.4, "LOGS", "lbl-s")
    for r, (name, on, clock, logs) in enumerate(PROFILES):
        y = 23 + 7 * r
        f.add(f'<line class="grid" x1="2" y1="{y - 4.6:g}" x2="181" y2="{y - 4.6:g}"/>')
        f.text(2, y, name, "lbl")
        for i, bit in enumerate(on):
            cx = X0 + CW * (i + 0.5)
            if bit == "1":
                f.add(f'<circle class="dot" cx="{cx:g}" cy="{y - 1:g}" r="1.3"/>')
            else:
                f.add(f'<line class="grid" x1="{cx - 1.2:g}" y1="{y - 1:g}" x2="{cx + 1.2:g}" y2="{y - 1:g}"/>')
        f.text(CLK, y, clock or "REAL TIME")
        f.text(LOG, y, logs)
    f.add('<line class="grid" x1="2" y1="67.4" x2="181" y2="67.4"/>')
    f.add('<circle class="dot" cx="3.3" cy="72.6" r="1.3"/>')
    f.text(6, 73.6, "ON")
    f.add('<line class="grid" x1="14" y1="72.6" x2="16.4" y2="72.6"/>')
    f.text(18.4, 73.6, "OFF")
    f.text(2, 79, "EVERY PROFILE ALSO EXPORTS OPENAPI. OPC UA AND MODBUS START LIVE SERVERS.")
    f.write()


PARTS = [
    ("schema:", "IDENTITY", "WHAT THE DEVICE IS, AND HOW OFTEN IT UPDATES"),
    ("metadata:", "METADATA", "EXTRA FACTS THE API RETURNS. FAKER: MAKES A FAKE VALUE AT LOAD"),
    ("tags:", "TAGS", "LABELS FOR THE DEVICE"),
    ("telemetry:", "TELEMETRY", "THE VALUES DKOI SENDS. EACH FIELD NAMES A GENERATOR"),
    ("controls:", "CONTROLS", "VALUES A CLIENT CAN WRITE. THIS ONE SETS THE PRESSURE TARGET"),
    ("alarms:", "ALARMS", "CONDITIONS DKOI CHECKS ON EACH TICK"),
]


def device_dissection():
    """A short, valid device schema with one bracket for each of its six parts."""
    lines = (Path(__file__).parent / "schema-parts/pump.yaml").read_text(encoding="utf-8").rstrip("\n").split("\n")
    PITCH, TOP = 3.6, 12
    ys = [TOP + PITCH * (i + 1) for i in range(len(lines))]
    f = Fig("device-dissection", 183, ys[-1] + 4)
    f.title("THE SIX PARTS OF A DEVICE SCHEMA")
    sp = wc(" ")
    for line, y in zip(lines, ys):
        if line.strip():
            f.text(2 + sp * (len(line) - len(line.lstrip())), y, line.strip(), "lbl-s code")
    xb = 2 + max(wc(line) for line in lines) + 8
    starts = [next(i for i, line in enumerate(lines) if line.startswith(key)) for key, _, _ in PARTS]
    for n, (start, (_, name, desc)) in enumerate(zip(starts, PARTS)):
        end = (starts[n + 1] if n + 1 < len(starts) else len(lines)) - 1
        while not lines[end].strip():
            end -= 1
        top, bot = ys[start] - 2.4, ys[end] + 0.8
        f.add(f'<path class="w" d="M{xb - 1.6:g},{top:g} L{xb:g},{top:g} L{xb:g},{bot:g} L{xb - 1.6:g},{bot:g}"/>')
        if w(desc) > 181 - xb - 3:
            raise SystemExit(f"device-dissection: '{desc}' too wide")
        f.text(xb + 3, ys[start], name, "lbl")
        f.text(xb + 3, ys[start] + PITCH, desc)
    f.write()


def state(f, x, y, bw, text):
    """A state: a box with slightly rounded corners, 9 mm high, one label."""
    if w(text) > bw - 3:
        raise SystemExit(f"{f.name}: '{text}' {w(text):.1f} > box {bw}")
    f.add(f'<rect class="box" x="{x:g}" y="{y:g}" width="{bw:g}" height="9" rx="1.5"/>')
    f.text(x + bw / 2, y + 5.6, text, "lbl-s", "middle")


def start(f, x, y, to):
    """The start dot at (x, y), with an arrow to the point `to`."""
    f.add(f'<circle class="dot" cx="{x:g}" cy="{y:g}" r="1.2"/>')
    f.arrow([(x + 1.2, y), to])


def alarm_states():
    f = Fig("alarm-states", 183, 78)
    f.title("ONE LATCHED ALARM, FROM QUIET TO CLEARED")
    state(f, 8, 14, 40, "QUIET")
    state(f, 72, 14, 40, "ON DELAY RUNS")
    state(f, 136, 14, 45, "RAISED, NOT ACKED")
    state(f, 8, 50, 40, "WAITING FOR ACK")
    state(f, 72, 50, 40, "OFF DELAY RUNS")
    state(f, 136, 50, 45, "RAISED, ACKED")
    start(f, 2, 18.5, (8, 18.5))
    f.arrow([(48, 16.5), (72, 16.5)], "TOO HIGH")
    f.arrow([(72, 20.5), (48, 20.5)], None, "DROPS BACK")
    f.arrow([(112, 18.5), (136, 18.5)], "DELAY ENDS")
    f.arrow([(170, 23), (170, 50)], "YOU ACK")
    f.arrow([(142, 23), (142, 40), (100, 40), (100, 50)], "BACK IN RANGE", at=1)
    f.arrow([(136, 54.5), (112, 54.5)], "BACK IN RANGE")
    f.arrow([(80, 50), (80, 32), (32, 32), (32, 23)], "DELAY ENDS, ACKED", at=1)
    f.arrow([(72, 54.5), (48, 54.5)], "DELAY ENDS", "NOT ACKED")
    f.arrow([(16, 50), (16, 23)], "YOU ACK")
    f.text(2, 70, "BACK IN RANGE MEANS PAST THE DEADBAND. TOO HIGH AGAIN GOES BACK TO RAISED.")
    f.write()


def clock_states():
    f = Fig("clock-states", 183, 58)
    f.title("THE SIMULATION CLOCK")
    f.text(2, 13, "REALTIME CLOCK")
    state(f, 8, 16, 40, "RUNNING")
    state(f, 72, 16, 34, "PAUSED")
    start(f, 2, 20.5, (8, 20.5))
    f.arrow([(48, 18.5), (72, 18.5)], "YOU PAUSE")
    f.arrow([(72, 22.5), (48, 22.5)], None, "YOU RESUME")
    f.text(2, 37, "MANUAL CLOCK")
    state(f, 8, 40, 40, "WAITING FOR ADVANCE")
    state(f, 72, 40, 34, "TICKS RUN")
    start(f, 2, 44.5, (8, 44.5))
    f.arrow([(48, 42.5), (72, 42.5)], "YOU ADVANCE")
    f.arrow([(72, 46.5), (48, 46.5)], None, "TICKS DONE")
    f.text(118, 21.5, "NO TICK RUNS AFTER PAUSE ANSWERS.")
    f.text(118, 45.5, "TIME MOVES ONLY WHEN YOU ADVANCE.")
    f.write()


def scenario_states():
    f = Fig("scenario-states", 183, 62)
    f.title("ONE SCENARIO RUN")
    state(f, 8, 14, 36, "NO SCENARIO")
    state(f, 72, 14, 34, "RUNNING")
    state(f, 136, 14, 45, "CHECK PASSED")
    state(f, 136, 36, 45, "FAILED, TRACE READY")
    start(f, 2, 18.5, (8, 18.5))
    f.arrow([(44, 16.5), (72, 16.5)], "YOU START")
    f.arrow([(72, 20.5), (44, 20.5)], None, "YOU RESET")
    f.arrow([(106, 18.5), (136, 18.5)], "CHECK PASSES")
    f.arrow([(98, 23), (98, 40.5), (136, 40.5)], "CHECK FAILS", at=1)
    f.text(2, 54, "YOU CAN RESET FROM ANY STATE. EVERY DEVICE GOES BACK TO ITS VALUES FROM THE START.")
    f.text(2, 58.5, "WHILE RUNNING, EACH STEP RUNS WHEN THE CLOCK REACHES ITS TIME.")
    f.write()


def dropout_states():
    f = Fig("dropout-states", 183, 66)
    f.title("A DEVICE DURING A DROPOUT OR A FAULT")
    state(f, 8, 22, 34, "ANSWERING")
    state(f, 72, 8, 40, "LOST")
    state(f, 72, 36, 40, "FAULT ACTIVE")
    start(f, 2, 26.5, (8, 26.5))
    f.arrow([(25, 22), (25, 12.5), (72, 12.5)], "DROPOUT STARTS", at=1)
    f.arrow([(92, 17), (92, 26.5), (42, 26.5)], "DROPOUT ENDS", at=1)
    f.arrow([(25, 31), (25, 40.5), (72, 40.5)], "YOU START A FAULT", at=1)
    f.arrow([(92, 45), (92, 50), (16, 50), (16, 31)], "FAULT ENDS", at=1)
    f.text(2, 59, "LOST: REST ANSWERS 503, THE STREAMS SEND NOTHING, AND THE VALUES HOLD STILL.")
    f.text(2, 63.5, "A FAULT MAKES THE VALUES OR THE MESSAGES WRONG ON PURPOSE.")
    f.write()


def transport_states():
    f = Fig("transport-states", 183, 70)
    f.title("ONE MQTT CONNECTION UNDER dkoi serve")
    state(f, 8, 14, 36, "CONNECTING")
    state(f, 72, 14, 36, "CONNECTED")
    state(f, 40, 40, 44, "WAITING TO RETRY")
    state(f, 140, 14, 41, "STOPPED")
    start(f, 2, 18.5, (8, 18.5))
    f.arrow([(44, 18.5), (72, 18.5)], "CONNECT WORKS")
    f.arrow([(108, 18.5), (140, 18.5)], "YOU STOP SERVE")
    f.arrow([(26, 23), (26, 44.5), (40, 44.5)], "CONNECT FAILS", at=0)
    f.arrow([(90, 23), (90, 44.5), (84, 44.5)], "CONNECTION LOST", at=0)
    f.arrow([(62, 49), (62, 55), (12, 55), (12, 23)], "WAIT ENDS", at=1)
    f.text(2, 63, "WHILE WAITING, /health SAYS DEGRADED. EACH FAILED TRY WAITS LONGER.")
    f.text(2, 67.5, "YOU CAN STOP SERVE FROM ANY STATE.")
    f.write()


def sparkplug_states():
    f = Fig("sparkplug-states", 183, 66)
    f.title("THE SPARKPLUG B EDGE NODE")
    state(f, 8, 18, 36, "CONNECTING")
    state(f, 72, 18, 40, "SENDING BIRTHS")
    state(f, 140, 18, 41, "ONLINE")
    state(f, 72, 44, 40, "WAITING TO RETRY")
    start(f, 2, 22.5, (8, 22.5))
    f.arrow([(44, 22.5), (72, 22.5)], "CONNECTED")
    f.arrow([(112, 22.5), (140, 22.5)], "BIRTHS SENT")
    f.arrow([(160, 18), (160, 11), (92, 11), (92, 18)], "HOST ASKS FOR REBIRTH", at=1)
    f.arrow([(160, 27), (160, 48.5), (112, 48.5)], "CONNECTION LOST", at=1)
    f.arrow([(36, 27), (36, 46.5), (72, 46.5)], "CONNECT FAILS", at=1)
    f.arrow([(72, 50.5), (26, 50.5), (26, 27)], None, "WAIT ENDS", at=0)
    f.text(2, 62, "ONLINE: DATA GOES OUT WHEN A VALUE CHANGES. A DEVICE IN A DROPOUT GETS A DEATH, THEN A NEW BIRTH.")
    f.write()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in sys.argv[3:] or [
        "system_context",
        "containers",
        "tick_loop",
        "deterministic_run",
        "contract_fanout",
        "validation_flow",
        "scenario_timeline",
    ]:
        globals()[fn]()
