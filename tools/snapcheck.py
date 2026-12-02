#!/usr/bin/env python3
"""128K snapshot fixtures for the Spectrum, and a check of them on the host.

    snapcheck.py make <dir>                     write the fixtures
    snapcheck.py test <zx_host> [<roms dir>]    make them in a temporary folder,
                                                run each on the host build, check

The fixtures are made here, not taken from software: every RAM bank n holds
the marker 40h + n at offset 2000h, bank 5's screen is blue paper and bank
7's (the shadow screen) green, and a program in bank 2 at 8000h reads the
marker at E000h (the bank paged at C000h), puts its low three bits on the
border and stops (DI, JR $). So the picture says which screen is shown and
which bank is paged; `peek E000` the marker; the Z80 formats also carry AY
registers playing a steady tone on channel A, the recorded sound's pitch.

Each case: the file, the model, what the picture and the sound must be.
Checked: SNA 48K/128K paging, Z80 v1 (48K, compressed), v2 (128K), v3
(128K compressed; +3 with port 1FFDh), the AY registers of v2/v3, and a
snapshot without AY state after one with a tone (silent).
"""
import os
import struct
import subprocess
import sys
import tempfile
import wave

AY_CLOCK = 1773450                  # the 128's AY: the CPU's 3.5469 MHz / 2
PROGRAM = bytes([0xF3,              # DI
                 0x3A, 0x00, 0xE0,  # LD A,(E000h)
                 0xE6, 0x07,        # AND 7
                 0xD3, 0xFE,        # OUT (FEh),A
                 0x18, 0xFE])       # JR $
BLUE, GREEN = 1, 4                  # paper colours: bank 5's screen, bank 7's


def banks():
    """The eight 16 KB RAM banks"""
    out = []
    for n in range(8):
        b = bytearray(0x4000)
        for i in range(0x4000):
            b[i] = (i * 7 + n * 13) & 0xFF      # something to compress badly
        b[0x2000:0x2100] = bytes([0x40 + n]) * 0x100
        if n in (5, 7):
            b[0:0x1800] = bytes(0x1800)         # no ink
            b[0x1800:0x1B00] = bytes([(BLUE if n == 5 else GREEN) << 3]) * 0x300
        if n == 2:
            b[0:len(PROGRAM)] = PROGRAM
        out.append(bytes(b))
    return out


def compress(data):
    """Z80 compression: runs of 5 or more, and any ED ED, as ED ED n b"""
    out = bytearray()
    i = 0
    while i < len(data):
        b = data[i]
        n = 1
        while i + n < len(data) and data[i + n] == b and n < 255:
            n += 1
        if n >= 5 or (b == 0xED and n >= 2):
            out += bytes([0xED, 0xED, n, b])
            i += n
        elif b == 0xED:
            # a lone ED: the byte after it goes out as it is
            out.append(0xED)
            i += 1
            if i < len(data):
                out.append(data[i])
                i += 1
        else:
            out.append(b)
            i += 1
    return bytes(out)


def regs(pc=0x8000, sp=0x9000, border=0):
    return dict(a=0, f=0, bc=0, de=0, hl=0, ix=0, iy=0, i=0x3F, r=0, sp=sp, pc=pc,
                iff=0, im=1, border=border)


def sna(bank_list, p7ffd):
    r = regs()
    head = struct.pack("<BHHHHHHHHHBBHHBB", r["i"], 0, 0, 0, 0, r["hl"], r["de"], r["bc"], r["iy"], r["ix"],
                       r["iff"] << 2, r["r"], (r["a"] << 8) | r["f"], r["sp"], r["im"], r["border"])
    paged = p7ffd & 7
    data = head + bank_list[5] + bank_list[2] + bank_list[paged]
    data += struct.pack("<HBB", r["pc"], p7ffd, 0)
    for n in range(8):
        if n not in (5, 2, paged):
            data += bank_list[n]
    return data


def z80_header(pc_in_header):
    r = regs()
    flags = (r["border"] << 1) | ((r["r"] >> 7) & 1)
    return struct.pack("<BBHHHHBBBHHHHBBHHBBB", r["a"], r["f"], r["bc"], r["hl"], pc_in_header, r["sp"], r["i"],
                       r["r"] & 0x7F, flags, r["de"], 0, 0, 0, 0, 0, r["iy"], r["ix"], r["iff"], r["iff"], r["im"])


def ay_tone(period):
    """AY registers: channel A at `period`, tone only, full volume"""
    reg = bytearray(16)
    reg[0], reg[1] = period & 0xFF, period >> 8
    reg[7] = 0x3E                   # tone A on; the rest off; port A as input
    reg[8] = 15
    return bytes(reg)


def z80_v1_48k(bank_list):
    """48K, version 1, compressed (flags bit 5): $4000-$FFFF = banks 5, 2, 0"""
    head = bytearray(z80_header(0x8000))
    head[12] |= 0x20
    ram = bank_list[5] + bank_list[2] + bank_list[0]
    return bytes(head) + compress(ram) + b"\x00\xED\xED\x00"


def z80_v23(bank_list, version, hw, p7ffd, period, p1ffd=None, packed=True):
    extra = 23 if version == 2 else (55 if p1ffd is not None else 54)
    head = z80_header(0)
    ext = bytearray(extra)
    struct.pack_into("<HBB", ext, 0, 0x8000, hw, p7ffd)
    ext[4] = 0                      # Interface 1 / Timex: none
    ext[5] = 0x04                   # flags: AY in use
    ext[6] = 0                      # the last AY register selected
    ext[7:23] = ay_tone(period)
    if p1ffd is not None:
        ext[54] = p1ffd             # byte 86 of the file
    data = head + struct.pack("<H", extra) + bytes(ext)
    for n in range(8):
        page = bank_list[n]
        if packed:
            c = compress(page)
            data += struct.pack("<HB", len(c), n + 3) + c
        else:
            data += struct.pack("<HB", 0xFFFF, n + 3) + page
    return data


CASES = {
    # name: (file, model, screen paper, border, marker at E000, tone Hz or 0,
    #        1FFD, a snapshot loaded before it)
    "sna128": ("sna128.sna", "128", GREEN, 3, 0x43, 0, None, None),
    "z80v3": ("z80v3.z80", "128", GREEN, 6, 0x46, AY_CLOCK / 16 / 253, None, None),
    "z80v2": ("z80v2.z80", "128", BLUE, 4, 0x44, AY_CLOCK / 16 / 506, None, None),
    "plus3": ("plus3.z80", "plus3", GREEN, 3, 0x43, AY_CLOCK / 16 / 380, 0x04, None),
    "z80v1": ("z80v1.z80", "128", BLUE, 0, 0x40, 0, None, None),
    # one without AY state after one with a tone: silent (it played on)
    "v2-v1": ("z80v1.z80", "128", BLUE, 0, 0x40, 0, None, "z80v2.z80"),
    "v3-sna": ("sna128.sna", "128", GREEN, 3, 0x43, 0, None, "z80v3.z80"),
}


def make(out):
    os.makedirs(out, exist_ok=True)
    b = banks()
    files = {
        "sna128.sna": sna(b, 0x0B),                                     # shadow screen, bank 3
        "z80v3.z80": z80_v23(b, 3, 4, 0x0E, 253),                       # shadow, bank 6, compressed
        "z80v2.z80": z80_v23(b, 2, 3, 0x04, 506, packed=False),         # bank 4, the normal screen
        "plus3.z80": z80_v23(b, 3, 7, 0x0B, 380, p1ffd=0x04),           # +3: 1FFDh too
        "z80v1.z80": z80_v1_48k(b),
    }
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    return files


# ---- Checks ----

def ppm_pixel(path, x, y):
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    pix = parts[3]
    i = (y * w + x) * 3
    return tuple(pix[i:i + 3]), (w, h)


def colour_index(rgb):
    """The Spectrum colour (0-7) a pixel is, by which guns are on"""
    r, g, b = (c > 100 for c in rgb)
    return (g << 2) | (r << 1) | b


def tone_hz(path):
    with wave.open(path, "rb") as w:
        rate, n = w.getframerate(), w.getnframes()
        frames = w.readframes(n)
    left = struct.unpack("<%dh" % (n * 2), frames)[0::2]
    # the last second: well after the snapshot loaded
    left = left[-rate:]
    mean = sum(left) / len(left)
    crossings = sum(1 for a, b in zip(left, left[1:]) if (a - mean) < 0 <= (b - mean))
    loud = max(left) - min(left)
    return crossings * rate / len(left) if loud > 1000 else 0.0


def test(host, roms):
    host = os.path.abspath(host)
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        make(tmp)
        for name, (file, model, paper, border, marker, tone, p1ffd, before) in CASES.items():
            snap = os.path.join(tmp, file)
            shot = os.path.join(tmp, name + ".ppm")
            wav = os.path.join(tmp, name + ".wav")
            script = os.path.join(tmp, name + ".txt")
            with open(script, "w") as f:
                if before:
                    f.write(f"110 snap {os.path.join(tmp, before)}\n")
                f.write(f"150 snap {snap}\n250 peek E000\n")
            env = dict(os.environ, ZX_SCRIPT=script, ZX_WAV=wav, ZX_STATUS="300")
            if roms:
                env["ZX_ROMS"] = roms
            out = subprocess.run([host, model, "300", shot], env=env, capture_output=True, text=True).stdout
            problems = []
            got_paper = colour_index(ppm_pixel(shot, 352, 300)[0])
            got_border = colour_index(ppm_pixel(shot, 8, 8)[0])
            if got_paper != paper:
                problems.append(f"screen colour {got_paper}, not {paper}")
            if got_border != border:
                problems.append(f"border {got_border}, not {border}")
            want_peek = f"$E000 = ${marker:02X}"
            if want_peek not in out:
                problems.append(f"no '{want_peek}' in the output")
            if p1ffd is not None and f"1FFD {p1ffd:02X}" not in out:
                problems.append(f"1FFD not {p1ffd:02X}")
            hz = tone_hz(wav)
            if tone and abs(hz - tone) > tone * 0.03:
                problems.append(f"tone {hz:.0f} Hz, not {tone:.0f}")
            if not tone and hz:
                problems.append(f"a tone ({hz:.0f} Hz) where none should be")
            print(f"{name:8s} {model:6s} {'ok' if not problems else 'FAILED: ' + '; '.join(problems)}"
                  f"  (screen {got_paper}, border {got_border}, tone {hz:.0f} Hz)")
            failures += bool(problems)
    return failures


def main(argv):
    if len(argv) >= 3 and argv[1] == "make":
        for name in make(argv[2]):
            print(os.path.join(argv[2], name))
        return 0
    if len(argv) >= 3 and argv[1] == "test":
        return 1 if test(argv[2], argv[3] if len(argv) > 3 else None) else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
