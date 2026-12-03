#!/usr/bin/env python3
"""TZX CSW blocks ($18) on the Spectrum's tape player: fixtures and checks.

    tzxcheck.py make <dir>                      write the fixtures
    tzxcheck.py test <zx_host> [<roms dir>]     make them in a temporary folder,
                                                check each through the host build
    tzxcheck.py csw <in.tzx|tap> <out.tzx> <zx_host> [<rate>]
                                                a tape as CSW blocks (Z-RLE, 44100 Hz
                                                unless given): the player's own signal,
                                                stops kept; for loading real tapes as CSW

The render checks need no ROMs: the host's ZX_TAPERENDER writes a tape's
whole signal as the player makes it (each segment's T-states and level).

- The same pulse train as $13 pulse blocks, as CSW RLE, as Z-RLE (zlib)
  and as a bare deflate stream, at 43750 Hz (80 T-states a sample exactly):
  the four signals the same.
- At 44100 Hz with runs of 1, 255, 256 and 70000 samples (the 32-bit
  escape): each pulse's T-states from the running total (no drift), the
  block's own pause after it. At 87500 Hz: a rate in all three bytes.
- Blocks that break off: a pulse count beyond the data, the data ending
  inside an escape, a Z-RLE stream cut short or corrupt, a count below
  the data, an unknown compression type, a block too short for its
  header. Each plays what it holds, and the tape goes on to the next
  block (a marker tone).
- A long Z-RLE recording (more runs than the board's 32 KB window).
- With ROMs: a BASIC program saved as CSW Z-RLE at 44100 Hz, loaded by the
  128's Tape Loader in real time; it pokes 123 into 32768 and sets a red
  border.
- With ROMs, the hold after a trapped block: a BASIC program (standard
  blocks, 5 ms of pause after it) waits 10 s (PAUSE 500), then loads CODE
  saved as turbo ($11) blocks with the ROM's timings, 123 into 32768, and
  sets a red border: the tape waits at the CODE header, which played past
  during the PAUSE before. The same with 3 s of tones and pulses between
  the program and the CODE ("decryption beeps": they play, then the tape
  waits). And one whose program only waits (PAUSE 0): the tape holds
  there, and plays after 30 s.
"""
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib

TZX_HZ = 3500000
MARKER = (1234, 7)                  # the tone after every fixture: pulse length, count
PAUSE_MS = 1000                     # the $20 pause before it
MS_T = 3547                         # the player's millisecond


# ---- TZX blocks ----

def tzx(*blocks):
    return b"ZXTape!\x1a\x01\x14" + b"".join(blocks)


def pulses13(lengths):
    out = b""
    for i in range(0, len(lengths), 255):
        part = lengths[i:i + 255]
        out += bytes([0x13, len(part)]) + b"".join(struct.pack("<H", n) for n in part)
    return out


def rle(samples):
    out = bytearray()
    for n in samples:
        out += bytes([n]) if 1 <= n <= 255 else b"\x00" + struct.pack("<I", n)
    return bytes(out)


def csw(samples, rate, kind="rle", pause=0, count=None, data=None, ctype=None):
    """A $18 block; kind rle, zlib or deflate (Z-RLE without zlib's header)"""
    if data is None:
        data = rle(samples)
        if kind == "zlib":
            data = zlib.compress(data, 9)
        elif kind == "deflate":
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            data = c.compress(data) + c.flush()
    if ctype is None:
        ctype = 1 if kind == "rle" else 2
    if count is None:
        count = len(samples)
    body = struct.pack("<H", pause) + struct.pack("<I", rate)[:3] + bytes([ctype]) + struct.pack("<I", count) + data
    return b"\x18" + struct.pack("<I", len(body)) + body


def pause20(ms):
    return b"\x20" + struct.pack("<H", ms)


def stop():
    return pause20(0)


def tone12(length, count):
    return b"\x12" + struct.pack("<HH", length, count)


def level2b(level):
    return b"\x2B" + struct.pack("<I", 1) + bytes([level])


def tail():
    return pause20(PAUSE_MS) + tone12(*MARKER)


# ---- The pulse trains ----

def train():
    """Short and long runs, at most 819 samples (65535 T-states at 80 a sample)"""
    rnd = random.Random(18)
    s = [1, 2, 3, 10, 27, 255, 256, 300, 819]
    s += [rnd.choice([8, 11, 21, 22, 27, 54, rnd.randint(1, 819)]) for _ in range(2000)]
    return s


def long_runs():
    rnd = random.Random(44)
    return [1, 255, 256, 70000, 2, 65536, 100000] + [rnd.randint(1, 400) for _ in range(300)]


def big_train():
    """More runs than the board's 32 KB window holds"""
    rnd = random.Random(32)
    return [rnd.choice([10, 19, 39, rnd.randint(1, 300)]) for _ in range(120000)]


def expected(samples, rate):
    """Each pulse's T-states, from the running total as the player works them out"""
    out, total, done = [], 0, 0
    for n in samples:
        total += n
        t = total * TZX_HZ // rate
        out.append(t - done)
        done = t
    return out


# ---- A BASIC program saved with the ROM's timings ----

def number(n):
    return str(n).encode() + bytes([0x0E, 0, 0, n & 0xFF, n >> 8, 0])


def basic_program():
    line10 = (bytes([0xE7]) + number(2) + b":" + bytes([0xF4]) + number(32768) + b"," + number(123) + b":" +
              bytes([0xF2]) + number(0) + b"\r")
    rnd = random.Random(20)
    line20 = bytes([0xEA]) + bytes(rnd.randint(0x20, 0x7E) for _ in range(3000)) + b"\r"
    prog = b""
    for num, body in ((10, line10), (20, line20)):
        prog += struct.pack(">H", num) + struct.pack("<H", len(body)) + body
    return prog


def checksum(b):
    x = 0
    for v in b:
        x ^= v
    return x


def rom_pulses(block):
    """The ROM's SAVE: pilot, sync, data (MSB first, two pulses a bit), in T-states"""
    out = [2168] * (8063 if block[0] < 0x80 else 3223) + [667, 735]
    for v in block:
        for bit in range(7, -1, -1):
            n = 1710 if (v >> bit) & 1 else 855
            out += [n, n]
    return out


def quantize(lengths, rate):
    """T-state pulses to whole samples, edge by edge (no drift)"""
    out, t, last = [], 0, 0
    for n in lengths:
        t += n
        s = round(t * rate / TZX_HZ)
        out.append(s - last)
        last = s
    return out


def basic_tape(rate=44100):
    prog = basic_program()
    header = bytes([0x00, 0x00]) + b"csw       " + struct.pack("<HHH", len(prog), 10, len(prog))
    header += bytes([checksum(header)])
    data = bytes([0xFF]) + prog
    data += bytes([checksum(data)])
    blocks = [csw(quantize(rom_pulses(b), rate), rate, "zlib", pause=1000) for b in (header, data)]
    return tzx(*blocks)


def std10(block, pause):
    """A $10 block"""
    return b"\x10" + struct.pack("<HH", pause, len(block)) + block


def rom11(block, pause=1000):
    """A $11 block with the ROM's timings (the trap takes only $10 blocks)"""
    pilot = 8063 if block[0] < 0x80 else 3223
    return (b"\x11" + struct.pack("<HHHHHHBH", 2168, 667, 735, 855, 1710, pilot, 8, pause) +
            struct.pack("<I", len(block))[:3] + block)


def tape_blocks(kind, name, data, p1, p2):
    """A header and its data block (kind 0 a program: p1 its line; 3 CODE: p1 its start)"""
    header = bytes([0x00, kind]) + name.encode().ljust(10) + struct.pack("<HHH", len(data), p1, p2)
    header += bytes([checksum(header)])
    body = bytes([0xFF]) + data
    return header, body + bytes([checksum(body)])


def hold_tape(wait, beeps=False):
    """A program trapped (5 ms of pause after it), then CODE as turbo blocks
    (beeps: 3 s of tones and pulses before them, no pilot the ROM takes)"""
    if wait:
        line = (bytes([0xF2]) + number(500) + b":" + bytes([0xEF]) + b'""' + bytes([0xAF]) + b":" +
                bytes([0xE7]) + number(2) + b":" + bytes([0xF2]) + number(0) + b"\r")
    else:
        line = bytes([0xF2]) + number(0) + b"\r"
    prog = struct.pack(">H", 10) + struct.pack("<H", len(line)) + line
    ph, pd = tape_blocks(0, "hold", prog, 10, len(prog))
    ch, cd = tape_blocks(3, "code", bytes([123]), 32768, 32768)
    # a tone after it (1000 T-states, 34 s: no pilot the ROM takes), so that
    # the tape still plays at the LOAD: one that ended (the ROM's loader races
    # through a pause with fast loading) starts again from the beginning,
    # where the LOAD finds the CODE anyway
    between = tone12(1000, 10000) + pulses13([4550, 15925, 25900]) + tone12(950, 500) if beeps else b""
    return tzx(std10(ph, 5), std10(pd, 5), between, rom11(ch), rom11(cd), tone12(1000, 60000), tone12(1000, 60000))


# ---- The fixtures ----

def fixtures():
    t, lr, bt = train(), long_runs(), big_train()
    t80 = [n * 80 for n in t]
    rnd = random.Random(7)
    z = zlib.compress(rle(t), 9)
    garbage = bytes([0x78, 0xDA]) + bytes(rnd.randint(0, 255) for _ in range(500))
    short = b"\x18" + struct.pack("<I", 5) + bytes(5)      # a header cut after its rate
    return {
        # name: (tape, the pulses expected before the tail, the T-states after them)
        "pulses13": (tzx(pulses13(t80), tail()), t80, []),
        "csw-rle": (tzx(csw(t, 43750, "rle"), tail()), t80, []),
        "csw-zlib": (tzx(csw(t, 43750, "zlib"), tail()), t80, []),
        "csw-deflate": (tzx(csw(t, 43750, "deflate"), tail()), t80, []),
        "csw-44k": (tzx(csw(lr, 44100, "zlib", pause=50), tail()), expected(lr, 44100), [MS_T, 49 * MS_T]),
        "csw-87k": (tzx(csw(t, 87500, "rle"), tail()), [n * 40 for n in t], []),     # the rate's third byte
        "count-over": (tzx(csw(t[:10], 43750, "rle", count=100), tail()), t80[:10], []),
        "count-under": (tzx(csw(t[:10], 43750, "rle", count=5), tail()), t80[:5], []),
        "cut-escape": (tzx(csw(None, 43750, data=rle([5, 6]) + b"\x00\x10\x27", ctype=1, count=3), tail()),
                       [400, 480], []),
        "cut-zlib": (tzx(csw(t, 43750, data=z[:len(z) // 2], ctype=2), tail()), None, []),
        "corrupt-zlib": (tzx(csw(t, 43750, data=garbage, ctype=2), tail()), "any", []),
        "type-3": (tzx(csw(t[:10], 43750, ctype=3), tail()), [], []),
        "too-short": (tzx(short, tail()), [], []),
        "big-zlib": (tzx(csw(bt, 43750, "zlib"), tail()), [n * 80 for n in bt], []),
    }


def make(out):
    os.makedirs(out, exist_ok=True)
    files = {name + ".tzx": tape for name, (tape, _, _) in fixtures().items()}
    files["load.tzx"] = basic_tape()
    files["hold.tzx"] = hold_tape(True)
    files["hold-beeps.tzx"] = hold_tape(True, True)
    files["hold-wait.tzx"] = hold_tape(False)
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    return files


# ---- The checks ----

def render(host, tape, tmp):
    out = os.path.join(tmp, os.path.basename(tape) + ".txt")
    subprocess.run([host, "128"], env=dict(os.environ, ZX_TAPE=tape, ZX_TAPERENDER=out),
                   check=True, capture_output=True)
    segs = []
    with open(out) as f:
        for line in f:
            if line.strip() == "stop":
                segs.append(("stop", None))
            else:
                n, level = line.split()
                segs.append((int(n), int(level)))
    return segs


def split_tail(segs):
    """The block's own segments, before the $20 pause and the marker tone"""
    n, count = MARKER
    want = [n] * count
    if len(segs) < count + 2 or [s[0] for s in segs[-count:]] != want:
        return None
    pause = segs[-count - 2:-count]
    if pause[0][0] != MS_T or pause[1] != ((PAUSE_MS - 1) * MS_T, 0):
        return None
    return segs[:-count - 2]


def check_render(host, tmp, name, tape, pulses, after):
    path = os.path.join(tmp, name + ".tzx")
    with open(path, "wb") as f:
        f.write(tape)
    segs = split_tail(render(host, path, tmp))
    if segs is None:
        return "the tape didn't go on to the next block (the pause and the marker tone)", 0
    lengths = [s[0] for s in segs]
    levels = [s[1] for s in segs]
    if pulses == "any":
        return None, len(lengths)       # whatever it inflated to: the tape went on
    if pulses is None:
        # broken streams: some first part of the train, nothing else
        t80 = [n * 80 for n in train()]
        k = len(lengths)
        if lengths != t80[:k] or k >= len(t80):
            return f"{k} pulses, not a first part of the train", k
        return None, k
    want = pulses + after
    if lengths != want:
        first = next((i for i, (a, b) in enumerate(zip(lengths, want)) if a != b), min(len(lengths), len(want)))
        return f"{len(lengths)} segments, {len(want)} expected; first difference at {first}", len(lengths)
    pulse_levels = levels[:len(pulses)]
    if any(a == b for a, b in zip(pulse_levels, pulse_levels[1:])):
        return "pulses without an edge between them", len(lengths)
    return None, len(pulses)


def check_load(host, roms, tmp):
    tape = os.path.join(tmp, "load.tzx")
    with open(tape, "wb") as f:
        f.write(basic_tape())
    script = os.path.join(tmp, "load.txt")
    shot = os.path.join(tmp, "load.ppm")
    with open(script, "w") as f:
        f.write("150 type \\n\n2400 peek 8000\n")
    env = dict(os.environ, ZX_TAPE=tape, ZX_SCRIPT=script)
    if roms:
        env["ZX_ROMS"] = roms
    out = subprocess.run([host, "128", "2500", shot], env=env, capture_output=True, text=True).stdout
    problems = []
    if "$8000 = $7B" not in out:
        problems.append("32768 isn't 123: " + " / ".join(l for l in out.splitlines() if "8000" in l))
    with open(shot, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    border = tuple(parts[3][(8 * int(parts[1].split()[0]) + 8) * 3:][:3])
    if not (border[0] > 100 and border[1] < 100 and border[2] < 100):
        problems.append(f"border {border}, not red")
    tapeline = next((l for l in out.splitlines() if l.startswith("tape:")), "")
    return problems, tapeline


def check_hold(host, roms, tmp):
    """The program's CODE loaded after its PAUSE; the waiting one's tape held, then playing"""
    problems = []
    for wait, beeps in ((True, False), (True, True), (False, False)):
        tape = os.path.join(tmp, f"hold-{int(wait)}{int(beeps)}.tzx")
        with open(tape, "wb") as f:
            f.write(hold_tape(wait, beeps))
        script = os.path.join(tmp, "hold.txt")
        shot = os.path.join(tmp, "hold.ppm")
        with open(script, "w") as f:
            f.write("150 type \\n\n1400 peek 8000\n")
        env = dict(os.environ, ZX_TAPE=tape, ZX_SCRIPT=script, ZX_STATUS="100")
        if roms:
            env["ZX_ROMS"] = roms
        frames = "1500" if wait else "1900"
        out = subprocess.run([host, "128", frames, shot], env=env, capture_output=True, text=True).stdout
        status = {int(l.split()[1].rstrip(":")): l for l in out.splitlines() if l.startswith("frame ")}
        if wait:
            if "$8000 = $7B" not in out:
                problems.append(f"CODE not loaded after the PAUSE{' and the beeps' if beeps else ''}: " +
                                " / ".join(l for l in out.splitlines() if "8000" in l))
            with open(shot, "rb") as f:
                data = f.read()
            parts = data.split(b"\n", 3)
            border = tuple(parts[3][(8 * int(parts[1].split()[0]) + 8) * 3:][:3])
            if not (border[0] > 100 and border[1] < 100 and border[2] < 100):
                problems.append(f"border {border}, not red")
        else:
            # trapped at ~160: held at 1600 (the 30 s not up), playing by 1800
            if "playing" in status.get(1600, "playing") or "playing" not in status.get(1800, ""):
                problems.append("the waiting program's tape: " + status.get(1600, "?") + " / " + status.get(1800, "?"))
    return problems


def test(host, roms):
    host = os.path.abspath(host)
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, (tape, pulses, after) in fixtures().items():
            problem, n = check_render(host, tmp, name, tape, pulses, after)
            print(f"{name:12s} {'ok' if not problem else 'FAILED: ' + problem}  ({n} pulses)")
            failures += bool(problem)
        # the four forms of the same train, segment for segment
        same = [render(host, os.path.join(tmp, n + ".tzx"), tmp) for n in
                ("pulses13", "csw-rle", "csw-zlib", "csw-deflate")]
        ok = all(s == same[0] for s in same)
        print(f"{'same-signal':12s} {'ok' if ok else 'FAILED: the four forms differ'}  ($13, RLE, zlib, deflate)")
        failures += not ok
        if roms is not None:
            problems, tapeline = check_load(host, roms, tmp)
            print(f"{'load':12s} {'ok' if not problems else 'FAILED: ' + '; '.join(problems)}  ({tapeline})")
            failures += bool(problems)
            problems = check_hold(host, roms, tmp)
            print(f"{'hold':12s} {'ok' if not problems else 'FAILED: ' + '; '.join(problems)}  "
                  "(a trapped program's turbo CODE after a 10 s PAUSE, after beeps too; 30 s without a loader)")
            failures += bool(problems)
    return failures


# ---- A tape as CSW ----

def to_csw(src, dst, host, rate):
    with tempfile.TemporaryDirectory() as tmp:
        segs = render(os.path.abspath(host), os.path.abspath(src), tmp)
    blocks, runs, level, run = [], [], None, 0
    first_level = None

    def flush():
        nonlocal runs, first_level
        if runs:
            # each pulse begins with an edge: the level before the first one (a
            # stop leaves it toggled) set to the other
            blocks.append(level2b(1 - first_level))
            blocks.append(csw(quantize(runs, rate), rate, "zlib"))
        runs, first_level = [], None

    for n, lv in segs:
        if n == "stop":
            if run:
                runs.append(run)
            run, level = 0, None
            flush()
            blocks.append(stop())
            continue
        if lv == level:
            run += n
            continue
        if run:
            runs.append(run)
        if first_level is None:
            first_level = lv
        level, run = lv, n
    if run:
        runs.append(run)
    flush()
    with open(dst, "wb") as f:
        f.write(tzx(*blocks))
    pulses = sum(1 for n, _ in segs if n != "stop")
    print(f"{dst}: {len(blocks)} blocks from {pulses} segments, {os.path.getsize(dst)} bytes")


def main(argv):
    if len(argv) >= 3 and argv[1] == "make":
        for name in make(argv[2]):
            print(os.path.join(argv[2], name))
        return 0
    if len(argv) >= 3 and argv[1] == "test":
        return 1 if test(argv[2], argv[3] if len(argv) > 3 else None) else 0
    if len(argv) >= 5 and argv[1] == "csw":
        to_csw(argv[2], argv[3], argv[4], int(argv[5]) if len(argv) > 5 else 44100)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
