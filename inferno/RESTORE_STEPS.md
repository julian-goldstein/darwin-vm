# Inferno iPhone 11 — restore to SpringBoard (iOS 18.6.2, build 22G100)

Data dir (run everything from here): `/Users/jrg/src/inferno/fw`

## Already done (toolchain + prep)
- Emulator:        `/Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-aarch64`
- inferno-img:     `/Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-img`
- inferno-fs-patcher: `/Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-fs-patcher`
- SSS:             `/Users/jrg/src/SimulatedSigningServer/build/macosx/arm64/release/SimulatedSigningServer`
- idevicerestore (patched fork): `/Users/jrg/src/idevicerestore/src/idevicerestore`
- libimobiledevice stack: installed via brew
- 9 disks created here: root firmware syscfg ctrl_bits nvram effaceable panic_log sep_nvram sep_ssc
- IPSW: `iPhone12,1_18.6.2_22G100_Restore.ipsw`
- SEP firmware is ENCRYPTED → a SEP key is required.

## YOU must supply two Apple blobs (the manual routes these to you, not to automation)
1. **SEP ROM "Cebu-B1"** — save it in this folder as exactly `AppleSEPROM-Cebu-B1`.
   (From the SecureROM/SEPROM dumps collection the manual links. SEP ROM, NOT SecureROM.)
2. **SEP firmware IV+Key** for iPhone 11 / iOS 18.6.2 / build **22G100** — from The Apple Wiki.
   Concatenate IV then Key, no spaces. Call it `<IVKEY>` below.
   (Must match this exact build+device or the Secure Enclave won't boot.)

## Restore (three terminals)
    # Terminal A — emulator (starts in DFU because root is empty):
    ./run_inferno.sh

    # Terminal B — simulated signing server:
    /Users/jrg/src/SimulatedSigningServer/build/macosx/arm64/release/SimulatedSigningServer 127.0.0.1 8031

    # Bridge the emulated USB to the host with the VirtualHere client
    # (point it at localhost:8030), so idevicerestore can see the device.

    # Terminal C — restore (substitute <IVKEY>):
    /Users/jrg/src/idevicerestore/src/idevicerestore --erase -i 0x1122334455667788 \
      iPhone12,1_18.6.2_22G100_Restore.ipsw -s http://127.0.0.1:8031/ --sep-key <IVKEY> --dev-as-ap

Success prints "Status: Restore Finished / DONE / 100.0%" and the emulator closes itself.

## Filesystem patches (REQUIRED — without these the screen is black)
    /Users/jrg/src/inferno-ck/build/macosx/arm64/release/inferno-fs-patcher -d root

## Boot
    ./run_inferno.sh
Wait for restore stage 2 to finish → Setup Assistant hello screen → SpringBoard.

Device buttons are F1–F10 (F5=Side, F6=Home). Do NOT set a passcode or Erase-All (bricks it).
