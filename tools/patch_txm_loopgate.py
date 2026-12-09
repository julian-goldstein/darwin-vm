#!/usr/bin/env python3
"""Patch the virtual TXM so its selector-38 (AP-nonce) handler returns success
(x0=0) when x28==0xDEAD, and the normal refusal (42) otherwise.

Pairs with the QEMU host-side GXF gate (qemu-sptm target/arm: helper.c GENTER +
translate-gxf.c GEXIT), which sets x28=0xDEAD only for the AP-nonce poll loop's
retries (req[0]==38, req[1]==0x12, req[3]==5, req[5]==0x2a) and restores it at
GEXIT. Together they end the CPU-starving nonce loop without faking the nonce
for the (initproc) code-sign path, which still gets 42 and falls back to the
trust cache.

Usage: patch_txm_loopgate.py <in: txm> <out: txm_patched>

Static addrs (txm binary, __TEXT_EXEC base 0xfffffff017020000):
  selector-38 handler   0xfffffff01702b068  (bti j; then the arg moves + op call)
  op call / handler exit 0xfffffff01702c3e0 / 0xfffffff01702b41c
  code cave (unused)     0xfffffff01705f520
"""
import struct, sys

def v2o(segs, v):
    for va, vs, fo, fs in segs:
        if va <= v < va + fs:
            return fo + (v - va)
    raise ValueError(f"vaddr {v:#x} not mapped")

def main():
    d = bytearray(open(sys.argv[1], 'rb').read())
    ncmds, = struct.unpack_from('<I', d, 16)
    off, segs = 32, []
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from('<II', d, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            va, vs, fo, fs = struct.unpack_from('<QQQQ', d, off + 24)
            segs.append((va, vs, fo, fs))
        off += sz

    CAVE = 0xfffffff01705f520
    insns = [
        0x529BD5A9,  # movz w9, #0xDEAD
        0x6B09039F,  # cmp  w28, w9
        0x54000061,  # b.ne normal
        0xD2800000,  # mov  x0, #0           ; loop retry -> success, ends poll
        0x17FF2FBB,  # b    0x1702b41c
        0xAA1403E0, 0xAA1503E1, 0xAA1603E2, 0xAA1803E3, 0xAA1703E4,  # mov x0..x4
        0x97FF33A6,  # bl   0x1702c3e0        ; normal AP-nonce op (returns 42)
        0x17FF2FB4,  # b    0x1702b41c
    ]
    o = v2o(segs, CAVE)
    for i, w in enumerate(insns):
        struct.pack_into('<I', d, o + 4 * i, w)
    # handler 0x1702b06c: redirect into the cave
    struct.pack_into('<I', d, v2o(segs, 0xfffffff01702b06c), 0x1400D12D)  # b CAVE

    open(sys.argv[2], 'wb').write(d)
    print(f"wrote {sys.argv[2]}")

if __name__ == '__main__':
    main()
