"""Xiaomi's own update receiver in the emulator: a write to the Bluetooth update service goes in, transfers to the flash memory chip come out.
The entry points are the ones that github.com/Rain92/lywsd02-dialog-battery-saver (MIT licence) has found. Not simulated: the radio, and the
boot loader, whose rules (github.com/hsw/LYWSD02-open, docs/behaviour.md) are in starts()."""
import struct, zlib
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
from clock import BASE, CLOCK, REGS, STOP, Clock

SLOTS = {1: 0x4000, 2: 0x1F000}; END = {1: 0x1F000, 2: 0x36000}
MEM_DEV, GPIO_MAP, MEM_INFO, PATCH_LEN, PATCH_DATA, STATUS = 2, 4, 6, 8, 10, 13      # attributes of the service
HEAP, ENV, FIRST = 0x07FA0000, 0x07FA8000, 25


class Chip:
    """Flash memory: erases by 4 KB, programs by 256 bytes and only from 1 to 0, and says busy afterwards"""
    def __init__(self, data): self.mem, self.sent, self.enabled, self.busy, self.changes, self.wrong = bytearray(data), None, False, 0, [], []
    def select(self): self.sent = bytearray()
    def byte(self, v):
        s, n, r = self.sent, len(self.sent), 0xFF
        if n and s[0] == 5: self.busy = max(0, self.busy - 1); r = (self.busy > 0) | self.enabled << 1
        elif n and self.busy: self.wrong.append(f"command {s[0]:02x} while busy")
        elif n >= 4 and s[0] == 3: r = self.mem[(int.from_bytes(s[1:4], "big") + n - 4) % len(self.mem)]
        elif n and s[0] in (0x90, 0x9F): r = (0x85, 0x60, 0x13)[(n - 1) % 3]
        s.append(v); return r
    def deselect(self):
        s, self.sent = self.sent, None
        if not s: return
        if s[0] == 6: self.enabled = True
        if s[0] in (2, 0x20, 0x52, 0xD8, 0xC7, 0x60):
            if not self.enabled: self.wrong.append(f"command {s[0]:02x} without permission"); return
            a = int.from_bytes(s[1:4], "big"); self.enabled, self.busy = False, 3
            if s[0] == 2:
                for i, v in enumerate(s[4:]): self.mem[a & ~255 | a + i & 255] &= v
            elif s[0] == 0x20: a &= ~4095; self.mem[a:a + 4096] = b"\xff" * 4096
            else: self.wrong.append(f"erases more than a sector: {s[0]:02x}")
            self.changes.append(a)


class Receiver(Clock):
    def __init__(self, app, flash):
        super().__init__(app, 0); u = self.u; self.chip, self.bits, self.messages, self.free, self.sent = Chip(flash), 8, [], HEAP, {}
        self.answers, self.status, self.restarted, self.trouble = [], [], False, []
        u.mem_map(HEAP, 0x10000); self.poke(BASE, app)                   # the start code first, up to the first call into the ROM
        sp, reset = struct.unpack_from("<II", app); u.reg_write(UC_ARM_REG_SP, sp)
        try: self.starting = True; u.emu_start(reset | 1, STOP, count=400_000)
        except AssertionError: pass
        self.starting = False; self.poke(ENV, struct.pack("<4x3H", 0, FIRST, 0) + bytes([0, 0]) + bytes(16))
        at = lambda a, f: u.hook_add(UC_HOOK_CODE, lambda *_: f(*(self.reg(r) for r in REGS)), begin=a, end=a)
        at(0x07FC18A6, lambda v, *_: setattr(self, "bits", {0: 8, 1: 16, 2: 32}[v])); at(0x07FC1800, lambda *_: self.chip.select()); at(0x07FC180E, lambda *_: self.chip.deselect())
        self.timechip = 0; at(0x07FC8F2C, lambda t, *_: (setattr(self, "timechip", t), self.ret()))        # to the time chip
        at(0x07FC18EE, self.transfer); at(0x07FC26E8, lambda *_: self.ret(ENV)); at(0x07FC2722, lambda *_: self.ret(4))      # the tables of the Bluetooth stack: service, application

    def transfer(self, v, *_):
        r = 0
        for i in range(self.bits - 8, -1, -8): r = r << 8 | self.chip.byte(v >> i & 255)
        self.ret(r)

    def rom(self, u, a, size, _):
        r0, r1, r2, r3 = (self.reg(r) for r in REGS)
        if self.starting or a == STOP: return super().rom(u, a, size, _)
        if a == 0x07F1BBB0:                                              # new message: number, to, from, size
            p = self.free; self.free = HEAP + (p - HEAP + r3 + 19 & ~3) % 0x6000; self.sent[p] = r0, r1, r2, r3; self.poke(p, bytes(r3)); self.ret(p)
        elif a == 0x07F1BBE2: self.messages.append((*self.sent[r0], r0)); self.ret()
        elif a == 0x07F1BF1A: self.ret(0)                                # state of a task: idle
        elif a == 0x07F14C80: self.ret(0)                                # number of the connection
        elif a == 0x07F1003A: self.ret(0)                                # value of an attribute: stored
        elif a == 0x07F0283E: self.ret(0x11)                             # task of the update service
        elif a == 0x07F1E0DE: self.poke(r0, bytes(r1)); self.ret()
        elif a == 0x07F1E0F4: a, b = self.peek(r0, r2), self.peek(r1, r2); self.ret((a > b) - (a < b))
        elif a == 0x07F027E4: self.restarted = True; self.ret(0)
        else: super().rom(u, a, size, _)

    def write(self, attribute, data):
        """-> error number of the write, 0: accepted. Notifications go to self.status"""
        self.poke(HEAP + 0x7000, struct.pack("<3H", FIRST + attribute, 0, len(data)) + data); self.answers.clear()
        self.call(0x07FC2F28, 0xC15, HEAP + 0x7000, 0x11, 8, limit=60_000_000); self.work(); assert len(self.answers) == 1, self.answers
        return self.answers[0]

    def work(self):
        while self.messages:
            n, to, by, size, p = self.messages.pop(0); v = self.peek(p, size)
            if to & 255 == 4: self.call(0x07FC4804, n, p, to, by, limit=60_000_000)
            elif to == 0x11 and n in (0xFC04, 0xFC05): self.call({0xFC04: 0x07FC2EF8, 0xFC05: 0x07FC2E7C}[n], n, p, to, by)
            elif n == 0xC10: self.status.append(v[8:8 + v[6]]) if v[0] == 0x12 else self.trouble.append(v.hex())
            elif n == 0xC16: self.answers.append(v[2])
            elif n == 0xE04: self.disconnected()
            else: self.trouble.append(f"message {n:x} to {to:x}")
    def disconnected(self): self.call(0x07FC83DC); self.closed = True


def starts(flash):
    """Which slot the boot loader starts -> 1, 2 or None, and the program"""
    found = {}
    for n, at in SLOTS.items():
        h = flash[at:at + 64]
        if h[:3] == b"\x70\x51\xaa": found[n] = h[3]
    if not found: return None, b""
    if len(found) == 2: a, b = found[1], found[2]; order = [2, 1] if (a, b) == (255, 0) else [1, 2] if (a, b) == (0, 255) or a >= b else [2, 1]
    else: order = list(found)
    for n in order:
        size, crc = struct.unpack_from("<II", flash, SLOTS[n] + 4); app = bytes(flash[SLOTS[n] + 64:SLOTS[n] + 64 + size])
        if zlib.crc32(app) == crc: return n, app
    return None, b""

def flash_with(images):
    """A flash memory as in the clock. images: slot -> (image, number)"""
    f = bytearray(b"\xff" * 0x80000); f[0x38000:0x38010] = b"pR\0\0" + struct.pack("<II", SLOTS[1], SLOTS[2]) + b"\0\0\0\0"
    for n, (image, number) in images.items(): f[SLOTS[n]:SLOTS[n] + len(image)] = image; f[SLOTS[n] + 2:SLOTS[n] + 4] = bytes([0xAA, number])
    return bytes(f)
