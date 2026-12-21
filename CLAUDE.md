# esp32zx: ZX Spectrum 128K / +2 / +3 on the Makerfabs MaTouch ESP32-S3 7"

A ZX Spectrum (Z80 with the ULA's contention, ULA, AY, 128K/+3 paging; the
+3's uPD765, a Beta 128 with TR-DOS on the 128K and +2) on an ESP32-S3
board with a 1024x600 touch LCD. Bluetooth keyboard, tapes (TAP, TZX),
disks (DSK, TRD, SCL), snapshots (SNA, Z80), Interface 2 ROM cartridges, an LVGL setup screen, a web
page for images and live status. ESP-IDF v5.5.6, C.

The board side (tasks, LCD, touch, SD, WiFi, BLE, setup screen, web page,
console), the Z80 core (`components/z80`) and the uPD765
(`components/upd765`) are the shared library in `../esp32emu`, also used by
`../esp32ste`, `../esp32mac`, `../esp32cpc` (which shares the Z80 and the
uPD765), `../esp32cbm`, `../esp32xl`, `../esp32msx` (which shares the Z80)
and `../esp32gs`. See its CLAUDE.md for the runtime and the board-level
lessons; changes there need all eight projects built, for both boards.

## Hardware

Makerfabs MaTouch ESP32-S3 Parallel TFT with Touch 7", ESP32-S3-WROOM-1-N16R8
(16 MB flash, 8 MB octal PSRAM), 1024x600 RGB565 panel, GT911 touch, microSD,
MAX98357A amplifier. Pins: `../esp32emu/components/emu/include/emu/board.h`.
The native USB port is the console, `/dev/cu.usbmodem1101` on the user's Mac.

## Build, flash, debug

Build like the others (the shell's default Python environment doesn't match):

```sh
bash -c '. $IDF_PATH/export.sh >/dev/null 2>&1; \
  export IDF_PYTHON_ENV_PATH=/Users/robertlucencic/.espressif/tools/python/v5.5.6/venv; \
  export PATH=$IDF_PYTHON_ENV_PATH/bin:$PATH; \
  idf.py build && idf.py -p /dev/cu.usbmodem1101 -b 115200 app-flash'
```

- **Flash with `-b 115200`**: at the default 460800 the chip stopped
  responding twice while writing the app (2026-10-17); 115200 worked (the
  stub still writes at ~1.1 Mbit/s).
- `app-flash` writes only the app; `idf.py flash` also writes the ROMs in
  `roms/` (not in git) into 16 KB slots of the `zx_roms` partition: 128.rom
  at 0, plus2.rom at 2, plus3.rom at 4, trdos.rom at 8 (top `CMakeLists.txt`,
  `main/rom_store.c`). That partition overlaps the other machines' ROM
  partitions: switching the board needs a full `idf.py flash` there (and
  here). NVS (WiFi, BLE pairings) is shared.
- `../esp32emu/tools/emu_console.py PORT log N | screenshot F.png | lcd F.png | send "cmd" ... | info | reset`
  with the IDF venv's Python (`-I`). One touch per `send` call.
- `curl http://spectrum.local/api/status`; disks: see `../esp32emu/README.md`
  (drives 1 A:, 2 B:, 3 Tape, 4 Snapshot, 5 Cartridge).
- The web page's machine card (`status()`, `main/main.c`) shows the state
  now: the Z80's interrupt mode (IM 2's I), the ROM at $0000 (TR-DOS, all
  RAM), `$7FFD`/`$1FFD` and the banks, the screen shown and the border,
  the colours the attributes use as swatches and the FLASH cells, the AY's
  channels and the beeper (its changes in the last frame, counted in
  `audio.c`'s `beeper()`), the special keys, the joystick, the formats.
  The core's copies for it: `zx_get_status()`, `zx_get_sound()`,
  `zx_screen_colours()`. The whole reply has 4 KB (esp32emu's
  `STATUS_SIZE`); the rows' longest case is ~1.75 KB of it, measured on the
  host: keep them short.
- Flashing restarts the board and ends the user's session: say so first.

Console commands: the shared ones (`s` `L` `r` `F` `t` `i`, see
`emu/console.h`; `F <d> +` makes the model's kind of blank disk, or an
empty tape in drive 2) and the Spectrum's (`main/main.c`): `k <n>` tap key
number n (half-row * 8 + bit, 48 = ENTER, 56 = SPACE, 0 = CAPS SHIFT),
`K <n> 0|1`, `T <text>` type (`\n` = ENTER; after what's still being
typed, each key once the ROM has taken the last), `j <bits>` joystick, `P` tape
play/stop, `W` rewind, `R <model>` restart as 0 128K, 1 +2, 2 +3.

## M5Stack Tab5

The same code also builds for the M5Stack Tab5 (ESP32-P4, target esp32p4),
beside the MaTouch build, on `/dev/cu.usbmodem3101`:

```sh
bash -c '. $IDF_PATH/export.sh >/dev/null 2>&1; \
  export IDF_PYTHON_ENV_PATH=/Users/robertlucencic/.espressif/tools/python/v5.5.6/venv; \
  export PATH=$IDF_PYTHON_ENV_PATH/bin:$PATH; \
  idf.py -B build-tab5 -DIDF_TARGET=esp32p4 -DSDKCONFIG=$PWD/build-tab5/sdkconfig build && \
  idf.py -B build-tab5 -DIDF_TARGET=esp32p4 -DSDKCONFIG=$PWD/build-tab5/sdkconfig -p /dev/cu.usbmodem3101 flash'
```

- Its settings: this project's `sdkconfig.defaults`, then
  `../esp32emu/boards/m5stack_tab5/sdkconfig.defaults` (`CMakeLists.txt`),
  into `build-tab5/sdkconfig` (delete it and `reconfigure` after changing
  either). Board details and lessons: `../esp32emu/CLAUDE.md`, "The two
  boards".
- The Tab5 is shared by the projects like the MaTouch: after another
  project, a full `flash` (partition table and ROMs). The MaTouch build
  afterwards recompiles everything once (shared `managed_components/`).
- Measured on the Tab5 (2026-10-17): Spectrum 128 at its menu: 100%, core 1 18% busy; the picture 844x720. Sound on by default
  (ES8388); the console stays on USB.
- Not checked by eye yet: the picture on the panel itself (orientation),
  touch, sound, the Tab5 Keyboard's keys, Bluetooth pairing.

## Layout

| Path | What |
|---|---|
| `main/main.c` | The Spectrum as an `emu_machine_t`: memory, start, key map, joystick, drives, status, console |
| `main/rom_store.c` | ROMs from the `zx_roms` partition slots; one of the same name in the SD card's `zx/roms/` overrides it |
| `main/settings.c` | NVS `zx`: `model`, `joystick`, `tape_fast` |
| `components/zx/` | The Spectrum, platform independent (`include/zx.h`) |
| `components/zx/host/` | Host build: `zx_host` (see Testing) |
| `roms/` | `128.rom`, `plus2.rom`, `plus3.rom`, `trdos.rom` (see `roms/README.md`; not in git) |
| `partitions.csv` | nvs, phy, factory 8 MB, zx_roms 256K (type 0x40), storage |

## The core (`components/zx`)

- Z80: esp32emu's, `CONFIG_Z80_TIMING_TSTATES` + `CONFIG_Z80_CONTENTION`.
  Each memory access to a bank flagged in `z80_contended[]` waits
  `z80_contention[z80.t + offset]` (the table is 70908 + 512 bytes in
  PSRAM); offsets count 4 per opcode fetch and 3 per other access, not the
  internal cycles. I/O gets the time of the I/O cycle (start + 1) and adds
  its own wait through `z80.wait`.
- `zx.c`: paging (128K `$7FFD` A15=0 A1=0; +3 `$7FFD` A15-14=01, `$1FFD`
  A15-12=0001, all-RAM configs), contended banks (128K odd, +3 4-7), ROM
  writes into a sink, I/O decoding, the interrupt (36 T on the 128K, 32 on
  the +3; vector $FF), the frame loop: TR-DOS paging (in when an
  instruction starts at $3D00-$3DFF with the 48 BASIC ROM, out at $4000+),
  tape traps at $0556/$056B/$04C2 (48 BASIC ROM only), HALT skipped to the
  frame's end.
- `ula.c`: contention table (128K: 6,5,4,3,2,1,0,0 from T 14361; +3:
  1,0,7,6,5,4,3,2 from 14365), port contention (Fuse's rules: high byte in
  a contended bank, A0=0), floating bus (128K: bitmap/attribute bytes in
  the first 4 T of each 8), the picture: 352x300 RGB565, paper lines drawn
  at their start time from the screen bank then (cached: unchanged lines
  not redrawn), border changes recorded (time, colour) and drawn at frame
  end (two pixels per T), skipped when the border stayed one colour.
- `audio.c`: AY (render side as in the CPC, 7 ticks of 16 T per sample of
  112 T, 31669 Hz, mono), beeper and tape level as events averaged over each
  sample, DC filter.
- `tape.c`: TAP/TZX index, player as segments (each pulse flips the level
  at its start; pauses: an edge, 1 ms, then low; a stop or the end adds
  the closing edge), traps, loader detection, edge-loop acceleration (the
  ROM's LD-SAMPLE loop, 59 T-states a pass, or BleepLoad's with a NOP,
  58). CSW recordings ($18, since 2026-12-02): RLE or Z-RLE (zlib, a bare
  deflate stream too), each run a pulse, its T-states from the running
  total of samples x 3500000 / rate (TZX's unit, as every block); Z-RLE
  inflated as it plays through a window (the chip ROM's `tinfl`, 32 KB
  and its ~11 KB state in PSRAM while such a block plays; zlib on the
  host); it ends at the stored pulse count or where the data does. A
  standard block the trap loaded, followed by a pulse block: its pause
  plays in real time first, then any tones, pulses and pauses, and at the
  first data block's lead-in (a turbo block, or a tone with sync and data
  after it) the tape holds until a loader polls (1000 EAR reads a frame,
  or an edge loop acceleration knows), or 30 s; not once a loader has
  shown since the trap (the lessons).
- `beta.c`: WD1793 (types I-IV, no rotation timing except the index pulse:
  4 ms every 200 ms from the T-state clock, and a sector's pass, 12.5 ms:
  a READ/WRITE SECTOR byte not taken by then is lost data, the chip goes
  on, a write's rest zeros), TRD in memory as
  [cyl][side][sector] (one-sided images spread out), SCL turned into a TRD
  (read-only), writes by sector, FORMAT parsed from the raw track; and the
  `zx_disk_*` calls for both kinds of drive (by extension).
- `space.c`: the disks' free space for the web page (esp32emu's
  `diskspace`), worked out at insert, eject and flush: TR-DOS's system
  sector; +3DOS's directory by the disk specification (none: the +3's
  173K format) or, with &41/&C1 sector IDs, the CPC's formats.
- `snap.c`: SNA 48K/128K, Z80 v1-v3 (Pentagon, Scorpion ... refused);
  48K snapshots get `$7FFD` = $30 (+3: `$1FFD` = $04). A 128K SNA taken
  inside TR-DOS (its byte 49182) pages TR-DOS in (refused without a
  Beta 128: the +3). One without AY state (SNA, Z80 v1) resets the AY:
  loaded over a running machine, the last snapshot's tone played on.
- `input.c`: queue, matrix, typing (3 frames down, 3 up), joystick types.
- Interface 2 (`zx.c`, 2026-12-21): a 16 KB ROM cartridge (`.rom`, exactly
  16384 bytes) takes $0000-$3FFF over whichever ROM `$7FFD` selects, as the
  interface's ROMCS does, and starts at reset; on the 128 and +2 only (the
  +2A/+3 replaced ROMCS with ROM1OE/ROM2OE: it stays inserted, unmapped,
  and `main.c` refuses a new one there). While mapped: no tape traps, no
  TR-DOS (neither ROM is there), no snapshots (`snap.c` refuses). Its
  joystick ports are `input.c`'s Sinclair type. The drive takes `.rom`
  files in `zx/roms` that aren't the machine's own ROM names (both are 16
  KB: only the drive says which), and resets on insert and eject.

## Persistent state

- NVS `zx`: `model`, `joystick` (F11 cycles it), `tape_fast`. NVS
  `zxdisks`: `disk_a`..`disk_e` (A:, B:, tape, snapshot, cartridge).
- SD card: `zx/` (all images; made if missing), `zx/roms/` (overrides of
  the flashed ROMs, and Interface 2 cartridges).
  Until 2026-11-17 a shared `roms/`: esp32emu's `tools/sd_folders.ps1`
  moves an old card's files.
- A snapshot "in the drive" loads when inserted and again at every start.

## Memory budget (measured on the board)

- PSRAM: RAM 128 KB, ROM 64 KB, TR-DOS 16 KB, picture 211 KB, contention
  table 71 KB, at power-on; ~5.1 MB free while running.
- Internal RAM: ~77 KB free while running (min ~59 KB).
- Core 1: ~35% busy at the 128 menu, 54-56% in Exolon at 100% speed.

## Lessons

- **TR-DOS sends a stray WRITE TRACK ($F8)** when SAVE selects the drive:
  its seek helper ORs whatever is in B (the SAVE token) into the command. A
  real WD1793 ends a WRITE TRACK with LOST DATA, writing nothing, if no
  byte comes before the next index pulse; waiting for data hung TR-DOS.
- **A TR-DOS boot needs the 48 BASIC ROM behind it**: at reset with a disk
  in A:, TR-DOS is paged in and `$7FFD` = $10, else it leaves its ROM into
  the 128 editor and crashes.
- **TZX pauses start with an edge** (then 1 ms, then low), and a stop or
  the end of the tape ends the last pulse with an edge; a stopped tape
  leaves EAR at its last level (the Issue 3 EAR-out coupling only without a
  tape). Speedlock 2 and 4 failed on the last bit of each block until all
  three were right.
- **The LD-BYTES trap returns through the stack slot LD-BYTES pushed**
  ($053F normally): loaders that load over the stack (Turrican) put their
  own address there and expect the ROM's final RET to go to it.
- **The SAVE trap skips SA/LD-RET's BREAK test**: the key that answered
  "press any key" (SPACE) is still down when the save ends at once, and
  the ROM stopped with "D BREAK" between header and data.
- **Edge-loop acceleration only while the level is still the one the loop
  waits to change**, else B is counted up to the following edge and one
  edge is lost.
- **Loader detection**: a loader reads EAR >1000 times a frame, a game its
  keys a few dozen. The tape plays after 3 such frames while stopped, and
  pauses after 2 s without (when it started that way).
- In host scripts: NEW goes back to the start-up menu; the +3 waits for a
  key after a disk SAVE; give disk commands ~200 frames.
- **Typing waits for the ROM to take each key** (FLAGS bit 5, 23611: set by
  the interrupt's KEYBOARD with a new key in LAST-K, cleared by the editor
  taking it). The ROM holds one key: the 128 editor, busy with a line after
  ENTER or clearing a report, took none for longer than a key's 6 frames,
  the next overwrote it ("first key after a report lost", "20 P" of a
  second line gone). Up to a second a key; a game that reads the keyboard
  itself leaves the bit set: after one such second no more waiting till
  the ROM takes a key again.
- **A WD1793 sector doesn't wait for the CPU**: ZX-Masters' Chase H.Q.
  (TRD) sends a multiple READ SECTOR ($98) through TR-DOS's seek routine,
  which only waits for INTRQ and never reads a byte. Ours held DRQ until
  the data was taken, and it hung on a black screen. A real chip marks
  LOST DATA as each sector passes and carries on to the track's last
  sector: `check_lost_data()` (2026-12-02).
- **Speedlock +3 reads a weak sector five times** (Ocean's +3 disks,
  1987-88: Batman The Caped Crusader, Robocop): track 0's sector 2 has a
  CRC error and a second half that reads differently each time. A DSK
  holds one copy, and the loader hung on identical reads. esp32emu's
  uPD765 now gives that half fresh bytes on each read when track 0 says
  "SPEEDLOCK +3 DISC PROTECTION" (2026-12-02).
- **A trapped block's pause belongs to the loader after it**: Speedlock's
  BASIC block (Gutz: 9266 ms) leaves the loader seconds to decrypt
  itself before the first turbo pilot (about 1 s). The trap went on to
  that pilot at once, the loader missed it, and the tape played on to a
  black screen: about 50 of 166 TOSEC tapes (Speedlock 1-7, some
  BleepLoad, others) hung with fast loading, the default, and loaded
  without it. Now the loaded block's pause plays before a pulse block
  (not before a stop: Force Fighter LOADs during it and the tape then
  stopped). Found by loading Speedlock tapes as CSW, which plays every
  block in real time (2026-12-02).
- **A dump can lose the silence a loader needs**: Enduro Racer's
  [SpeedLock 7] decrypts its loader for 22 s after its 8 KB code block
  (bytecode run through the ROM calculator's routines, counting tape
  edges), but the dump has 5 ms of pause there, and the first two turbo
  blocks played past (a black screen, whatever the speed or ROM). Other
  dumps of that loader have 25 s of tones in that place (Hyper Sports, Out
  Run: "Decryption"), and with 30 s of silence put in, the dump loaded.
  Athena (both dumps), Road Runner [SpeedLock 4] and Bride of
  Frankenstein [a3] have that code and keep their tones, but end black
  too: Athena's decryption takes 854 frames (17.1 s) on the 128, its
  15.5 s of "decryption beeps" and 1.1 s pause about 815 before the first
  turbo block is gone. That's fixed work (the beeps as silence: 854 again;
  with 15% more silence it loads), and our timing isn't slow: every
  instruction's T-states are the documented ones (all pages checked,
  2026-12-03), 789 frames with no contention at all, and the internal
  cycles we don't contend would make a real 128 slower still. So their
  gaps are short too, or a real 128's contention is far below ours on
  this code (the calculator stack in bank 5: 7.8%). So after a trapped
  block the tape plays on through tones, pulses and pauses and holds at
  the first data block's lead-in until a loader polls (2026-12-03). Not at
  the tones themselves: Hyper Sports' and Out Run's decryption counts
  their edges, and held there (a first version), they, Phantom Club and
  Hybrid reset the machine. Not where a loader already polls: Power
  Drift's and Gutz's, or BleepLoad's accelerated loop (a few dozen reads
  a frame: the loop is what counts), and not once a loader has shown
  since the trap (The Great Escape's leader: its loader reads a playing
  tape below 1000 a frame, and stopped there, it hung). A tone block's
  end goes straight on to the next block inside the player: the hold is
  checked there (`next_segment()`), not between segments.
- **A 1989 loader in bank 3 fails on the 128 and +2 only**: Ninja
  Warriors' [SpeedLock 4] pages bank 3 in (`OUT (C)` to $7FFD, $13) and
  runs its loader there. Banks 1, 3, 5, 7 are contended on the 128 and +2,
  so each edge pass is slower, a "one" bit counts 28-29 passes where the
  loader wants over 30 (41 uncontended), and every block fails. The +2A
  and +3 contend banks 4-7: there (and in 48 BASIC, paging locked at bank
  0) it loads. Our missing internal-cycle contention makes the 128 faster
  in such code than a real one, not slower: a real 128 fails too. The
  host's `+3` loads it to the menu.
- **Acceleration's loop match took a NOP for RET cc**: the table's 0 at
  that place matched BleepLoad's `RRA; NOP` loop, counted at the ROM's 59
  T-states a pass instead of 58: pulses 1.7% short. (Hybrid's failures,
  blamed on this at first, are the game's own: the next lesson. Its "7 of
  7 start frames without acceleration" was one phase seven times, and
  "counting each pass's port contention fails more often" phase noise.)
- **Hybrid fails on a 128 in 128 mode, as a real one would**: BleepLoad
  leaves a stub in the printer buffer ($5B7E-$5B97: it clears the screen
  with an `LDIR` at $5B89), written as $65 at the end of Group 1 and
  decoded ($65 to $ED) about 38 frames later. In 128 mode (the Tape Loader:
  FLAGS bit 4 set) ROM 1's frame interrupt runs the 128's keypad scanner
  ($3938) every second frame, and its workspace is $5B88-$5B8A. With
  nothing in the keypad socket register 14's bit 5 reads 1 (as a real 128:
  255 with nothing connected), so it gives up on a keypad for 3 s at a
  time, counting $5B89 down. An interrupt between the stub's write and its
  decode (the loader enables them once a block) takes $65 to $64, the
  `LDIR` becomes `CALL PE,$3EB0`, and the machine resets. It depends only
  on where the tape falls in the frames: 8 of 20 phases fail without
  acceleration, 3 of 21 start frames with it; from 48 BASIC (the keypad
  scan off) 40 of 40 load (2026-12-03). Not changed: making it load in
  128 mode would take a keypad line a 128 doesn't have. Found with
  `ZX_WATCH=5B89`.
- **Some TR-DOS releases need a General Sound card** (port $BB, the
  Russian sound card, not emulated): ZX-Masters' Chase H.Q. ("This game
  only for 466K G.S.!!!!", both menu choices) and Zynaps (polls $BB at
  $C2E9). Not an emulator fault; Ocean's +3 Chase H.Q. runs.

## Testing

- **Debugger** (esp32emu's `components/emudbg`, the VS Code extension
  `../esp32emu-vscode`): the board serves it on port 6502;
  `ZX_DEBUG=<port> build/zx_host ...` serves it from the host build, which
  then runs in real time until killed. The CPUs (Z80), `where()`,
  the screen and typing are described in `components/zx/zx.c` (`emudbg_set_machine()`
  at every init).

- **Host build**: `make -C components/zx/host`, then
  `build/zx_host <128|plus2|plus3> [frames] [out.ppm]` (704x600). Options in
  `host_main.c`: `ZX_ROMS`, `ZX_DISKA/B`, `ZX_NEWDISK` (.dsk: +3, else TRD),
  `ZX_TAPE`, `ZX_NEWTAPE`, `ZX_TAPERENDER=<file>` (the tape's whole
  signal as the player makes it, a line a segment, and stop: no ROMs, no
  machine), `ZX_SLOW` (real-time tape), `ZX_SNAP` (at frame
  100), `ZX_JOY`, `ZX_SCRIPT` (lines `<frame> type <text> | key <n> 0|1 |
  joy <bits> | shot <ppm> | insert <d> <path> | eject <d> | tape
  <path>|play|stop|rewind | snap <path> | peek <hex> | dump <file> |
  reset`), `ZX_STATUS=<n>`, `ZX_TRACE=<pc>[:<n>]` + `ZX_TRACE_FRAME` +
  `ZX_RING=<n>` (the n instructions before), `ZX_WAV`, `ZX_QUIET`,
  `ZX_BETALOG` (WD1793 commands), `ZX_NOACCEL`, `ZX_PCLOG=<pc>` (a line
  of registers each time PC gets there: what a loader's routine gets),
  `ZX_WATCH=<addr>` (a line each time the byte changes: the values, the
  frame, the PC that wrote it). Script lines run in file
  order: keep them sorted by frame (a line before a later one waits for
  it: screenshots listed after the keys all came out at the last key's
  frame).
- **Interface 2** (`tools/cartcheck.py test build/zx_host roms`; `make
  <dir>` writes the fixtures; the host's `ZX_CART=<rom>` and the script's
  `cart <path>|eject`): a made cartridge that selects ROM 1 then ROM 0 and
  reads its own marker at $0100 each time, the border green when both did:
  the 128 and +2 run it from reset, a reset runs it again, eject brings the
  128's ROM back, inserted later it maps after the reset, the +3 doesn't
  map it, an 8 KB file is refused, a snapshot is refused over it (13
  checks). Mapping it only with ROM 1 selected fails 8; mapping it on the
  +3 fails the +3's. sdlzx (2026-12-21, headless): from the command line
  into Cartridge (the green border), `F 4` ejects to the 128's menu, `F 4
  <name>` back, the +3 its own menu with the web status "not seen".
- **TZX CSW blocks**: `make -C components/zx/host tapetest`
  (`tools/tzxcheck.py test`; `make <dir>` writes the fixtures): the same
  pulse train as $13 blocks, CSW RLE, Z-RLE and bare deflate (the four
  signals the same, through `ZX_TAPERENDER`); 44.1 kHz with 32-bit runs
  (no drift) and the block's pause; 87.5 kHz (the rate's third byte);
  blocks that break off (a count past the data, an escape cut, a Z-RLE
  stream cut or corrupt, a count below the data, compression type 3, a
  header cut): each plays what it has and the tape goes on; a long Z-RLE
  (120000 runs, many windows); with ROMs a BASIC program saved as CSW
  Z-RLE, loaded by the Tape Loader in real time (a poke and the border).
  Each of seven faults planted in turn fails its cases (drift, the
  escape, one window only, the count, a zlib header assumed, the rate's
  third byte, the block's pause). And the hold after a trapped block
  (`hold`): a program saved as standard blocks (5 ms of pause) waits 10 s,
  then loads CODE saved as $11 blocks with the ROM's timings; the same
  with 3 s of tones and pulses before the CODE (they play, then the tape
  holds); and a program that only waits, its tape held, then playing
  after 30 s (all fail without the hold; the second with the first
  version, which held only right after the trapped block). The TOSEC set has no CSW tape (one
  bad dump's garbage): `tzxcheck.py csw <tape> <out.tzx> <zx_host>`
  makes one from any tape through the player's own signal, stops kept.
  Tank (Speedlock 4) and Gutz (Speedlock 7) as 44.1 kHz Z-RLE load to
  the originals' pictures, pixel for pixel (host). On the Tab5
  (2026-12-02, through the ROM's `tinfl`): the BASIC fixture loads and
  runs (its red border); Gutz as CSW (841k runs) and the original with
  fast loading reach the host's pictures at frames 4000-16000, pixel for
  pixel (the original's countdown 2 pixels apart at 4000).
- **Tape survey** (`tools/tapesurvey.py`, 2026-12-02): 166 TOSEC tapes
  (every one tagged Speedlock 1-4, 7 or BleepLoad, 40 others), two host
  builds, the pictures they end on. Rerun after a change to the player
  or the timing, and look at the pairs that differ. The script presses
  the 128's Tape Loader. What failed there, and why (2026-12-02):
  - 48K loaders: the Speedlock 1 tapes (Hyper Sports, Match Day,
    Roland's Rat Race, Riddler's Den, Monopoly) end back at a menu,
    Tubaruba (BleepLoad) in its loader. They load from 48 BASIC
    (`LOAD ""`), as the 128's manual has it for some 48K software.
  - Back to the Future III ([128K][SpeedLock 7]): loads, plays, then
    asks for side B, which that dump doesn't have ("wrong block" as the
    tape plays on). Image Works' other dump loads to its menu.
  - Enduro Racer [a2]: a broken file (block 24's ID $2F); [a] and the
    plain dump are in play. Its [SpeedLock 7] dump lacks the silence its
    loader decrypts in: in play since the hold (2026-12-03, the lessons),
    from the Tape Loader and 48 BASIC; without fast loading it plays on
    and fails, as on a real deck.
  - Ninja Warriors [SpeedLock 4]: its loader runs in bank 3, contended on
    the 128 and +2: it loads on the +3 and from 48 BASIC (the lessons; the
    untagged dump, an unprotected re-save, loads on the 128).
  - Athena (both dumps), Road Runner [SpeedLock 4] and Bride of
    Frankenstein [a3] ended on a black screen (found 2026-12-03; the
    survey lists only pictures that differ): the same decrypting code,
    its "decryption beeps" over before it ends. Since the hold at the
    first lead-in they load (2026-12-03, the lessons), from the Tape
    Loader and 48 BASIC.
  - The hold's survey (2026-12-03), against the build before any hold:
    161 of 166 the same, the other five the ones it fixes (Enduro Racer,
    Athena twice, Road Runner, Bride of Frankenstein).
  - Hybrid (BleepLoad): fails in 128 mode at some phases of the tape
    against the frames, with or without acceleration, as on a real 128
    (its loader's stub against the 128's keypad scanner: the lessons);
    from 48 BASIC it loads. The other 15 BleepLoad tapes end alike at 4
    start frames.
  - The host commands: `tools/tapesurvey.py`; for 48 BASIC from the
    menu, three CAPS SHIFT+6 and ENTER (keys 0 and 36, then 48), then
    `type j""\n`.
- **Disk games** (TOSEC images, the user's Drive; host, 2026-12-02).
  Each reaches its checkpoint the same way every run. Host key numbers
  are half-row x 8 + bit: ENTER 48, SPACE 56, '0' 32, '1' 24, '2' 25.
  - +3 (DSK, the menu's Loader by ENTER at 200):
    - Batman The Caped Crusader (Speedlock +3): '1' at 1700 and 2700,
      '0' at 3000, SPACE at 3300; in the Batcave.
    - Robocop (Speedlock +3): '1' at 1300, 1600, 1900, SPACE held at
      2200; in play.
    - Rick Dangerous (fire is ENTER): ENTER at 1200 (the story), 1700;
      level 1 by ~1800.
    - Chase H.Q.: ENTER at 2000 (the options), '1' at 2300 (Sinclair
      joystick: gear is '0'), '0' at 2710; Stage 1's briefing.
  - TR-DOS (the 128 with a Beta 128):
    - Krakout (TRD, boots itself): '0' at 2400; in play (Game Over by
      3600, untouched).
    - Dizzy VII (SCL): `r"dizzy7"` + ENTER at 300, '1' at 2000 and
      2600; in play.
    - Flying Shark (SCL): `r"F.SHARK="` + ENTER at 300, SPACE at 1500
      (the intro), '2' at 2100 (Normal), '0' at 2710; in play by 3600.
    - Chase H.Q. and Zynaps (ZX-Masters, TRD): General Sound only (the
      lessons).
  - Saves: a blank +3 disk (`SAVE "test"`, reopened: `LOAD`, `LIST`);
    a blank TRD (`SAVE "hello"`, reopened: LIST shows it, 2543 sectors
    free); an SCL refuses ("Read Only Trk 5 sec 5", the image
    unchanged). A game disk is no place for one: Rick's has 0K free.
- **Snapshot fixtures**: `make -C components/zx/host snaptest`
  (`tools/snapcheck.py test`; `snapcheck.py make <dir>` writes them):
  made, not taken from software. Each RAM bank n has the marker 40h + n
  at 2000h, bank 5's screen blue paper, bank 7's green, and a program in
  bank 2 at 8000h puts the marker at E000h (the paged bank's) on the
  border; the Z80 v2/v3 ones play a tone on the AY's channel A. Checked:
  the screen shown, the border, `peek E000`, the recorded tone, 1FFDh.
  SNA 128K (bank 3, the shadow screen), Z80 v3 compressed (bank 6,
  shadow, 438 Hz), v2 (bank 4, the normal screen, 219 Hz), v3 on the +3
  (1FFDh = 04h, 292 Hz), v1 48K; and a snapshot without AY state after
  one with a tone (silent). Each part of `snap.c` taken out fails its
  cases (the shadow-screen bit, the AY registers, the AY reset).
- Verified on the host: all three models boot to their menus; 128 BASIC
  program, BORDER, BEEP (529 Hz, 0.19 s for `BEEP 0.2,12`); SAVE/LOAD
  through the traps and LOAD in real time; +3 SAVE/CAT/LOAD on a blank
  disk; TR-DOS boot, SAVE, LIST on a blank TRD; tapes: Cybernoid, Exolon,
  Nebulus (Hewson), Arkanoid (Speedlock 2), Renegade 128K (Speedlock 4)
  load and run; Turrican and Rainbow Islands load (long real-time loads,
  not watched to the end); snapshots: 48K SNA, Z80 v1 and v2; the 128K
  fixtures (`snaptest`, 2026-12-02).
- On the board: 128K menu at 100% speed; Exolon from a TZX uploaded through
  the web page, in game at 100%; +3 SAVE/CAT on a blank disk made with
  `F 0 +` (written back to the SD card); TR-DOS boot, SAVE, LIST; the Disks
  page (four drives in one row each), Insert lists by drive, a Z80 snapshot
  inserted from the setup screen. The 128K snapshot fixtures on the Tab5
  (2026-12-02): each inserted through the web API while running (the
  setup screen's Disks page calls the same `insert()`), the web page's
  Memory, Screen and Sound rows as expected (7FFD, the shadow screen,
  the border, the AY's tone), the pictures the host's pixel for pixel;
  a restart (`R 0`) with Z80 v3 still in the Snapshot drive loads it
  again; the +3 fixture on the +3 with 1FFDh = 04h. The board showed
  the AY playing on into a 48K snapshot: fixed (`snap.c`).
  Disk games on the Tab5 (2026-12-02), the host's keys at the host's
  frames (the console's `i` counts them from the restart): Batman (+3,
  Speedlock +3) in the Batcave at 3600 and 4500, Chase H.Q. (TRD, lost
  data) at its options then its G.S. line, Flying Shark (SCL) at its
  title and in play: the pictures the host's pixel for pixel, but for
  Shark in play (its key 2 frames later). Before such a run, eject the
  Snapshot drive (`DELETE /api/drive/4`): a snapshot left there loads at
  every start and took over each restart. Insert after restarting as the
  model (a .dsk only goes into a +3, a TRD into a 128), then restart
  again with it in A:.
- Not verified yet: sound on the speaker, a BLE keyboard on the Spectrum,
  the web page's drop area with ZIPs, a game's 128K snapshot (the
  fixtures are made ones), saves to a game's own disk (the ones here
  have no room).
- **Free disk space** (`space.c`): host, CAT's and LIST's own figures;
  Tab5 (2026-10-21): a blank TR-DOS disk 651264 (2544 sectors).

## Open items

- No 48K model, no clones, no Interface 1/Microdrive, no printer. Interface
  2 cartridges tried only with made ones (no dumps of Sinclair's), not on the boards.
- Contention without internal cycles; screen changes within a line show
  from the next line.
- No rotation timing in the floppy controllers; SCL read-only.
- Turbo loaders not built on the ROM's edge loop load in real time.

## README and GitHub

Public at `github.com/rlucencic/esp32zx` (pushed to `main`), with topics
and an About text like the siblings'.

## README images

In `docs/images/` (board screenshots doubled to 704x600 with a nearest
upscale; `screenshot` saves 352x300): `menu-128.png`, `plus3-cat.png`,
`trdos-catalogue.png`, `setup-disks.png` (the Disks page, no private data).

## Working with the user

- Expects changes built, flashed and checked on the board, then a short
  report of what was verified and what wasn't.
- Keep their private data (WiFi name, IP, SD card contents) out of anything
  meant for publishing. Screenshots: a new file each time, never over an
  existing one.
