"""Integration test with a converted track 02 and local Spectrum ROMs."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile


def check(track):
    root = Path(__file__).resolve().parents[1]
    host = root / "components/zx/host/build/zx_host"
    with tempfile.TemporaryDirectory() as tmp:
        keys = Path(tmp) / "keys"
        # Tape Loader, Kempston, Enter, then Q+U+I+T together.
        with keys.open("w") as script:
            for frame, chord in [(120, [48]), (320, [50]), (400, [48]), (520, [16, 43, 42, 20])]:
                for delay, down in [(0, 1), (10, 0)]:
                    for key in chord:
                        print(frame + delay, "key", key, down, file=script)
        start = keys.read_text()
        # The second-stage loader jumps to the game at $8041 only after
        # checking both data blocks. Test with a one-second pause during the pilot.
        env = dict(os.environ, ZX_SCRIPT=str(keys), ZX_TAPE=track, ZX_PCLOG="8041",
                   ZX_ROMS=str(root / "roms"), ZX_JOY="0")
        env.pop("ZX_SLOW", None)
        for model in ["128", "plus2", "plus3"]:
            frames = []
            for extra in ("", "700 tape stop\n750 tape play\n"):
                keys.write_text(start + extra)
                log = subprocess.check_output([host, model, "3700"], env=env, text=True)
                match = re.search(r"^pc 8041 frame (\d+) .*SP=81B1", log, re.M)
                if not match:
                    raise SystemExit(f"{model} failed to finish CD load\n{log}")
                frames.append(int(match[1]))
            if abs(frames[1] - frames[0] - 50) > 1:
                raise SystemExit(f"{model} unexpected load times {frames}")
            print(model, "CD load and pause/resume passed")


if __name__ == "__main__":
    check(sys.argv[1])
