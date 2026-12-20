#!/usr/bin/env python3
"""Convert the Spectrum Codemasters CD Games Pack and CDLoader.tap to ZXCD tapes."""
import argparse
from array import array
import functools
import operator
from pathlib import Path
import re
import struct
import zipfile


# Tracks 35-66 repeat 2-33. Track 34 contains the picture show.
TITLES = [
    "BMX Simulator 2 - Dirt Biking", "Treasure Island Dizzy", "Pro Snooker Simulator",
    "Fast Food", "International Rugby Simulator", "Jet Ski - Lakes",
    "Dizzy", "3D Starfighter", "BMX Simulator 2 - Quarry Racing",
    "Advanced Pinball Simulator", "11-a-Side Soccer", "Pro Ski Simulator",
    "Ghost Hunters", "Jet Ski - Docks", "Grand Prix Simulator 2",
    "Super Stuntman", "Fruit Machine Simulator", "BMX Freestyle",
    "ATV Simulator", "Street Soccer", "Motocross Simulator", "Twin Turbo V8",
    "Death Stalker", "Indoor Soccer", "Bigfoot", "Arcade Flight Simulator",
    "Pro Skateboard Simulator", "Soccer Skills", "Street Gang Football",
    "Super Robin Hood", "Vampire", "Ninja Massacre", "Picture Show",
]


def bootstrap(tap):
    if tap[4:12] != b"CD Games":
        raise ValueError("Expected the CD Games loader TAP")
    out = bytearray(b"ZXTape!\x1a\x01\x14")
    while tap:
        n = int.from_bytes(tap[:2], "little") + 2
        if n < 4 or n > len(tap) or functools.reduce(operator.xor, tap[2:n]):
            raise ValueError("Invalid loader TAP block")
        out += b"\x10\xe8\x03" + tap[:n]  # standard speed, one second pause
        tap = tap[n:]
    return out


LEVELS = bytes.maketrans(b"LH", b"01")


def cable(pcm):
    # Signed little-endian stereo. The sign of the left sample drives FIRE.
    raw = pcm[1::4].translate(b"1" * 128 + b"0" * 128)
    edges = array("I", (m.start() + 1 for m in re.finditer(b"10", raw)))
    signal = bytearray()
    last = 0
    blocks = 0
    # Two long cycles after each pilot, then one cycle per bit. Preserve
    # the slower first-stage loader, pilots and inter-block gaps verbatim.
    for i in range(2, len(edges) - 1):
        a = edges[i]
        if a < last or not 51 <= a - edges[i - 1] <= 55:
            continue
        if not 51 <= edges[i - 1] - edges[i - 2] <= 55:
            continue
        j = i
        while j + 1 < len(edges) and edges[j + 1] - edges[j] < 12:
            j += 1
        if j - i < 1024:
            continue
        if (j - i) % 8:
            raise ValueError(f"short data block ({j - i} bits)")
        bits = bytes(49 if edges[k + 1] - edges[k] >= 5 else 48 for k in range(i, j))
        data = int(bits, 2).to_bytes(len(bits) // 8, "big")
        if functools.reduce(operator.xor, data):
            raise ValueError("CD block checksum failed")
        blocks += 1
        # A zero on disc lasts just over three samples. Quantizing the
        # individual edges can lose a pulse between two Z80 port reads.
        # Regenerate balanced cycles inside the loader's timing windows.
        signal += raw[last:a]
        signal += bits.replace(b"0", b"LLHH").replace(b"1", b"000111").translate(LEVELS)
        last = edges[j]
    if not blocks:
        raise ValueError("no CD data")
    signal += b"0" * (8 - len(signal) % 8)  # finish with at least one low sample
    return int(signal, 2).to_bytes(len(signal) // 8, "big"), blocks


def convert(archive, loader, output):
    header = bootstrap(loader.read_bytes())
    output.mkdir(parents=True, exist_ok=True)
    seen = set()
    with zipfile.ZipFile(archive) as z:
        cue, = [name for name in z.namelist() if name.lower().endswith(".cue")]
        img, = [name for name in z.namelist() if name.lower().endswith(".img")]
        starts = [(int(m) * 60 + int(s)) * 75 + int(f) for m, s, f in
                  re.findall(rb"INDEX 01 (\d+):(\d+):(\d+)", z.read(cue))]
        if len(starts) != 66 or starts != sorted(starts):
            raise ValueError("Expected a 66-track CD Games Pack image")
        starts.append(z.getinfo(img).file_size // 2352)
        with z.open(img) as audio:
            for n in range(2, 67):  # track 1 is the volume test
                original = n if n <= 34 else n - 33
                if original in seen:
                    continue
                audio.seek(starts[n - 1] * 2352)
                try:
                    sectors = starts[n] - starts[n - 1]
                    if not 0 < sectors <= 420 * 75:
                        raise ValueError("invalid track length")
                    packed, blocks = cable(audio.read(sectors * 2352))
                    # Snooker uses a single block, the picture show uses 42.
                    expected = {4: 1, 34: 42}.get(original, 2)
                    if blocks != expected:
                        raise ValueError(f"expected {expected} blocks, got {blocks}")
                except ValueError as exc:
                    print(f"Track {n:02}: {exc}")
                    continue
                title = TITLES[original - 2]
                path = output / f"CD {n:02} - {title}.tzx"
                info = b"\x35ZXCD-KEMPSTON-01" + struct.pack("<I", len(packed))
                with path.open("xb") as dest:
                    dest.write(header + info)
                    dest.write(packed)
                seen.add(original)
                print(path)
    missing = sorted(set(range(2, 35)) - seen)
    if missing:
        raise SystemExit(f"Could not recover tracks {missing}")
    print(f"{len(seen)} unique tracks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("archive", "loader", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    convert(args.archive, args.loader, args.output)
