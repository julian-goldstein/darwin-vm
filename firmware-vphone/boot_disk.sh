#!/bin/bash
# Boots the patched vphone kernel and ROOTS FROM THE REAL iOS DISK (disk.img),
# not the ramdisk. Patches so far: APFS seal check, ARV-disable, and the
# ramdisk-path force that makes apfs mount the disk's System volume directly.
set -u
I=/Users/jrg/src/darwin-vm/firmware-vphone
Q=$I/../qemu-sptm/build-vphone/qemu-system-aarch64
exec "$Q" -M darwin \
  -bootkc $I/bootkc.patched -dtree $I/dtree -tc $I/ios.tc \
  -ramdisk $I/ramdisk_shell.dmg -sptm $I/sptm -txm $I/txm \
  -args "serial=3 -v wdt=-1 debug=0x8 cpus=1 rd=disk0 launchd_unsecure_cache=1" \
  -drive file=$I/aux.img,if=pflash,format=raw \
  -drive file=$I/root.img,if=pflash,format=raw \
  -drive file=$I/ios/disk.img,if=none,id=ios,format=raw,cache=unsafe \
  -device virtio-blk-pci,drive=ios \
  -display none -serial mon:stdio -m 8G
