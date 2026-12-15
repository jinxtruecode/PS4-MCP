#!/usr/bin/env python3
"""Analyse /data/psr_osd.log for the GB-Tower cart load.

Prints:
  * every [gbcart] load line (rom size, header sizes, open bus, truncated flag)
  * [paksum] lines (per-ROM-bank byte sums we serve -> compare with the game's
    D_8120DD80 table)
  * [pakchunk] lines (the same chunk re-read = checksum mismatch)
  * the tail of [pak]/[hbd] around the failure
"""
import re
import sys
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/psr_osd.log"
lines = open(path, errors="replace").read().splitlines()


def section(title, rows, limit=80):
    print("=" * 70)
    print(f"{title}  ({len(rows)} line(s))")
    print("=" * 70)
    for r in rows[:limit]:
        print(r)
    if len(rows) > limit:
        print(f"... ({len(rows) - limit} omitted)")
    print()


gb = [l for l in lines if "[gbcart]" in l]
paks = [l for l in lines if "[paksum]" in l]
chunks = [l for l in lines if "[pakchunk]" in l]
build = [l for l in lines if "osd build" in l]

section("BUILD", build[-3:])
section("[gbcart] load", gb)
section("[paksum] (our per-ROM-bank byte sums)", paks)

if chunks:
    # how many times each (bank) was restarted
    c = Counter()
    for l in chunks:
        m = re.search(r"(rom_bank|sram_bank)=(\d+).*?starts=(\d+)", l)
        if m:
            c[(m.group(1), int(m.group(2)))] = max(c[(m.group(1), int(m.group(2)))], int(m.group(3)))
    print("=" * 70)
    print("[pakchunk] re-reads of the same chunk (proof of mismatch)")
    print("=" * 70)
    for (kind, bank), n in c.most_common():
        print(f"  {kind}={bank:<3d} starts={n}")
    print()

if paks:
    print("=" * 70)
    print("Table D_8120DD80 (offsets 2/4/6, from the game dump read)")
    print("=" * 70)
    print("  bank -> expected s1 / expected s2 (to compare with [paksum])")
    for b, s1, s2 in ((23, 0x4232, 0), (42, 0xC223, 0), (44, 0x1F51, 0)):
        print(f"  {b:<3d}    0x{s1:04X} / 0x{s2:04X}")
    print()

tail = [l for l in lines if "[pak]" in l or "[hbd]" in l or "[pfs]" in l]
section("[pak]/[hbd] (last 25)", tail[-25:])
