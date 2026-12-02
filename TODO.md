# esp32zx roadmap

Proposed work in priority order. See [Development](README.md#development) for the current project.

1. **Two tape dumps that fail while other dumps of the same games load.**
   `tools/tapesurvey.py`'s failures are explained in CLAUDE.md (Testing,
   "Tape survey"). Two are left:
   - Enduro Racer [SpeedLock 7] fails from the 128's Tape Loader and from
     48 BASIC.
   - Ninja Warriors [SpeedLock 4] fails in 128 mode only: its Speedlock
     loader reads every block and accepts none.

   For each one, trace where the loader decides (`ZX_TRACE`, or the
   debugger at the block's end) and find whether the data or our timing is
   to blame. Hybrid's occasional failure with acceleration (1 start frame in
   7) belongs here too. Low value: each game has a dump that loads.
