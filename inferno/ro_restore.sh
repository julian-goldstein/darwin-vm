#!/bin/bash
export PATH=/opt/homebrew/bin:$PATH
cd /Users/jrg/src/inferno/fw
EMU=/Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-aarch64
IMG=/Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-img
IDR=/Users/jrg/src/idevicerestore/src/idevicerestore
CFG="$HOME/Library/Preferences/vhui Preferences"
SEPKEY=a28bda56f1cae707a631228213d75f593deeebccff6156a18b8319b5d9b253081d7574fe7a00e454e25514b4d1f11a73

pkill -f inferno-aarch64; pkill -i virtualhere; sleep 3
# ensure SSS up
if ! lsof -iTCP:8031 -sTCP:LISTEN >/dev/null 2>&1; then
  /Users/jrg/src/SimulatedSigningServer/build/macosx/arm64/release/SimulatedSigningServer 127.0.0.1 8031 > sss.log 2>&1 &
  sleep 2
fi
# write read-only config: server-wide auto-use ON, no conflicting per-device overrides
chmod 644 "$CFG" 2>/dev/null
cat > "$CFG" <<EOF
[Transport]
EasyFindId=NpEUzpJmTGkcJHfi8XrUAx
EasyFindPin=87h2E
[Settings]
ManualHubs=localhost:8030
[AutoShare]
INFERNO001=1
EOF
chmod 444 "$CFG"
for spec in "root 32G" "firmware 8M" "syscfg 128K" "ctrl_bits 8K" "nvram 8K" "effaceable 4K" "panic_log 1M" "sep_nvram 64K" "sep_ssc 128K"; do n=${spec% *}; s=${spec#* }; rm -f "$n"; $IMG create -f raw "$n" "$s" >/dev/null 2>&1; done

$EMU -M t8030,sep-rom=AppleSEPROM-Cebu-B1,kaslr-off=true -append "tlto_us=-1 mtxspin=-1 serial=3 wdt=-1" -smp 7 -m 4G -display none -serial file:restore_serial.txt \
  -drive file=sep_nvram,if=pflash,format=raw -drive file=sep_ssc,if=pflash,format=raw \
  -drive file=root,format=raw,if=none,id=root -device nvme-ns,drive=root,bus=nvme-bus.0,nsid=1,nstype=1,logical_block_size=4096,physical_block_size=4096 \
  -drive file=firmware,format=raw,if=none,id=firmware -device nvme-ns,drive=firmware,bus=nvme-bus.0,nsid=2,nstype=2,logical_block_size=4096,physical_block_size=4096 \
  -drive file=syscfg,format=raw,if=none,id=syscfg -device nvme-ns,drive=syscfg,bus=nvme-bus.0,nsid=3,nstype=3,logical_block_size=4096,physical_block_size=4096 \
  -drive file=ctrl_bits,format=raw,if=none,id=ctrl_bits -device nvme-ns,drive=ctrl_bits,bus=nvme-bus.0,nsid=4,nstype=4,logical_block_size=4096,physical_block_size=4096 \
  -drive file=nvram,if=none,format=raw,id=nvram -device apple-nvram,drive=nvram,bus=nvme-bus.0,nsid=5,nstype=5,id=nvram,logical_block_size=4096,physical_block_size=4096 \
  -drive file=effaceable,format=raw,if=none,id=effaceable -device nvme-ns,drive=effaceable,bus=nvme-bus.0,nsid=6,nstype=6,logical_block_size=4096,physical_block_size=4096 \
  -drive file=panic_log,format=raw,if=none,id=panic_log -device nvme-ns,drive=panic_log,bus=nvme-bus.0,nsid=7,nstype=8,logical_block_size=4096,physical_block_size=4096 \
  > restore_emu.log 2>&1 &
sleep 6
open -a VirtualHereUniversal
for i in $(seq 1 15); do sleep 3; irecovery -q 2>&1 | grep -q CPID && break; done
echo "CONFIG AFTER VH LAUNCH:"; grep INFERNO "$CFG"
echo "ATTACH: $(irecovery -q 2>&1 | grep CPID)"
echo "STARTING RESTORE $(date +%T)"
$IDR --erase -i 0x1122334455667788 iPhone12,1_18.6.2_22G100_Restore.ipsw -s http://127.0.0.1:8031/ --sep-key "$SEPKEY" --dev-as-ap > restore_ro.log 2>&1
sz=$(du -m root 2>/dev/null | cut -f1)
echo "RESULT: root=${sz}MB | $(tail -1 restore_ro.log)"
[ "${sz:-0}" -gt 800 ] && echo "=== SUCCESS ===" || echo "=== still failing; need the GUI click ==="