#!/bin/bash
# Boots Apple's virtual iPhone kernel (vphone600ap, from a cloudOS IPSW) with a
# display window. Experimental: reaches the restore ramdisk's Apple logo.
#
# Needs qemu-sptm built with the vmapple devices and ParavirtualizedGraphics:
#   cd qemu-sptm && mkdir build-vphone && cd build-vphone
#   ../configure --target-list=aarch64-softmmu --with-devices-aarch64=vphone
#   ninja qemu-system-aarch64
set -euo pipefail

FIRMWARE_DIR="firmware-vphone"
QEMU="qemu-sptm/build-vphone/qemu-system-aarch64"
BOOT_ARGS="rd=md0 serial=3 -v wdt=-1 debug=0x8 cpus=1"
DISPLAY_BACKEND="${DISPLAY_BACKEND:-cocoa}"

trap 'stty sane' EXIT

"${QEMU}" \
    -M darwin \
    -bootkc   "${FIRMWARE_DIR}/bootkc" \
    -dtree    "${FIRMWARE_DIR}/dtree" \
    -tc       "${FIRMWARE_DIR}/ramdisk.tc" \
    -ramdisk  "${FIRMWARE_DIR}/ramdisk.dmg" \
    -sptm     "${FIRMWARE_DIR}/sptm" \
    -txm      "${FIRMWARE_DIR}/txm" \
    -args     "${BOOT_ARGS}" \
    -drive    "file=${FIRMWARE_DIR}/aux.img,if=pflash,format=raw" \
    -drive    "file=${FIRMWARE_DIR}/root.img,if=pflash,format=raw" \
    -display  "${DISPLAY_BACKEND}" \
    -serial   mon:stdio \
    -m 8G \
    "$@"
