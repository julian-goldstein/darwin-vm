#!/bin/zsh
# Inferno iPhone 11 (t8030) launcher — run from this folder (the InfernoData dir).
# Used for BOTH the restore (starts in DFU automatically) and normal boot (after restore + fs-patch).
# Requires AppleSEPROM-Cebu-B1 present in this folder (you supply it).
set -e
cd "$(dirname "$0")"
EMU=/Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-aarch64
exec "$EMU" -M t8030,sep-rom=AppleSEPROM-Cebu-B1,kaslr-off=true \
  -append "tlto_us=-1 mtxspin=-1 serial=3 wdt=-1" \
  -smp 7 -m 4G -serial mon:stdio \
  -drive file=sep_nvram,if=pflash,format=raw \
  -drive file=sep_ssc,if=pflash,format=raw \
  -drive file=root,format=raw,if=none,id=root -device nvme-ns,drive=root,bus=nvme-bus.0,nsid=1,nstype=1,logical_block_size=4096,physical_block_size=4096 \
  -drive file=firmware,format=raw,if=none,id=firmware -device nvme-ns,drive=firmware,bus=nvme-bus.0,nsid=2,nstype=2,logical_block_size=4096,physical_block_size=4096 \
  -drive file=syscfg,format=raw,if=none,id=syscfg -device nvme-ns,drive=syscfg,bus=nvme-bus.0,nsid=3,nstype=3,logical_block_size=4096,physical_block_size=4096 \
  -drive file=ctrl_bits,format=raw,if=none,id=ctrl_bits -device nvme-ns,drive=ctrl_bits,bus=nvme-bus.0,nsid=4,nstype=4,logical_block_size=4096,physical_block_size=4096 \
  -drive file=nvram,if=none,format=raw,id=nvram -device apple-nvram,drive=nvram,bus=nvme-bus.0,nsid=5,nstype=5,id=nvram,logical_block_size=4096,physical_block_size=4096 \
  -drive file=effaceable,format=raw,if=none,id=effaceable -device nvme-ns,drive=effaceable,bus=nvme-bus.0,nsid=6,nstype=6,logical_block_size=4096,physical_block_size=4096 \
  -drive file=panic_log,format=raw,if=none,id=panic_log -device nvme-ns,drive=panic_log,bus=nvme-bus.0,nsid=7,nstype=8,logical_block_size=4096,physical_block_size=4096 \
  2>Stderr.txt
