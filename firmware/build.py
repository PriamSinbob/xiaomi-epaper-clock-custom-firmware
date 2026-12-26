#!/usr/bin/env python3
"""Xiaomi's firmware 1.1.2_0097 for the LYWSD02 (Dialog DA14585) -> the same with date and weekday in place of the humidity.

  build.py STOCK.img OUT.img [--layout 0|1|2]

STOCK.img is the update image as Xiaomi publishes it: 64 bytes of header and the program. Needs arm-none-eabi-gcc.
"""
import argparse, struct, subprocess, tempfile, zlib
from pathlib import Path

HERE, BASE, HEADER = Path(__file__).resolve().parent, 0x07FC0000, 64
SIZE, CRC = 70556, 0x0AA68EC9
AREA = 0x07FD0A38, 0x07FD0BB8            # five error messages of the pairing with the Xiaomi app, only for the debug output ...
MESSAGES = 0x07FCD2FE, 0x07FCD314, 0x07FCD3CC, 0x07FCDD4C, 0x07FCDE34      # ... and the five places that print them
PRINT, OVERLAY, DIVIDE = 0x07FC091E, 0x07FCAAAE, 0x07F1DFB8
NAME_AT, NAME = 0x07FC3F68, b"LYWSD02-cal1-%d"      # manufacturer name (characteristic 2A29), says which firmware is running, with the layout 1-3
NOP = b"\x00\xbf"


def bl(at, to):
    d = to - (at + 4)
    assert -(1 << 24) <= d < 1 << 24 and not d & 1
    s, i1, i2 = d >> 24 & 1, d >> 23 & 1, d >> 22 & 1
    return struct.pack("<HH", 0xF000 | s << 10 | d >> 12 & 0x3FF, 0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | d >> 1 & 0x7FF)


def compile_code():
    """date.c for its place -> code, symbols"""
    with tempfile.TemporaryDirectory() as t:
        Path(f"{t}/l.ld").write_text(f"SECTIONS {{ .text {AREA[0]:#x} : {{ *(.text .text.*) *(.rodata .rodata.*) *(.layout) }}\n"
                                     ".variables : { *(.data .data.* .bss .bss.* COMMON) }\n/DISCARD/ : { *(.comment) *(.ARM.*) } }\n"
                                     f"ASSERT(SIZEOF(.text) <= {AREA[1] - AREA[0]}, \"too large\")\nASSERT(SIZEOF(.variables) == 0, \"there is no place for variables\")")
        subprocess.run(["arm-none-eabi-gcc", "-mcpu=cortex-m0", "-mthumb", "-Os", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-nostdlib", "-fno-jump-tables",
                        "-fno-tree-loop-distribute-patterns", "-Wl,-e,show_date", "-Wl,--no-warn-rwx-segments", "-T", f"{t}/l.ld", "-o", f"{t}/o.elf", HERE / "date.c"], check=True)
        subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", f"{t}/o.elf", f"{t}/o.bin"], check=True)
        nm = subprocess.run(["arm-none-eabi-nm", f"{t}/o.elf"], check=True, capture_output=True, text=True).stdout
        return Path(f"{t}/o.bin").read_bytes(), {l.split()[2]: int(l.split()[0], 16) for l in nm.splitlines()}


def program(image):
    """The program in an update image, checked"""
    size, crc = struct.unpack_from("<II", image, 4); app = image[HEADER:]
    if image[:2] != b"\x70\x51" or len(app) != size or zlib.crc32(app) != crc: raise SystemExit("this is not a complete update image")
    if (size, crc) != (SIZE, CRC): raise SystemExit("this is not Xiaomi's firmware 1.1.2_0097 of April 2021")
    return app


def with_header(stock, app):
    """The header of the original with the checksum of the changed program"""
    return stock[:8] + struct.pack("<I", zlib.crc32(app)) + stock[12:HEADER] + app


def build(stock, layout=0):
    """-> changed image, [(address, old bytes, new bytes)], symbols"""
    app, changes = bytearray(program(stock)), []
    code, sym = compile_code()

    def put(at, old, new):
        o = at - BASE
        assert len(old) == len(new) and app[o:o + len(old)] == old, f"unexpected bytes at {at:08x}: {app[o:o + len(old)].hex()}"
        app[o:o + len(new)] = new; changes.append((at, bytes(old), bytes(new)))

    # The code, and nobody prints the texts that were there any more
    area = code + bytes(AREA[1] - AREA[0] - len(code))
    assert app[AREA[0] - BASE:][:7] == b"\x1b[1;31m" and app[AREA[1] - BASE - 3:AREA[1] - BASE] == b"\r\n\0"
    put(AREA[0], app[AREA[0] - BASE:AREA[1] - BASE], area)
    for at in MESSAGES: put(at, bl(at, PRINT), NOP * 2)

    # The clock face: humidity -> date
    #   movs r1,#10; ldrb r0,[r6,#2]; bl divide; strb r0,[r4,#9]; cmp r0,#0; bne +2; strb r5,[r4,#9]; strb r1,[r4,#10]; strb r7,[r4,#25] ('%')
    #   -> movs r0,r4; bl show_date; b to the instruction after these
    at = 0x07FCA960
    old = bytes.fromhex("0a21b078") + bl(at + 4, DIVIDE) + bytes.fromhex("6072002800d1" "6572a1726776")
    new = bytes.fromhex("2000") + bl(at + 2, sym["show_date"])
    new += struct.pack("<H", 0xE000 | (len(old) - len(new) - 4) >> 1); new += NOP * ((len(old) - len(new)) // 2)
    put(at, old, new)
    put(0x07FCAE46, bl(0x07FCAE46, OVERLAY), bl(0x07FCAE46, sym["on_overlay"]))

    # New humidity, but nothing to be seen of it: no display update. beq -> b
    put(0x07FCAFF2, bytes.fromhex("00d0"), bytes.fromhex("00e0"))

    put(NAME_AT, b"miaomiaoce.com", NAME % (layout + 1))
    if layout: put(sym["layout"], b"\0", bytes([layout]))
    return with_header(stock, bytes(app)), changes, sym


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stock", type=Path); ap.add_argument("out", type=Path); ap.add_argument("--layout", type=int, choices=(0, 1, 2), default=0)
    o = ap.parse_args()
    image, changes, sym = build(o.stock.read_bytes(), o.layout)
    o.out.write_bytes(image)
    print(f"{o.out}: {len(image)} bytes; code {sym['layout'] + 1 - AREA[0]} of {AREA[1] - AREA[0]} bytes; {sum(x != y for _, p, q in changes for x, y in zip(p, q))} bytes changed in {len(changes)} places")
