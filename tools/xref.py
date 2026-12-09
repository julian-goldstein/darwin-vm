#!/usr/bin/env python3
# xref.py <macho> <hex-target-vaddr> ...
# Read-only: finds ADRP(+ADD) instruction pairs whose computed address equals
# each target vaddr, across every __TEXT_EXEC segment. Prints the PC of the ADD.
import sys, struct, mmap

path = sys.argv[1]
targets = [int(x, 16) for x in sys.argv[2:]]

f = open(path, 'rb')
d = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)

# collect __TEXT_EXEC segments (name, vaddr, fileoff, filesize) from all load commands,
# including fileset entries (nested mach-o headers share the same file offsets)
segs = []
def parse(base):
    magic, = struct.unpack_from('<I', d, base)
    if magic != 0xfeedfacf:
        return
    ncmds, = struct.unpack_from('<I', d, base + 16)
    off = base + 32
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from('<II', d, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            name = d[off+8:off+24].rstrip(b'\0').decode('latin1')
            va, vs, fo, fs = struct.unpack_from('<QQQQ', d, off+24)
            if name == '__TEXT_EXEC':
                segs.append((va, fo, fs))
        elif cmd == 0x35:  # LC_FILESET_ENTRY
            eoff, = struct.unpack_from('<Q', d, off+16)
            parse(eoff)
        off += sz
parse(0)

def find(target):
    page = target & ~0xfff
    low = target & 0xfff
    hits = []
    for va, fo, fs in segs:
        for i in range(0, fs - 4, 4):
            w, = struct.unpack_from('<I', d, fo + i)
            if (w & 0x9f000000) != 0x90000000:   # ADRP
                continue
            immhi = (w >> 5) & 0x7ffff
            immlo = (w >> 29) & 3
            imm = (immhi << 2 | immlo)
            if imm & (1 << 20):
                imm -= 1 << 21
            pc = va + i
            if ((pc & ~0xfff) + (imm << 12)) != page:
                continue
            rd = w & 31
            # scan a few following instrs for ADD rd', rd, #low
            for j in range(i + 4, min(i + 64, fs - 4), 4):
                w2, = struct.unpack_from('<I', d, fo + j)
                if (w2 & 0xff800000) == 0x91000000 and ((w2 >> 5) & 31) == rd and ((w2 >> 10) & 0xfff) == low:
                    hits.append(va + j)
                    break
    return hits

for t in targets:
    print(f'{t:#x}: ' + ' '.join(f'{h:#x}' for h in find(t)))
