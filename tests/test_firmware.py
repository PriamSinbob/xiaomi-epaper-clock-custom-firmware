#!/usr/bin/env python3
"""Runs Xiaomi's program and the changed one side by side in the emulator and reads the simulated glass (pip install unicorn).

  test_firmware.py STOCK.img        about half a minute on four cores
"""
import random, struct, sys, time, zlib
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent / "firmware")]
import build, glass
from clock import *

STOCK = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else None
LEFT = ["^^o", "tUE", "UUE", "thU", "Fri", "5At", "5Un"]; MIDDLE = ["^o", "tU", "UE", "th", "Fr", "5A", "5U"]           # Monday first; S looks like 5
DATE_FIELDS = "left", "middle", "small"
stamp = lambda *a: int(datetime(*a, tzinfo=timezone.utc).timestamp())
local = lambda s: datetime.fromtimestamp(s, timezone.utc)


def programs():
    return [STOCK[64:]] + [build.build(STOCK, layout)[0][64:] for layout in range(3)]

def expected(t, layout):
    """The three fields for a local time"""
    w = t.weekday()
    if layout == 0: return dict(left=" " + LEFT[w], middle=f"{t.day:2}", small=" ")
    if layout == 1: return dict(left=f"{t.month:2}{t.day:2}", middle=MIDDLE[w], small=" ")
    return dict(left=f"  {t.day:2}", middle=f"{t.month:2}", small=str(w + 1))

def check(clock, frame, t, layout, what=""):
    text, symbols = glass.read(clock.kind, frame); want = expected(t, layout) | {"time": f"{t:%H:%M}"}
    got = {k: text[k] for k in want}
    assert got == want and "percent" not in symbols, f"{glass.KINDS[clock.kind][0]}, layout {layout}, {t} {what}: {got}, not {want}"


def test_calendar(layout):
    """Every day from 2018 to 2060: date, weekday, and that nothing else on the clock face differs from the original"""
    p = programs(); old, new = Clock(p[0], 0), Clock(p[1 + layout], 0); shapes = {}; days = 0
    font = lambda c: c.peek(FONTS[1], 18)
    mask = {sum(0x80 >> "abcdefg".index(s) for s in k): v for k, v in glass.SHAPES.items()}
    t = datetime(2018, 1, 2, tzinfo=timezone.utc)
    while t.year < 2060:
        s = int(t.timestamp()) + (days * 7919) % 86400                    # another time of the day every day
        for c in old, new: c.set_time(s)
        a, b = old.face(), new.face(); f = font(new); cell = lambda i: mask[f[b[i]]] if b[i] < 18 else " "
        got = dict(left=("1" if b[5] == 1 else " ") + "".join(map(cell, (6, 7, 8))), middle=cell(9) + cell(10), small=cell(4))
        assert got == expected(t, layout), f"{t}: {got}"
        assert b[25] != 1 and all(a[i] == b[i] for i in range(30) if i not in (4, 5, 6, 7, 8, 9, 10, 25)), f"{t}: {a.hex()} {b.hex()}"
        t += timedelta(1); days += 1
    return f"{days} days"

def test_midnights(kind, layout):
    """The one-second task over midnight, on the pins of each display: every picture right, in every minute"""
    p = programs()[1 + layout]; n = 0
    for zone, start in ((0, stamp(2026, 12, 31, 23, 58, 40)), (60, stamp(2027, 2, 28, 22, 58, 40)), (-300, stamp(2028, 2, 29, 4, 58, 40)), (840, stamp(2027, 10, 9, 9, 58, 40)), (-720, stamp(2027, 6, 1, 11, 58, 40))):
        c = Clock(p, kind, zone); c.set_time(start); c.start()
        c.run(37)                                                          # 23:59:17
        for minute in range(3):
            check(c, c.pictures[-1][1], local(start + round(c.now) + zone * 60), layout, f"zone {zone}"); n += 1; c.run(60)
    return f"{n} pictures"

def test_day(kind):
    """Three hours over midnight with new values every now and then, full refreshes included: no picture ever shows a wrong date"""
    c = Clock(programs()[1], kind); start = stamp(2027, 3, 31, 21, 28, 30); c.set_time(start); c.start(); r = random.Random(kind); seen = negatives = 0
    for m in range(170):
        if r.random() < .3: c.call(0x07FCAFD4, r.randrange(-500, 4000), r.randrange(20, 90))
        c.run(60)
        for when, frame in c.pictures[seen:]:
            if kind in (0, 2, 3) and 127 in frame: frame = set(range(136)) - set(frame); negatives += 1        # a full refresh of these begins with the negative
            text, _ = glass.read(kind, frame); got = {k: text[k] for k in DATE_FIELDS}; t = local(start + int(when))
            assert got in (expected(t, 0), expected(t - timedelta(seconds=12), 0)), f"{t} {text}"                # a refresh begun before midnight may end after it
        seen = len(c.pictures)
        t = local(start + round(c.now)); check(c, c.pictures[-1][1], t, 0)
    return f"{seen} pictures" + f", {negatives} of them negative" * bool(negatives)

def test_same_otherwise(kind):
    """Temperature, units, battery, Bluetooth symbol, face, colon: the same lines as the original"""
    p = programs(); r = random.Random(kind); n = 0; pairs = [(Clock(p[0], kind), Clock(p[1 + l], kind), l) for l in range(3)]
    for i in range(45):
        old, new, layout = pairs[i % 3]
        v = r.choice((-1234, -999, -990, -5, 0, 999, 1000, 9999, 10000, 12000, r.randrange(-1200, 6000), r.randrange(-1200, 6000))), r.randrange(100), r.randrange(2), r.randrange(2)
        s, ble = r.randrange(stamp(2020, 1, 1), stamp(2040, 1, 1)), r.randrange(2); s -= s % 60; read = []
        for c in old, new:
            c.values(*v); c.poke(DISP + 7, bytes([ble])); c.set_time(s + 58); c.poke(DISP + 20, b"\0"); c.queue = []; c.start(); c.run(30); read.append(glass.read(kind, c.pictures[-1][1]))
        (a, x), (b, y) = read; assert {k: v for k, v in a.items() if k not in DATE_FIELDS} == {k: v for k, v in b.items() if k not in DATE_FIELDS} and x - {"percent"} == y, (v, a, x, b, y)
        assert "percent" in x; check(new, new.pictures[-1][1], local(s + 60), layout); n += 1
    return f"{n} pairs of pictures"

def test_countdown(kind):
    """The countdown of the Xiaomi app uses the letters that the weekday borrows: the same picture as the original, and the date is back afterwards"""
    p = programs(); r = random.Random(kind); n = 0
    for letter in range(8):
        frames = []
        data = bytes([r.randrange(10), r.randrange(10), 7, r.randrange(10), r.randrange(10), letter & 1, letter, 10, 10, 10, 10, 0, 0])
        for q in (p[0], p[1]):
            c = Clock(q, kind); c.set_time(stamp(2027, 5, 3, 10, 0, 40)); c.poke(DISP + 7, b"\1"); c.start(); c.run(26)
            c.poke(0x07FD7000, data); c.call(OVERLAY_SET, 0x07FD7000, len(data)); assert c.peek(DISP + 8, 1) == b"\1"
            k = len(c.pictures); c.run(4); assert len(c.pictures) > k, "no picture of the countdown"; frames.append(c.pictures[-1][1])
        assert frames[0] == frames[1], (letter, glass.read(kind, frames[0]), glass.read(kind, frames[1])); n += 1
        c.poke(DISP + 8, b"\0"); c.poke(DISP + 10, b"\1"); c.poke(DISP + 20, b"\0"); c.run(65); check(c, c.pictures[-1][1], local(stamp(2027, 5, 3, 10, 0, 40) + round(c.now)), 0)
    return f"{n} countdowns"

def test_humidity_is_quiet():
    """Other humidity alone: the original updates the display, the changed one does not. Other temperature: both do"""
    p = programs(); got = []
    for q in (p[0], p[1]):
        c = Clock(q, 1); c.set_time(stamp(2027, 5, 3, 10, 1, 5)); c.start(); c.run(30); row = []
        for v in ((2140, 52), (2190, 52)):
            c.call(0x07FCAFD4, *v); row.append(c.peek(DISP + 10, 1)[0]); c.run(8)
        got.append(row)
    assert got == [[1, 1], [0, 1]], got
    return "ok"

def test_time_unknown():
    """Nobody has set the time: no date instead of a wrong one"""
    for layout in range(3):
        c = Clock(programs()[1 + layout], 0, valid=0); c.set_time(0x386D43BC); b = c.face(); assert all(b[i] == 10 for i in (4, 5, 6, 7, 8, 9, 10, 25))
    return "ok"

def test_memory():
    """The new code writes only where it should, needs little stack, and always the same short time"""
    app = programs()[1]; image, changes, sym = build.build(STOCK); lo, hi = build.AREA; most = 0, 0; code_end = sym["glyph"] if sym["glyph"] < sym["words"] else sym["words"]
    allowed = {f + g for f in FONTS for g in (14, 15, 17)}
    for d in range(400):
        c = Clock(app, 0); c.set_time(stamp(2027, 1, 1) + d * 86400 + 40000); wrote, low, n = [], [STACK], [0]
        c.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, s, v, _: wrote.append(a))
        def step(u, a, s, _): n[0] += 1; low[0] = min(low[0], u.reg_read(UC_ARM_REG_SP)); assert a < code_end or not lo <= a < hi, f"runs into its data at {a:08x}"
        c.u.hook_add(UC_HOOK_CODE, step); c.poke(FACE, bytes([10] * 30)); c.call(sym["show_date"], FACE)
        inside = [a for a in wrote if BASE <= a < STACK - 512]; statics = {a for a in inside if not FACE <= a < FACE + 30} - allowed
        assert all(0x07FD13A0 <= a < 0x07FD7000 for a in statics) and len(statics) <= 40, sorted(map(hex, statics))      # the date of the original's own calendar function
        most = max(most[0], STACK - low[0]), max(most[1], n[0])
    assert most[0] < 200 and most[1] < 6000, most
    return f"stack {most[0]} bytes, {most[1]} instructions"

def test_start():
    """From the reset to the first call into the ROM: the same steps as the original, and the start code leaves the changed places alone"""
    runs = []
    for app in programs()[:2]:
        c = Clock(app, 0); u = c.u; steps, wrote = [], []; sp, reset = struct.unpack_from("<II", app); u.mem_write(BASE, app); u.reg_write(UC_ARM_REG_SP, sp)
        u.hook_add(UC_HOOK_CODE, lambda u, a, s, _: steps.append(a), begin=BASE, end=BASE + 0x17FFF); u.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, s, v, _: wrote.append(a))
        try: u.emu_start(reset | 1, STOP, count=400_000)
        except AssertionError as e: runs.append((steps, wrote, str(e)))
    assert runs[0] == runs[1] and len(runs[0][0]) > 20_000
    changed = {at + i for at, old, _ in build.build(STOCK)[1] for i in range(len(old))}; assert not changed & set(runs[1][1])
    return f"{len(runs[0][0])} instructions"

def test_image():
    """The image: checksum, size, only the listed places changed; all other bytes are Xiaomi's"""
    for layout in range(3):
        image, changes, sym = build.build(STOCK, layout); app = image[64:]; size, crc = struct.unpack_from("<II", image, 4)
        assert size == len(app) == build.SIZE and crc == zlib.crc32(app) and image[:8] == STOCK[:8] and image[12:64] == STOCK[12:64]
        back = bytearray(app)
        for at, old, new in reversed(changes): back[at - BASE:at - BASE + len(new)] = old
        assert bytes(back) == STOCK[64:], "undoing the changes does not give the original"
        places = sum(x != y for x, y in zip(app, STOCK[64:])); assert places < 450
        assert build.program(STOCK) == STOCK[64:]
    return f"{places} bytes differ"


if __name__ == "__main__":
    kinds = list(glass.KINDS)
    jobs = [(test_image,), (test_time_unknown,), (test_humidity_is_quiet,), (test_memory,), (test_start,)] + [(test_calendar, l) for l in range(3)] + [(test_midnights, k, l) for k in kinds for l in range(3)] \
        + [(test_day, k) for k in kinds] + [(test_same_otherwise, k) for k in kinds] + [(test_countdown, k) for k in kinds]
    failed = 0; began = time.time()
    with ProcessPoolExecutor() as pool:
        for job, f in [(j, pool.submit(*j)) for j in jobs]:
            name = job[0].__name__[5:] + "".join(f" {glass.KINDS[x][0]}" if i == 0 and job[0] is not test_calendar else f" layout {x}" for i, x in enumerate(job[1:]))
            try: print(f"ok      {name}: {f.result()}", flush=True)
            except Exception as e: failed += 1; print(f"FAILED  {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
    print(f"{len(jobs) - failed} of {len(jobs)} passed, {time.time() - began:.0f} s"); sys.exit(bool(failed))
