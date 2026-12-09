#!/bin/bash
# Ramdisk boot (rd=md0) with disk.img attached as a SECONDARY disk, so normal IOKit
# matching runs AppleAPFSContainer on disk0. gdb stub, serial on terminal, paused at -S.
set -u
I=/Users/jrg/src/darwin-vm/firmware-vphone
Q=$I/../qemu-sptm/build-vphone/qemu-system-aarch64
exec "$Q" -M darwin \
  -bootkc $I/bootkc.debug -dtree $I/dtree -tc $I/ramdisk_shell.tc \
  -ramdisk $I/ramdisk_shell.dmg -sptm $I/sptm -txm $I/txm \
  -args "serial=3 -v wdt=-1 debug=0x8 cpus=1 rd=md0" \
  -drive file=$I/aux.img,if=pflash,format=raw \
  -drive file=$I/root.img,if=pflash,format=raw \
  -drive file=$I/ios/disk.img,if=none,id=ios,format=raw,cache=unsafe \
  -device vmapple-virtio-blk-pci,variant=root,drive=ios \
  -display none -serial mon:stdio -m 8G -S -gdb tcp::1234
