#!/usr/bin/env python3
"""Tapes loaded by two host builds, the pictures they end on compared.

    tapesurvey.py extract <tosec.zip> <dir>   the sample from a TOSEC Spectrum set
                                              (zipped tapes in a zip): every TZX
                                              tagged SpeedLock 1-4, 7 or BleepLoad,
                                              and 40 others (a fixed seed)
    tapesurvey.py run <dir> <out> <old zx_host> <new zx_host> [frames]
                                              each tape on both (the 128, Tape
                                              Loader at frame 150, fast loading on,
                                              20000 frames unless given, 8 at
                                              once); lists the ones that end on
                                              another picture, with each build's
                                              last state. Look at <out>/<tape>/
                                              {old,new}/end.ppm: a game's title
                                              may just be at another moment

ROMs from ZX_ROMS (default: the repo's roms/). For a change to the tape
player or the timing: 2026-12-02's run (the pause before a turbo block)
took about 50 of 166 tapes from a hung loader to their title, none back.
"""
import concurrent.futures
import io
import os
import random
import re
import subprocess
import sys
import zipfile

ROMS = os.environ.get("ZX_ROMS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "roms"))
TAGS = ["[SpeedLock 7]", "[SpeedLock 4]", "[SpeedLock 1]", "[BleepLoad]", "[SpeedLock 3]", "[SpeedLock 2]"]


def extract(src, out):
    os.makedirs(out, exist_ok=True)
    outer = zipfile.ZipFile(src)
    tapes = [i for i in outer.infolist() if "/Games/[TZX]/" in i.filename and i.filename.endswith(".zip")]
    tagged = [i for i in tapes if any(t in i.filename for t in TAGS)]
    others = [i for i in tapes if i not in tagged and "(Side B)" not in i.filename and "[b" not in i.filename]
    pick = tagged + random.Random(2026).sample(others, 40)
    for k, info in enumerate(pick):
        inner = zipfile.ZipFile(io.BytesIO(outer.read(info)))
        names = sorted(n for n in inner.namelist() if n.lower().endswith(".tzx"))
        if not names:
            continue
        data = inner.read(names[0])
        base = re.sub(r"[^A-Za-z0-9]+", "_", os.path.basename(names[0])[:-4])[:60]
        with open(os.path.join(out, f"{k:03d}_{base}.tzx"), "wb") as f:
            f.write(data)
    print(len(pick), "tapes")


def one(host, tape, out, frames):
    os.makedirs(out, exist_ok=True)
    script = os.path.join(out, "script.txt")
    with open(script, "w") as f:
        f.write("150 type \\n\n")
    env = dict(os.environ, ZX_ROMS=ROMS, ZX_TAPE=tape, ZX_SCRIPT=script, ZX_STATUS="1000")
    r = subprocess.run([host, "128", str(frames), os.path.join(out, "end.ppm")], env=env,
                       capture_output=True, text=True, timeout=600)
    status = [l for l in r.stdout.splitlines() if l.startswith("frame ")]
    with open(os.path.join(out, "log.txt"), "w") as f:
        f.write(r.stdout)
    return status[-1] if status else "?"


def run(d, out, old, new, frames):
    tapes = sorted(os.path.join(d, n) for n in os.listdir(d) if n.endswith(".tzx"))
    jobs = {}
    with concurrent.futures.ProcessPoolExecutor(8) as ex:
        for t in tapes:
            name = os.path.basename(t)[:-4]
            for tag, host in (("old", old), ("new", new)):
                jobs[(name, tag)] = ex.submit(one, host, t, os.path.join(out, name, tag), frames)
    same = differ = 0
    rows = []
    for t in tapes:
        name = os.path.basename(t)[:-4]
        a = open(os.path.join(out, name, "old", "end.ppm"), "rb").read()
        b = open(os.path.join(out, name, "new", "end.ppm"), "rb").read()
        so, sn = jobs[(name, "old")].result(), jobs[(name, "new")].result()
        if a == b:
            same += 1
            continue
        differ += 1
        rows.append(f"{name}\n  old: {so}\n  new: {sn}")
    print(f"{same} the same picture at the end, {differ} not")
    for r in rows:
        print(r)


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(sys.argv[2], sys.argv[3])
    else:
        run(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], int(sys.argv[6]) if len(sys.argv) > 6 else 20000)
