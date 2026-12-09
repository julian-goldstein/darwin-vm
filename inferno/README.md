# Inferno: a working, agent-controllable iPhone (iOS 18.6.2)

A from-scratch run of ChefKiss **Inferno** (fork of QEMU-t8030) that restores and boots
**iOS 18.6.2** on an emulated **iPhone 11 (t8030)** all the way to **SpringBoard**, with
full **agent control** (inject touch + capture the screen over QMP).

This is the path that worked after the `darwin-vm` (`-M darwin`, vphone research kernel)
approach hit the SEP anti-replay / TXM selector-38 wall. Inferno emulates the real SEP
(SEP ROM + SEP firmware), which clears that wall.

## Result
- Real `idevicerestore` of a retail IPSW → APFS filesystem written (≈11 GB) → "Restore Finished".
- Boots: Apple logo → first-boot/stage-2 → **SpringBoard**, apps, **real multitouch**.
- Agent control: `qmp_touch.py` taps/swipes and screenshots the framebuffer over QMP.
- **Not working: internet.** The reverse-tether USB-ethernet (CDC-NCM) carrier never
  comes up through **VirtualHere on macOS**, and iOS 18's launchd won't spawn added
  daemons from the modified cache, so it can't be forced device-side either. The fix is
  **Linux** (`usbip` + kernel CDC-NCM + `usbmuxd USBMUXD_DEFAULT_DEVICE_MODE=3`), where the
  manual's reverse-tethering works natively. See `../inferno-linux/` (WIP).

## Toolchain (built on macOS/arm64)
- Emulator + helpers via **xmake** from `git.chefkiss.dev/AppleHax/Inferno`
  (`inferno-aarch64`, `inferno-img`, `inferno-fs-patcher`). Build gotcha: Homebrew
  `python@3.14` has a broken `pyexpat` — shim `python3`→`python3.13` and
  `rm -rf ~/.xmake/cache` before `xmake f -c -m release --qom_cast_debug=n -y && xmake -y`.
- **SimulatedSigningServer** (`git.chefkiss.dev/AppleHax/SimulatedSigningServer`) — mimics
  Apple's Tatsu; the emulator patches out the kernel's signing checks.
- **Patched idevicerestore** (`github.com/VisualEhrmanntraut/idevicerestore`) + libimobiledevice.
- Blobs the user supplies: SEP ROM **Cebu-B1** (securerom.fun), and the SEP firmware IV+Key
  for the exact build via `ipsw download keys --device iPhone12,1 --build <BUILD>`.

## Restore flow (see RESTORE_STEPS.md)
1. `inferno-img create` the 9 raw disks; download the IPSW.
2. Run emulator (DFU) + SSS + VirtualHere bridge (localhost:8030).
3. `idevicerestore --erase -i 0x1122334455667788 <ipsw> -s http://127.0.0.1:8031/ --sep-key <IVKEY> --dev-as-ap`.
4. `inferno-fs-patcher -d root` (software-rendering patches — **mandatory**, else black screen).
5. Boot → SpringBoard.

### The VirtualHere gotcha (why restores kept failing)
The device re-enumerates (DFU→recovery→restore-ramdisk) with a **different USB address**
each time; only **server-wide auto-use** catches them all. That is `INFERNO001=1` in
`~/Library/Preferences/vhui Preferences` `[AutoShare]`, but VirtualHere rewrites the file
to `0` on launch — so you must **write `INFERNO001=1` and relaunch VirtualHere with
`pkill -9`** (plain `pkill`+`open` only re-focuses the old process) before each attempt.
`restore_loop.sh` automates this and retries through the intermittent `-256` USB jank.

## Files
- `qmp_touch.py` — agent control over QMP: `shot` (screenshot), `tap X Y`, `swipe …`, `home`.
  Boot the emulator with `-qmp unix:/tmp/inferno_qmp.sock,server=on,wait=off`.
- `run_inferno.sh` — full `-M t8030,sep-rom=…,kaslr-off=true` launcher (fill in paths).
- `ro_restore.sh` / `restore_loop.sh` — the auto-use-all restore loop.
- `nat.plist` — macOS Internet Sharing NAT config for reverse-tether (host side only;
  insufficient on macOS, see network note above).
- `netup.sh` — device-side DHCP-up boot script (does **not** run on iOS 18 — kept as a record).
- `RESTORE_STEPS.md` — the concrete step-by-step.

The emulator binary, SEP ROM, SEP key, IPSW, and the 9 disk images are **not** checked in
(large and/or copyrighted).
