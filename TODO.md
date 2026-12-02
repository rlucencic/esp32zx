# esp32zx roadmap

Proposed work in priority order. See [Development](README.md#development) for the current project.

1. **Find why the tape survey's remaining failures fail.** `tools/tapesurvey.py`
   (166 TOSEC tapes) leaves some that don't load with fast loading or
   without it:
   - Enduro Racer (Speedlock 7), Tubaruba (BleepLoad), Ninja Warriors
     (Speedlock 4), Back to the Future III 128K ("wrong block").
   - The Speedlock 1 tapes from 1985 (Hyper Sports, Roland's Rat Race,
     Match Day, Riddler's Den, Monopoly) end back at a menu or the 48K
     copyright screen after the 128's Tape Loader.
   - Hybrid (BleepLoad) fails from 1 of 7 start frames with fast loading's
     acceleration, and from none without it.

   Start with the Speedlock 1 tapes from 48 BASIC (a 48K-era loader may
   reject the 128). Then try another dump of each title. After that, use
   `ZX_TRACE` or the debugger to find where each loader gives up. Rerun the
   survey after any change to the player.
