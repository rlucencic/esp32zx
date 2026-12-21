#!/usr/bin/env python3
"""Interface 2 cartridge fixtures and their checks against zx_host.

  cartcheck.py make <dir>                 write the fixtures
  cartcheck.py test <zx_host> <roms dir>  make them in a temporary folder
                                          and check the host build

The cartridges are made here, not taken from software. if2-ok.rom selects
the 128's ROM 1, then ROM 0 (port $7FFD bit 4), reads its own marker ($A5
at $0100) after each, keeps the two reads at $8000/$8001 and makes the
border green when both found it (red when not): an Interface 2 cartridge
replaces both ROMs (ROMCS), so the paging must not matter.
"""
import os
import subprocess
import sys
import tempfile

MARKER = 0xA5

PROGRAM = bytes([
    0xF3,                   # 0000 DI
    0x31, 0x00, 0x90,       # 0001 LD SP,$9000
    0x01, 0xFD, 0x7F,       # 0004 LD BC,$7FFD
    0x3E, 0x10,             # 0007 LD A,$10        ROM 1 (48 BASIC)
    0xED, 0x79,             # 0009 OUT (C),A
    0x3A, 0x00, 0x01,       # 000B LD A,($0100)
    0x32, 0x00, 0x80,       # 000E LD ($8000),A
    0xAF,                   # 0011 XOR A           ROM 0 (the editor)
    0xED, 0x79,             # 0012 OUT (C),A
    0x3A, 0x00, 0x01,       # 0014 LD A,($0100)
    0x32, 0x01, 0x80,       # 0017 LD ($8001),A
    0x21, 0x00, 0x80,       # 001A LD HL,$8000
    0x7E,                   # 001D LD A,(HL)
    0x23,                   # 001E INC HL
    0xA6,                   # 001F AND (HL)
    0xFE, MARKER,           # 0020 CP $A5
    0x3E, 0x04,             # 0022 LD A,4          green
    0x28, 0x02,             # 0024 JR Z,$0028
    0x3E, 0x02,             # 0026 LD A,2          red
    0xD3, 0xFE,             # 0028 OUT ($FE),A
    0x18, 0xFE,             # 002A JR $
])


def cartridge(size=16384):
    rom = bytearray(size)
    rom[:len(PROGRAM)] = PROGRAM
    rom[0x0100] = MARKER
    return bytes(rom)


def make(out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "if2-ok.rom"), "wb") as f:
        f.write(cartridge())
    with open(os.path.join(out, "if2-8k.rom"), "wb") as f:
        f.write(cartridge(8192))           # not a cartridge image: refused
    with open(os.path.join(out, "dummy.sna"), "wb") as f:
        f.write(bytes(49179))              # refused before it's read


def border(ppm):
    """The border's colour index (0-7) from the top left of a screenshot"""
    with open(ppm, "rb") as f:
        data = f.read()
    # header: P6\n<w> <h>\n255\n
    parts = data.split(b"\n", 3)
    w = int(parts[1].split()[0])
    pixels = parts[3]
    r, g, b = pixels[(10 * w + 10) * 3:(10 * w + 10) * 3 + 3]
    return (2 if r > 100 else 0) | (4 if g > 100 else 0) | (1 if b > 100 else 0)


def run(host, roms, model, frames, script_lines, env_extra, tmp, name):
    script = os.path.join(tmp, name + ".txt")
    with open(script, "w") as f:
        f.write("\n".join(script_lines) + "\n")
    env = dict(os.environ, ZX_ROMS=roms, ZX_SCRIPT=script, ZX_QUIET="1", **env_extra)
    p = subprocess.run([host, model, str(frames), os.path.join(tmp, name + ".ppm")],
                       env=env, capture_output=True, text=True, timeout=300)
    return p.stdout + p.stderr


def peeks(out):
    """{address: value} from the script's peek lines"""
    found = {}
    for line in out.splitlines():
        if line.startswith("host: frame") and "=" in line:
            addr = int(line.split("$")[1].split()[0], 16)
            found.setdefault(addr, []).append(int(line.split("$")[2], 16))
    return found


def test(host, roms):
    bad = 0

    def check(label, ok, detail=""):
        nonlocal bad
        print(("OK   " if ok else "BAD  ") + label + (f" ({detail})" if detail else ""))
        bad += not ok

    with tempfile.TemporaryDirectory() as tmp:
        make(tmp)
        ok_rom = os.path.join(tmp, "if2-ok.rom")
        snap = os.path.join(tmp, "dummy.sna")

        # Without a cartridge: the 128's own ROM at $0100
        out = run(host, roms, "128", 60, ["50 peek 0100"], {}, tmp, "none")
        rom_byte = peeks(out).get(0x0100, [None])[0]
        check("the 128's ROM doesn't hold the marker at $0100", rom_byte not in (None, MARKER), f"${rom_byte:02X}" if rom_byte is not None else "no peek")

        # The cartridge on the 128 and the +2: started at reset, both ROM selections
        for model in ("128", "plus2"):
            out = run(host, roms, model, 60, ["50 peek 0100", "50 peek 8000", "50 peek 8001", f"55 shot {tmp}/{model}.ppm"],
                      {"ZX_CART": ok_rom}, tmp, "cart-" + model)
            p = peeks(out)
            check(f"{model}: the cartridge at $0000-$3FFF", p.get(0x0100) == [MARKER])
            check(f"{model}: with ROM 1 and ROM 0 selected", p.get(0x8000) == [MARKER] and p.get(0x8001) == [MARKER],
                  str(p.get(0x8000)) + " " + str(p.get(0x8001)))
            check(f"{model}: its program ran from reset (green border)", border(f"{tmp}/{model}.ppm") == 4,
                  f"border {border(f'{tmp}/{model}.ppm')}")

        # A reset starts it again; eject (and reset) brings the ROM back
        out = run(host, roms, "128", 400,
                  ["50 peek 8000", "60 reset", "100 peek 8000",
                   "200 cart eject", "390 peek 0100"],
                  {"ZX_CART": ok_rom}, tmp, "eject")
        p = peeks(out)
        check("a reset runs the cartridge again", p.get(0x8000) == [MARKER, MARKER], str(p.get(0x8000)))
        check("ejected: the 128's ROM is back", p.get(0x0100) == [rom_byte], str(p.get(0x0100)))

        # Inserted while running (the script's cart command resets)
        out = run(host, roms, "128", 400, ["200 cart " + ok_rom, "300 peek 0100", "300 peek 8001"], {}, tmp, "insert")
        p = peeks(out)
        check("inserted later: mapped after the reset", p.get(0x0100) == [MARKER] and p.get(0x8001) == [MARKER])

        # The +3 has no ROMCS: the cartridge stays unmapped
        out = run(host, roms, "plus3", 60, ["50 peek 0100"], {"ZX_CART": ok_rom}, tmp, "plus3")
        p = peeks(out)
        check("+3: not mapped (its own ROM at $0100)", p.get(0x0100, [MARKER])[0] != MARKER, str(p.get(0x0100)))

        # Not a 16 KB image: refused, the 128 starts as usual
        out = run(host, roms, "128", 60, ["50 peek 0100"], {"ZX_CART": os.path.join(tmp, "if2-8k.rom")}, tmp, "short")
        p = peeks(out)
        check("an 8 KB file is refused", "can't insert cartridge" in out and p.get(0x0100) == [rom_byte])

        # A snapshot needs the Spectrum's ROM: refused while a cartridge is mapped
        out = run(host, roms, "128", 60, ["50 snap " + snap], {"ZX_CART": ok_rom}, tmp, "snap")
        check("no snapshot over a cartridge", "can't load" in out)

    print(f"{bad} BAD")
    return bad == 0


def main(argv):
    if len(argv) == 3 and argv[1] == "make":
        make(argv[2])
        return 0
    if len(argv) == 4 and argv[1] == "test":
        return 0 if test(argv[2], argv[3]) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
