#!/bin/bash
# Attempt to boot iOS from the installed disk (not the ramdisk). rd= names the
# System volume on the synthesized apfs container disk.
set -u
I=/Users/jrg/src/darwin-vm/firmware-vphone
Q=$I/../qemu-sptm/build-vphone/qemu-system-aarch64
RD="${1:-disk1s1}"
exec "$Q" -M darwin \
  -bootkc $I/bootkc.patched -dtree $I/dtree -tc $I/ios.tc \
  -ramdisk $I/ramdisk_shell.dmg -sptm $I/sptm -txm $I/txm \
  -args "serial=3 -v wdt=-1 debug=0x8 cpus=1 rd=$RD" \
  -drive file=$I/aux.img,if=pflash,format=raw \
  -drive file=$I/root.img,if=pflash,format=raw \
  -drive file=$I/ios/disk.img,if=none,id=ios,format=raw,cache=unsafe \
  -device vmapple-virtio-blk-pci,variant=root,drive=ios \
  -display none -serial mon:stdio -m 8G
