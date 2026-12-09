#!/usr/bin/env python3
import struct
import argparse

'''
merge_tc combines several trust caches into the single version 1 trust cache
that qemu-sptm loads at boot.

Inputs can be raw trust cache modules (version 1 or 2, eg. the output of
`ipsw img4 im4p extract foo.dmg.trustcache`) or text files with one CDHash per
line (eg. firmware/all_hashes). Version 2 launch constraint categories are
dropped, as version 1 entries have nowhere to store them.
'''

HEADER_SIZE = 24  # version (4) + uuid (16) + numEntries (4)
ENTRY_SIZE = {1: 22, 2: 24}

def read_hashes(path):
  with open(path, 'rb') as f:
    data = f.read()

  if len(data) >= HEADER_SIZE:
    version, = struct.unpack_from("<I", data, 0)
    count, = struct.unpack_from("<I", data, 20)
    size = ENTRY_SIZE.get(version)
    if size is not None and len(data) == HEADER_SIZE + count * size:
      return {data[HEADER_SIZE + i * size:HEADER_SIZE + i * size + 20].hex() for i in range(count)}

  hashes = set()
  for line in data.decode('ascii').splitlines():
    line = line.strip().lower()
    if not line:
      continue
    if len(line) != 40:
      raise ValueError(f"{path}: not a trust cache, and '{line}' is not a CDHash")
    hashes.add(line)
  return hashes

def main():
  p = argparse.ArgumentParser(prog='merge_tc')
  p.add_argument('out')
  p.add_argument('inputs', nargs='+')
  args = p.parse_args()

  hashes = set()
  for path in args.inputs:
    found = read_hashes(path)
    print(f"{path}: {len(found)} entries")
    hashes |= found

  tc = struct.pack("<I", 1) + b'A' * 16 + struct.pack("<I", len(hashes))
  for h in sorted(hashes):
    tc += bytes.fromhex(h) + struct.pack("BB", 2, 0)

  with open(args.out, 'wb') as f:
    f.write(tc)
  print(f"{args.out}: {len(hashes)} entries")

if __name__ == "__main__":
  main()
