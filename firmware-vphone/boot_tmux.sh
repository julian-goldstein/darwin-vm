#!/bin/bash
# Live demo: Apple's virtual iPhone kernel (patched) booting in QEMU to a root
# shell. The full iOS 26.4 filesystem (installed earlier) is on /dev/disk0 via
# virtio; mount it read-only to browse real iOS:
#   mkdir -p /m; mount_apfs -o rdonly /dev/disk0s1 /m; ls /m/System/Library/CoreServices
set -u
I=/Users/jrg/src/darwin-vm/firmware-vphone
Q=$I/../qemu-sptm/build-vphone/qemu-system-aarch64
exec "$Q" -M darwin \
  -bootkc $I/bootkc.patched -dtree $I/dtree -tc $I/ios.tc \
  -ramdisk $I/ramdisk_shell.dmg -sptm $I/sptm -txm $I/txm \
  -args "rd=md0 serial=3 -v wdt=-1 debug=0x8 cpus=1" \
  -drive file=$I/aux.img,if=pflash,format=raw \
  -drive file=$I/root.img,if=pflash,format=raw \
  -drive file=$I/ios/disk.img,if=none,id=ios,format=raw,cache=unsafe \
  -device vmapple-virtio-blk-pci,variant=root,drive=ios \
  -display none -serial mon:stdio -m 8G
