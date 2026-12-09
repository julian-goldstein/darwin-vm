# vphone: booting a virtual iPhone on darwin-vm

Work toward getting an iPhone **screen** (ultimately SpringBoard) out of the
`darwin-vm` QEMU `-M darwin` machine — booting Apple's virtual-iPhone research
kernel, bringing up a full iOS install on a virtio disk, and driving it to
userspace.

> **No Apple firmware is committed.** The kernelcache, dyld shared cache, the
> 48 GB iOS disk image, trust caches, device trees, SPTM/TXM, and ramdisks live
> only under `firmware-vphone/` (gitignored). This tree holds the **tools,
> scripts, QEMU changes, and the patch definitions** needed to reproduce the
> work against your own firmware.

## Platform

- **Machine:** QEMU `-M darwin` (`qemu-sptm/hw/arm/darwin.c`) — a from-scratch
  virtual platform that boots iOS filesets: bootkc / device-tree / trust-cache /
  ramdisk / SPTM / TXM, with virtual SPTM/TXM at EL1.
- **Kernel:** `vphone600ap` research kernel (cloudOS 26.4 beta,
  `RELEASE_ARM64_VRESEARCH1`, xnu-12377). Draws the Apple logo to QEMU's
  paravirtual display via `apple-gfx-mmio`.
- **Devices:** GICv3, PL011 UART, PCIe/GPEX, the vmapple backdoor block
  interface (`bdif`, phys `0x30000000`/`0x30010000`), config region, AES, and
  `apple-gfx-mmio` paravirtual graphics.

## What boots today

- The research kernel boots on `-M darwin` and renders to the display.
- A no-sudo **root-shell ramdisk** (ad-hoc re-signed binaries + a merged trust
  cache; see `tools/merge_tc.py`).
- A full **iOS 26.4 (iPhone17,3, build 23E246)** install on a 48 GB virtio
  disk: OS+App cryptexes laid into `System/Cryptexes/{OS,App}` with the dyld
  shared cache in place, plus the ~8.6 GB system fs.
- From disk: the System volume mounts, `/sbin/launchd` runs, loads libSystem
  from the dyld cache ("hello from launchd", "Darwin Bootstrapper"), and runs
  the early boot tasks.

## The breakthrough: apfs volume publishing

For most of this effort the wall was that **apfs volumes never published as
IOKit media** — only the container (`disk1`) appeared, never `disk1s1`, so both
the kernel root mount (`container_rootmount: Can't find IOService for disk1s1`)
and every userspace volume tool (`mount`, `fsck`, data-protection via
`getBootContainer`) failed. This looked like a deep apfs/IOKit platform gap.

**It was a one-word QEMU device-flag bug.** Attaching the disk as
`vmapple-virtio-blk-pci,variant=root` makes the kernel claim it as the boot
device and **blocks the apfs content scheme** from probing it. Attaching the
disk as a plain **`virtio-blk-pci`** lets the content scheme run normally:

```
AppleAPFSContainerScheme → AppleAPFSMedia → System@1, Data@3, Preboot@4, Hardware@5, Update@6
```

All five volumes publish as real `AppleAPFSVolume` media with BSD names,
**before launchd**. `/dev/disk1s1,s3,s4,s5,s6` appear and
`mount_apfs /dev/disk1s1 /mnt` mounts the real iOS System volume (SpringBoard.app
and all). `vmapple-virtio-blk-pci` only accepts `variant=aux|root`; use a plain
`virtio-blk-pci` for any data disk.

## The remaining hurdle: root-ordering deadlock

The content scheme publishes volumes only **after the first root mount**
(`BSD root: md0`, *then* the volumes). So:

- `rd=disk1s1` waits for `disk1s1` before any root mount → it never publishes
  (the wait precedes the publish). Deadlock.
- The ramdisk-path hack (`rd=disk0`) mounts the container device directly and
  **holds `disk0`**, so the content scheme's probe fails
  (`AppleAPFSContainerScheme::probe fails`). Self-deadlock: `container_rootmount`
  holds the device it's waiting to see volumes on.

**Clean fix (native to this kernel):** boot `rd=md0` (a ramdisk — leaves `disk0`
free, volumes publish), then **pivot root to `disk1s1`**. XNU has no
`pivot_root`, but the kernel ships the exact machinery: `imageboot_mount_image`,
`CHAIN_PIVOT`, `pivotingToNormalOS` / `startingInBaseSystem`,
`kern.userspacerebootpurpose`, `root_pivot_occurred`
(`security.mac.acm.root_pivot_occurred`) — this is how iOS transitions from the
BaseSystem/recovery ramdisk to the installed OS. The ramdisk boot already
reaches a shell with `disk1s1` mountable; wiring up the pivot is the next step.

## Running the OS: the two remaining walls

To reach SpringBoard the 19 GB System volume has to actually run. Both obvious
routes hit hard kernel-level walls on this platform:

- **Root directly from the disk** → a self-deadlock (above): the apfs
  volume-enumeration worker and the boot thread's root-device wait form a lock
  cycle (lldb-confirmed: CPU goes fully idle). `-M darwin` is capped at 1 CPU.
- **Root from a RAM-disk (`md0`)** → the md device has a **32-bit size
  truncation**: a ≥4 GiB ramdisk's byte size wraps to a smaller/zero device
  size, so apfs's `nx_dev_init` rejects it (`device initialization failed: 22`).
  Isolated empirically: a 3.5 GB container boots; 28 GB and 48 GB (multiples of
  4 GiB → low 32 bits zero) fail. The loader writes the size as full u64
  (`set_adt_mmap`), so the truncation is kernel-side in the md/`memdev` setup
  from the `RAMDisk` ADT entry. The dyld cache alone is 5.9 GB, so the System
  can't be trimmed under 4 GB.

**File-backed ramdisk (landed in `qemu-sptm`):** `xnuboot_sptm.c` now maps the
`mmap`'d (MAP_PRIVATE COW) ramdisk buffer as a guest-RAM subregion overlapping
dram at `rd_base_phys` instead of copying it into anonymous RAM. Host RAM cost
drops to only the pages the guest touches (shell ramdisk: 0.6 GB RSS at
`-m 8G`). This makes large ramdisks cheap in RAM — but the kernel's 4 GiB md
truncation still caps the usable size, so full-OS-in-RAM needs that truncation
patched first. Note also `dram-size` comes from the DT `chosen/dram-size`
(default 8 GiB), not `-m`; a large ramdisk needs the DT value bumped and enough
headroom above the ramdisk (64 GiB dram cleared an early driver null-deref that
56 GiB did not).

Three routes forward, all substantial: (A) patch the md 4 GiB truncation → full
System in RAM (cleanest; truncation not yet located statically — needs kernel
symbols/KDK or dynamic tracing); (B) break the apfs enumeration/root-mount lock
cycle → disk-root directly; (C) chroot-pivot — boot a small (<4 GB) md0, let the
content scheme publish the disk's `disk1s1`/`disk1s3`, then a custom PID 1
mounts them and `chroot`/`exec`s the disk's launchd.


## Breakthrough: the chroot-pivot (full iOS boots, SpringBoard launches)

The disk-root deadlock and the 4 GiB md limit both block running the 19 GB System
directly. The working path: boot a **small (<4 GB) RAM-disk root** (so the apfs
content scheme publishes the disk's `disk1s1`=System and `disk1s3`=Data), and
replace the ramdisk's `/sbin/launchd` with a custom **PID 1** (`tools/pivinit.c`)
that mounts those volumes, mounts devfs (via the `mount(2)` syscall — the ramdisk
has no `mount_devfs` helper), `chroot`s into the System, and `exec`s the disk's
launchd. The full OS then runs from the disk while the kernel is rooted from RAM.

Build the init with `clang -arch arm64` + `xcrun vtool -set-build-version ios …`
(no iOS SDK needed) + ad-hoc `codesign`; add its cdhash to the merged trust cache.
Write edits onto the sealed System volume **from inside the guest** (which runs as
root; host-side `mount_apfs -o rw` is denied).

Walls cleared along the way: devfs in the chroot (else initproc can't open
`/dev/null`); and the **AMFI launch constraints** that SIGKILLed every service
(`parent has changed`, because the pivinit→launchd exec rewrites PID 1's image) —
fixed by stripping xpcproxy's embedded launch constraints
(`codesign --remove-signature; codesign -f -s -`) and writing it back in-guest.

Result: the real iOS boot runs — **68 distinct Apple daemons launch, SpringBoard
and backboardd start**, SIGKILLs drop 581→0.

### Remaining wall (not yet solved): TXM image4-nonce gap

The virtual EL1/GL2 TXM (Apple's real `txm` binary) refuses image4
nonce/anti-replay operations (`writing anti-replay state not supported in this
environment`; `AppleImage4: failed to read nonce slot data` / `magazine data
cannot be written`). A service spins on the refused op (TXM `selector 38 → err
42`, ~9000×/s), so backboardd/SpringBoard never finish and `apple-gfx` is never
driven — a QMP screendump shows QEMU's "Guest has not initialized the display
(yet)." placeholder. This is the SEP/secure-storage platform-fidelity gap that a
real-hardware-emulating stack (Virtualization.framework) avoids; fixing it is harder than it looks.

I fully reverse-engineered the TXM path: the GENTER call stubs (bootkc
`0x94f4780`/`0x94f47d4`), the TXM GL2 dispatch jump table (`txm` `0x1702b43c`,
indexed by selector-1), and **selector 38's handler (`txm 0x1702b068` → the
AP-nonce op `0x1702c3e0`/`0x17022b10`)**. Patching that handler to return
success (`txm 0x1702b080` → `mov x0,#0`) **does stop the loop (0 errors)** — but
the boot then panics `initproc failed to start — exit reason namespace 3
(CODESIGNING)` right after `AppleMobileApNonce::start`. So the AP nonce is
genuinely *consumed* by code-signing; faking it with no/zero data breaks launchd.
Before the patch, selector-38 *failing* was tolerated (code-sign fell back to the
trust cache) and launchd + 68 daemons ran — the loop is a separate consumer that
hard-retries the nonce. The clean fix therefore requires the nonce to be *real*:
**emulate SEP secure nonce storage** (the image4 anti-replay "magazines" that
fail `ENOENT`), which is a real new platform feature, not a one-line patch.

### Session 2 findings: code-sign wall cleared, loop isolated to the SEP gap

Two walls stood between "daemons run" and "SpringBoard renders". The first is now
**solved**; the second is pinned down precisely and confirmed to be the SEP gap.

**1. Code-signing (solved — SpringBoard now launches).** Once the AP-nonce loop was
worked around long enough, SpringBoard spawned (pid 7) but was killed after ~149 ms
with `OS_REASON_CODESIGNING` code `0x2` = `CODESIGNING_INVALID_PAGE` — a page whose
hash isn't trusted, in some framework/plugin it loads (its own cdhash and the whole
dyld shared cache were already in the trust cache). Fix: a **complete trust cache**
built from *every* Mach-O on the disk, not just the install's subset. `tools/build_trustcache.py`
walks the mounted System volume, parses each Mach-O's `LC_CODE_SIGNATURE` →
`CodeDirectory` → cdhash (sha256, 20-byte), and emits a v1 trust cache; merge it
with the existing `pivot3.tc` (union) → `big.tc` (4185 entries). With `big.tc` the
`INVALID_PAGE` kills vanish (0 codesigning panics) and SpringBoard + backboardd both
reach launch. The disk mounts read-only on the host via
`hdiutil attach -readonly -nomount <disk3.img>` then `mount_apfs -o rdonly /dev/diskNs1`
(host *rw* mount is still denied; ro works).

**2. The AP-nonce loop (pinned to the SEP gap).** With code-sign fixed, the sole
remaining blocker is the selector-38 retry loop CPU-starving the **single hardcoded
CPU** (`darwin.c mc->max_cpus = 1`; the GIC/AIC/timers/DT are all single-core — 2 CPUs
is a rewrite, not a tweak), so SpringBoard/backboardd sit at the `xpcproxy` spawn
stage. The loop is **strictly linear/infinite** (sampled 0.65M→1.46M→2.27M→3.07M
calls over 5 min, never plateauing) and begins exactly as the SpringBoard/backboardd
graphics stack launches — so a service in that essential stack polls the nonce.

QEMU emulates the GXF boundary host-side (`HELPER(genter)` as `EXCP_GENTER` in
`helper.c`, `HELPER(gexit)` in `tcg/translate-gxf.c`), giving a clean place to
inspect every kernel↔GL2 call with `cpu_memory_rw_debug`. Using it, the loop was
**cleanly identified**: at GENTER the kernel request sits at `x25` with the selector
word at `req[0]==38` and `req[1]==0x12`; legit nonce calls instead carry the selector
at `req[2]` behind a named `"com.apple.*"` header (`req[0]==2`), so `req[0]==38`
distinguishes them perfectly. But **stopping** the loop resisted every stateless
intercept tried:
- TXM binary patches keyed on `x24`/`x21`/`[x20+0x20]` all either miss the loop or
  also hit initproc's legit nonce call (same `x24=0x4000`, same `x21=0xfffffdf0`
  range) → `CODESIGNING` panic. `big.tc` does **not** rescue this — initproc's AMFI
  nonce call still requires `42`, not an error.
- A counter is blocked: the GL2 TXM context and the kernel's TXM-call dispatcher both
  run in a restricted MMU/physmap mode where kernel-VA `__DATA` writes fault
  (`Unexpected fault in kernel physical aperture`); GL2 has no writable scratch.
- Host-side result-flipping fails because the loop's stop-condition is **not** a plain
  status: the kernel request (`[x25]=38`) is *transformed* by the SPTM dispatcher into
  a different GL2-heap structure (the TXM handler's `x25` is the selector *value* 38,
  not a pointer; its request is `x20`, unrelated layout). The `42` appears only in the
  TXM's log string — not in `x19`/`x20`/`x22`/`x25` buffers, not in the kernel-side
  response buffers (all-zero at GEXIT, filled later), and not in the GEXIT registers
  (`x0=0x700000000`, `x1=1`). Zeroing `x1` at the loop's GEXIT did nothing.

Conclusion: the consumer is waiting for a *real* anti-replay nonce that only a SEP can
mint; there is no status code to spoof. This re-confirms the Session-1 verdict — the
fix is **SEP secure-nonce emulation**, now additionally bounded by: (a) code-sign is
no longer in the way (`big.tc`), and (b) the host-side GXF hook in QEMU is the right
injection point for a synthetic nonce response once its format is reverse-engineered.

### Session 2 BREAKTHROUGH: the AP-nonce loop is stopped — SpringBoard launches

The loop *was* stoppable after all, via a different discriminator than the ones above.
Logging every selector-38 call at GENTER (`req` = the kernel request at `x25`) showed:
a **retry** feeds the previous refusal back as `req[5]==0x2a` (42), while a **fresh**
call (initproc's, which tolerates 42) has `req[5]==0`. So the loop is exactly the
calls with `req[0]==38, req[1]==0x12, req[3]==5, req[5]==0x2a`, cleanly separable from
the legit nonce calls that code-sign needs. Returning success (x0=0) to those retries
ends the loop; returning it to a fresh call still breaks initproc (a zero nonce fails
code-sign cryptographically — big.tc does not substitute), so the discriminator is
essential.

Delivered as two pieces (`tools/patch_txm_loopgate.py` + the QEMU GXF commit):
- **QEMU host side** (`qemu-sptm` `target/arm/helper.c` GENTER, `tcg/translate-gxf.c`
  GEXIT): detect the retry signature and signal the TXM through **x28** — a register
  its selector-38 handler does not use. x28 is callee-saved and the kernel relies on
  it, so set it at GENTER and **restore it at GEXIT** (clobbering it un-restored
  kernel-data-aborts the txm dispatcher).
- **TXM binary patch**: selector-38 handler checks `w28==0xDEAD` → `mov x0,#0`
  (success, ends the poll); else the normal op (42).

Result: loop selector-38 calls drop from ~660k (and climbing) to ~20, **no CPU
starvation, no panic**; running services jump from ~13 to **~57**, and **SpringBoard
and backboardd now launch and execute** (SpringBoard reaches pid ≫7, runs ~150 ms).

### Remaining wall (new): SpringBoard code-sign INVALID_PAGE

With the loop gone, SpringBoard crash-loops with `OS_REASON_CODESIGNING` code `0x2`
(`CODESIGNING_EXIT_REASON_INVALID_PAGE`) after ~150 ms — a code page it loads fails
hash validation. It is **not** a trust-cache gap for its own binary or plugins (those
are in `big.tc`; the dyld shared cache is wholly trusted; a 166-plugin spot-check was
clean) and **not** a launch constraint (those log "not enforcing"). The kill does not
go through the obvious `cs_invalid_page` printf/`exit_with_reason` site
(`bootkc 0x8db6c9c` → `0x94fd2e8`), so the exact failing image still needs pinning
down — likely a framework re-signed inconsistently during install prep, or a lib that
fails library-validation as non-platform. Candidate fixes: find the image (dyld
`DYLD_PRINT_*`, or a reliable break on the actual codesigning-exit site) and re-sign /
add it; or patch the kernel's cs page-in enforcement to tolerate invalid pages. This
is the first wall *past* the nonce loop — real forward progress.

The Session-2 GXF *instrumentation* (register/memory tracing) was reverted; the
*gate* (GENTER/GEXIT x28 signalling via `cpu_memory_rw_debug`) is committed.

## Kernel patches

All against the `vphone600ap` bootkc (chained-fixup fileset kernelcache).
Applied with `tools/kpatch.py` (see below). Addresses are **static** vaddrs in
the apfs kext / bootkc; for the debug image add the deterministic slide
(`0x20000000` for `bootkc.debug`). The apfs kext `__TEXT_EXEC` is
`0x8ac81a0`–`0x8c0fcf0`. See `patches/bootkc_patches.json` for the manifest.

| # | Name | Static vaddr | Patch | Why |
|---|------|-------------|-------|-----|
| 1 | seal-check | `0x8b69e00` | `tbnz`→NOP | skip `apfs_vfsop_mount` "Rooting from the live fs of a sealed volume" panic |
| 2 | ARV-import gate | `0x8b079c8` | `cbz`→`b 0x8b07a8c` (`0x14000031`) | force past `import_iboot_forwarded_roothash` (no iBoot authenticator) |
| 3 | root-hash-auth | `0x8b618a0` / `0x8b618a4` | `mov w0,#0` (`0x52800000`) + `ret` (`0xd65f03c0`) | `is_root_hash_authentication_required` → false (unsealed volume) |
| 4 | rootvp panic | `0x9186b78` | `b 0x9186a10` (`0x17ffffa6`) | bypass the `bsd_init` rootvp-not-authenticated panic |
| 5 | ramdisk-path force | `0x8b1cb50` | `cbz`→NOP | *legacy hack* — forces `container_rootmount`'s boot-from-ramdisk path (needs `rd=disk0`). **Superseded by the plain-`virtio-blk-pci` fix**; keep only for the old disk-root hack. |

Patch images:
- `bootkc.patched` — all five patches (the disk-root hack boot).
- `bootkc.debug` — all patches **except** #5, so the real `container_rootmount`
  runs under lldb. Slides deterministically by `0x20000000`.

## Userspace patches (on `disk.img`)

Applied host-side after `fsck_apfs -y /dev/diskNs1; mount_apfs -o rw,noowners`.
Each patched binary is ad-hoc re-signed and its cdhash added to `ios.tc`. The
launchd boot-task runner enforces the program's **code-signing identity**, so
stubs must be signed with `-i <expected.identifier>`.

- **dyld cache**: symlink `/System/Library/Caches/com.apple.dyld` →
  `../../Cryptexes/OS/System/Library/Caches/com.apple.dyld` (fixes "no dyld
  cache").
- **fsck**: launchd only runs `/sbin/fsck` when root is read-only; patched
  launchd `0x49574` `tbz`→`b` to skip it.
- **data-protection**: `/usr/libexec/seputil` waits 60s for SEP then exits 60;
  replaced with a no-op `true` **signed `-i com.apple.seputil`**.
- **mount (phase-2)**: `/sbin/mount` `0x4278` `cbnz`→NOP. (This was the old
  wall; the real fix is the content-scheme publishing above, which gives
  `mount` the Data volume it needs.)
- exclaves-boot and mount-phase-1 pass as-is.

> Note: NOP'ing launchd's boot-task-failure panic (`0x49d38 bl`→NOP) does **not**
> cleanly continue — the handler is noreturn-expected and the boot hangs. Skip or
> stub each task instead.

## Tools

- `tools/kpatch.py` — homemade ARM64 xref / disassembler / patcher for the
  chained-fixup fileset kernelcache (stock objdump/ipsw can't reach the
  fileset's `__TEXT_EXEC`). String refs point at each string's **start**; it
  finds code refs by forward-scanning `ADRP`+`ADD`. Subcommands: `xref`, `dis`,
  `find`, `funcstart`, `patch`.
- `tools/merge_tc.py` — merges trust caches (v1: 24-byte header + 22-byte
  entries = 20-byte cdhash + hashType 2 + flags 0) so ad-hoc-signed stubs are
  trusted.
- `tools/build_trustcache.py <mounted-System> <out.tc>` — walks a mounted iOS
  volume, parses every Mach-O's `LC_CODE_SIGNATURE`/`CodeDirectory` to its
  sha256 cdhash, and writes a complete v1 trust cache. Union with the existing
  tc to make `big.tc`, which clears the `CODESIGNING_INVALID_PAGE` kills that
  stop SpringBoard loading its frameworks/plugins.
- `tools/patch_txm_loopgate.py <txm> <txm_out>` — patches the TXM selector-38
  handler to return success when `x28==0xDEAD` (the AP-nonce poll loop, as
  tagged by the QEMU GXF gate) and the normal refusal (42) otherwise, so the
  loop stops without faking the nonce for the code-sign path. Pairs with the
  `qemu-sptm` GENTER/GEXIT x28-signalling commit.
- `tools/xref.py` — standalone xref helper.

## Scripts (`firmware-vphone/`)

- `boot_disk.sh` — disk-root boot (`rd=disk0`, plain `virtio-blk-pci`,
  `launchd_unsecure_cache=1`).
- `boot_debug.sh` — debug boot (`bootkc.debug`, `rd=disk0`, `-S -gdb tcp::1234`,
  serial on terminal).
- `boot_debug_rd.sh` — ramdisk boot with disk attached + gdb stub.
- `boot_root.sh <rd>` / `boot_tmux.sh` — ramdisk demo / disk-root attempts.

## Debugging (lldb + QEMU gdb stub)

- `gdb-remote 1234`; use **hardware** breakpoints
  (`breakpoint set -H -a <runtime>`) — software bps fail under SPTM's
  write-protected kernel text.
- KASLR slide is **deterministic per image** (`bootkc.debug` = `0x20000000`);
  `slide=0` does *not* disable it. Runtime addr = static + slide. Compute the
  slide live by reading `$pc` and matching bytes in the on-disk image.
- PAC-authenticated `blraa` indirect vtable calls make static RE of the C++
  IOKit paths hard.

## Reproducing

1. Build QEMU: the `qemu-sptm` submodule on this `vphone` branch, config
   `aarch64-softmmu` with `configs/devices/aarch64-softmmu/vphone.mak`
   (`build-vphone/`).
2. Stage firmware under `firmware-vphone/` (not in git): bootkc, dtree, tc,
   ramdisk, SPTM, TXM, and the iOS disk image.
3. Apply the kernel patches: `tools/kpatch.py patch` per
   `patches/bootkc_patches.json`.
4. Apply the userspace patches host-side (see above) and rebuild `ios.tc` with
   `tools/merge_tc.py`.
5. Boot with a script above; attach the disk as **plain `virtio-blk-pci`**.
