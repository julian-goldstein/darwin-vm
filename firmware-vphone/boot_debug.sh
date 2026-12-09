#!/bin/bash
# Debug boot: real container_rootmount path, KASLR off (slide=0 so static=runtime),
# QEMU gdb stub on tcp:1234, serial on this terminal. Paused at start (-S) until lldb continues.
set -u
I=/Users/jrg/src/darwin-vm/firmware-vphone
Q=$I/../qemu-sptm/build-vphone/qemu-system-aarch64
exec "$Q" -M darwin \
  -bootkc $I/bootkc.debug -dtree $I/dtree -tc $I/ios.tc \
  -ramdisk $I/ramdisk_shell.dmg -sptm $I/sptm -txm $I/txm \
  -args "serial=3 -v wdt=-1 debug=0x8 cpus=1 rd=disk0 slide=0" \
  -drive file=$I/aux.img,if=pflash,format=raw \
  -drive file=$I/root.img,if=pflash,format=raw \
  -drive file=$I/ios/disk.img,if=none,id=ios,format=raw,cache=unsafe \
  -device vmapple-virtio-blk-pci,variant=root,drive=ios \
  -display none -serial mon:stdio -m 8G -S -gdb tcp::1234
