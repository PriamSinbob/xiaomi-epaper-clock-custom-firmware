"""Runs the program of the clock in an emulator (pip install unicorn): the machine code of the one-second task, the clock face and the
display drivers, with a simulated display that listens to the pins. Not simulated: radio, sensor, time chip, battery measurement; a test
writes their values where the program keeps them."""
import heapq, struct
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ, UC_HOOK_MEM_INVALID
from unicorn.arm_const import *

BASE, ROM, STOP, STACK = 0x07FC0000, 0x07F00000, 0x07F1FF00, 0x07FD7F00
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
SAVED = [UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7]
CLOCK, ZONE, DISP, KIND, FACE = 0x07FD4654, 0x07FD4688, 0x07FD46D0, 0x07FD1A4C, 0x07FD4700
FONTS = 0x07FD0209, 0x07FD0384, 0x07FD03F1
TICK, OVERLAY_SET, BUILD_FACE, DISPLAY_TASK = 0x07FC9086, 0x07FCB05E, 0x07FCA922, 0x07FCADD6
signed = lambda v: v - (v >> 31 << 32)


class Clock:
    # Outside the test: address -> what comes back
    STUBS = {0x07FC091E: 1,          # debug output
             0x07FC8F8C: None,       # read the time chip
             0x07FC9482: 0,          # is the sensor busy?
             0x07FC9542: None,       # start a measurement
             0x07FC7246: None, 0x07FC7F24: None, 0x07FC80EE: None, 0x07FC7878: None, 0x07FC7E66: None, 0x07FCA3CE: None, 0x07FC7F84: None,      # transmissions, battery, history
             0x07FCC33E: None}       # wait some ms

    def __init__(self, app, kind, zone=0, valid=1):
        self.app, self.kind, self.now, self.queue, self.n, self.state, self.steps = app, kind, 0.0, [], 0, 2, 0
        self.pins, self.bits, self.word, self.level = {0: 0x80, 1: 0, 2: 0}, [], [], (1, 0, 0, 1)
        self.command, self.data, self.frame, self.pictures, self.written = None, [], None, [], []
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(ROM, 0x20000); u.mem_map(BASE, 0x18000); u.mem_map(0x50000000, 0x10000); u.mem_map(0xE000E000, 0x1000); u.mem_map(0x40000000, 0x10000)
        u.mem_write(BASE, app)
        u.hook_add(UC_HOOK_CODE, self.rom, begin=ROM, end=ROM + 0x1FFFF)
        for a in (*self.STUBS, 0x07FC3DC0, 0x07FC3E00): u.hook_add(UC_HOOK_CODE, self.stub, begin=a, end=a)
        u.hook_add(UC_HOOK_MEM_WRITE, self.port, begin=0x50003000, end=0x5000305F)
        u.hook_add(UC_HOOK_MEM_READ, self.ready, begin=0x50003000, end=0x50003001)
        u.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, s, v, _: self.written.append(a), begin=BASE, end=BASE + len(app) - 1)
        self.poke(KIND, bytes([kind])); self.poke(DISP + 8, b"\0"); self.poke(ZONE, struct.pack("<h", zone)); self.poke(CLOCK + 2, bytes([valid]))
        self.poke(DISP, bytes([255, 30]))                                # the settings from the factory
        self.values(2140, 64)

    # ---- memory and calls
    def poke(self, a, b): self.u.mem_write(a, bytes(b))
    def peek(self, a, n): return bytes(self.u.mem_read(a, n))
    def reg(self, r): return self.u.reg_read(r)
    def ret(self, r0=None, r1=None):
        if r0 is not None: self.u.reg_write(UC_ARM_REG_R0, r0 & 0xFFFFFFFF)
        if r1 is not None: self.u.reg_write(UC_ARM_REG_R1, r1 & 0xFFFFFFFF)
        self.u.reg_write(UC_ARM_REG_PC, self.reg(UC_ARM_REG_LR) | 1)
    def call(self, a, *args, limit=3_000_000):
        u = self.u; marks = [0x1110 + i for i in range(4)]
        for r, v in zip(REGS, args): u.reg_write(r, v & 0xFFFFFFFF)
        for r, v in zip(SAVED, marks): u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, STACK); u.reg_write(UC_ARM_REG_LR, STOP | 1); self.done = False
        try: u.emu_start(a | 1, STOP, count=limit)
        except UcError as e: raise RuntimeError(f"{e} at {self.reg(UC_ARM_REG_PC):08x}, called from {self.reg(UC_ARM_REG_LR):08x}") from None
        assert self.reg(UC_ARM_REG_PC) & ~1 == STOP, f"does not come back: at {self.reg(UC_ARM_REG_PC):08x}"
        assert self.reg(UC_ARM_REG_SP) == STACK and [self.reg(r) for r in SAVED] == marks, "stack or registers damaged"
        return self.reg(UC_ARM_REG_R0)

    # ---- in place of the chip's ROM
    def rom(self, u, a, size, _):
        if a == STOP: return
        r0, r1, r2, r3 = (self.reg(r) for r in REGS); lr = self.reg(UC_ARM_REG_LR)
        if a == 0x07F1DFB8: self.ret(r0 // r1, r0 % r1)                  # unsigned and signed division
        elif a == 0x07F1DFE4:
            x, y = signed(r0), signed(r1); q = abs(x) // abs(y); q = -q if (x < 0) != (y < 0) else q; self.ret(q, x - q * y)
        elif a == 0x07F1E0D0: u.mem_write(r0, bytes([r2 & 255]) * r1); self.ret()                      # memset
        elif a == 0x07F1E0AC: u.mem_write(r0, bytes(u.mem_read(r1, r2)) if r2 else b""); self.ret()      # memcpy
        elif a == 0x07F1E154:                                            # switch: the table is behind the call
            n = self.peek(lr & ~1, 1)[0]; u.reg_write(UC_ARM_REG_PC, lr + 2 * self.peek((lr & ~1) + 1 + min(r3, n), 1)[0])
        elif a == 0x07F1BF1A: self.ret(self.state)                       # 2: transmitting, 3: connected
        else: raise AssertionError(f"ROM function {a:08x}, called from {lr:08x}")

    def stub(self, u, a, size, _):
        if a == 0x07FC3DC0:
            ticks, what = self.reg(UC_ARM_REG_R0), self.reg(UC_ARM_REG_R1); self.n += 1; name = self.n % 250 + 1
            heapq.heappush(self.queue, (round(self.now + ticks / 100, 2), self.n, name, what)); self.ret(name)
        elif a == 0x07FC3E00: name = self.reg(UC_ARM_REG_R0); self.queue = [q for q in self.queue if q[2] != name]; heapq.heapify(self.queue); self.ret()
        else: self.ret(self.STUBS[a])

    # ---- the display at the pins
    def ready(self, u, t, a, size, v, _): u.mem_write(0x50003000, struct.pack("<H", 0x80))      # P0_7: the display is never busy
    def port(self, u, t, a, size, v, _):
        p, what = a - 0x50003000 >> 5, a & 31
        if p not in self.pins or what not in (0, 2, 4): return
        self.pins[p] = v if what == 0 else self.pins[p] | v if what == 2 else self.pins[p] & ~v
        lines = ((2, 2), (1, 0), (1, 1), (2, 4)) if self.kind == 6 else ((1, 0), (2, 3), (2, 4), (2, 2))          # select, data, clock, reset
        old, new = self.level, tuple(self.pins[q] >> n & 1 for q, n in lines); self.level = new
        if new[2] and not old[2] and not new[0]: self.word.append(new[1])
        if new[0] and not old[0] and self.word:
            assert len(self.word) == 9, f"{len(self.word)} bits in a word"
            w = int("".join(map(str, self.word)), 2)
            if w & 256: self.data.append(w & 255)
            else: self.end(); self.command, self.data = w, []; self.begin()
        if new[0] != old[0]: self.word = []
    def end(self):
        d = self.data
        if self.kind == 6 and self.command == 0xA8: self.frame = [k for k in range(8 * len(d)) if d[k >> 3] >> (k & 7) & 1]
        if self.kind != 6 and self.command == 0x18: self.frame = [k for k in range(136) if (d[k >> 3] ^ (255 if self.kind == 1 else 0)) & 0x80 >> (k & 7)]
    def begin(self):
        if self.command == (0xAF if self.kind == 6 else 0x12): self.pictures.append((self.now, self.frame))

    # ---- the world outside
    def values(self, temp, humidity, battery_low=0, fahrenheit=0):
        """New values, as the sensor task passes them on"""
        self.poke(DISP + 28, struct.pack("<h", temp)); self.poke(DISP + 2, bytes([humidity])); self.poke(DISP + 5, bytes([fahrenheit])); self.poke(DISP + 6, bytes([battery_low]))
    def set_time(self, seconds): self.poke(CLOCK + 12, struct.pack("<I", seconds))
    def start(self): heapq.heappush(self.queue, (round(self.now + 1, 2), 0, 255, TICK | 1))
    def run(self, seconds):
        end = round(self.now + seconds, 2)
        while self.queue and self.queue[0][0] <= end:
            self.now, _, _, what = heapq.heappop(self.queue); self.call(what)
        self.now = end
    def face(self): self.call(BUILD_FACE); return self.peek(FACE, 30)
