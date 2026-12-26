#!/usr/bin/env python3
"""Puts the installation page together: one file with everything in it, Xiaomi's firmware included, so it is only for private use.

  make.py STOCK.img OUT.html"""
import base64, json, sys, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "firmware"))
import build


def page(stock):
    changes, crcs = [], []
    for layout in range(3):
        image, places, _ = build.build(stock, layout); done = {}
        for at, _, new in places:                                        # address in the image; a later change may lie inside an earlier one
            done[at - build.BASE + build.HEADER] = new.hex()
        changes.append(list(done.items())); crcs.append(zlib.crc32(image[64:]))
    data = json.dumps(dict(stock=base64.b64encode(stock).decode(), crc=build.CRC, changes=changes, crcs=crcs), separators=(",", ":"))
    html = (HERE / "page.html").read_text()
    for mark, what in (("/*GLASS*/", (HERE / "glass.js").read_text()), ("/*CLOCK*/", (HERE / "clock.js").read_text()), ("/*FIRMWARE*/null", data)):
        assert html.count(mark) == 1, mark; html = html.replace(mark, what)
    return html


if __name__ == "__main__":
    out = Path(sys.argv[2]); out.write_text(page(Path(sys.argv[1]).read_bytes())); print(f"{out}: {out.stat().st_size} bytes")
