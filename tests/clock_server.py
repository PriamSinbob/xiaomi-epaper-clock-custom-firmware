"""A clock for test_page.js: one line of JSON in, one out. The update and the time go through Xiaomi's machine code, see receiver.py.

  clock_server.py STOCK.img '{"display": "WF", "slots": "one", "packets": "large", ...}'"""
import base64, json, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent / "firmware")]
import build, glass
from clock import CLOCK, DISP, ZONE, Clock
from receiver import *

STOCK = Path(sys.argv[1]).read_bytes(); o = json.loads(sys.argv[2]); KIND = {n: k for k, (n, _) in glass.KINDS.items()}.get(o.get("display", "WF"), 0)
older = bytearray(STOCK); older[200] ^= 1; older[28:32] = b"\1\2\3\4"; struct.pack_into("<I", older, 8, zlib.crc32(older[64:])); OLDER = bytes(older)      # some earlier version
ATTRIBUTES = {"8082caa8": MEM_DEV, "724249f0": GPIO_MAP, "9d84b9a3": PATCH_LEN, "457871e8": PATCH_DATA, "5f78df94": STATUS}


class World:
    def __init__(self):
        slots = {"one": {1: (STOCK, 1)}, "second": {1: (OLDER, 1), 2: (STOCK, 2)}, "wrapped": {1: (STOCK, 0), 2: (OLDER, 255)}, "calendar": {1: (STOCK, 1), 2: (build.build(STOCK, 1)[0], 2)}}[o.get("slots", "one")]
        self.first = flash_with(slots); self.rtc = b""; self.data = 0; self.start(self.first)

    def start(self, flash):
        self.slot, app = starts(flash); self.clock = Receiver(app, flash); self.clock.poke(DISP + 8, b"\0"); self.app = app

    def read(self, uuid):
        name = self.clock.peek(build.NAME_AT, 15).split(b"\0")[0].decode()
        texts = {"2a24": o.get("model", "LYWSD02"), "2a26": o.get("firmware", "1.1.2_0097"), "2a27": "F2_" + o.get("display", "WF"), "2a29": o.get("maker", name)}
        if uuid in texts: return texts[uuid].encode()
        if uuid == "ebe0ccc4": return bytes([o.get("battery", 80)])
        if uuid == "ebe0ccb7": return self.rtc
        raise KeyError(uuid)

    def write(self, uuid, data):
        c = self.clock; c.status.clear()
        if uuid == "ebe0ccb7":                                           # the time: Xiaomi's function, as the application gets it
            c.poke(HEAP + 0x7000, struct.pack("<3H", 0, 0, len(data)) + data); c.call(0x07FC7952, 0, HEAP + 0x7000); self.rtc = data; return {}
        a = ATTRIBUTES[uuid]; pieces = [data]
        if a == PATCH_DATA:
            self.data += 1
            if self.data == o.get("damage"): pieces = [data[:9] + bytes([data[9] ^ 4]) + data[10:]]
            if len(data) > 20 and o.get("packets") == "small": return {"error": "GATT operation failed for unknown reason."}
            if len(data) > 20 and o.get("packets") == "pieces": pieces = [data[i:i + 20] for i in range(0, len(data), 20)]
        assert all(c.write(a, x) == 0 for x in pieces); assert not c.trouble + c.chip.wrong, c.trouble + c.chip.wrong
        return {"status": [x[0] for x in c.status], "restarted": c.restarted}

    def restart(self): self.start(bytes(self.clock.chip.mem)); return {}

    def look(self):
        """What the memory looks like, and what the glass shows a minute later"""
        c = Clock(self.app, KIND, valid=self.clock.peek(CLOCK + 2, 1)[0]); t = self.clock.timechip
        c.poke(ZONE, self.clock.peek(ZONE, 2)); c.set_time(t); c.start(); c.run(100 + (40 - t - 100) % 60); text, symbols = glass.read(KIND, c.pictures[-1][1]); mem = self.clock.chip.mem; other = 3 - self.slot
        return dict(slot=self.slot, name=self.read("2a29").decode(), text=text, symbols=sorted(symbols), app=zlib.crc32(self.app), erased=sorted({a >> 12 for a in self.clock.chip.changes}), shown=t + int(c.now),
                    otherSlotKept=mem[SLOTS[other]:END[other]] == self.first[SLOTS[other]:END[other]], restKept=mem[:SLOTS[1]] == self.first[:SLOTS[1]] and mem[END[2]:0x49000] == self.first[END[2]:0x49000], zone=struct.unpack("<h", self.clock.peek(ZONE, 2))[0])


if __name__ == "__main__":
    w = World(); print('"ready"', flush=True)
    for line in sys.stdin:
        q = json.loads(line)
        try: r = {"read": lambda: {"value": base64.b64encode(w.read(q["uuid"])).decode()}, "write": lambda: w.write(q["uuid"], base64.b64decode(q["value"])), "restart": w.restart, "look": w.look}[q["do"]]()
        except Exception as e: r = {"broken": f"{type(e).__name__}: {e}"}
        print(json.dumps(r), flush=True)
