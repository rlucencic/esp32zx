# esp32zx roadmap

Proposed work in priority order. See [Development](README.md#development) for the current project.

1. **Test disk-based gameplay on both controllers.** Boot a +3 DSK and a TR-DOS
   TRD or SCL, then advance to a repeatable gameplay checkpoint. Check
   save/reopen on writable media and confirm `.SCL` stays read-only. Capture
   controller status if a loader stops.

2. **Decode TZX CSW blocks in the pulse path.** Start in `components/zx/tape.c`
   with a known pulse train and test run-length decoding, timing conversion and
   truncated blocks. Compare with the equivalent uncompressed pulse fixture and
   rerun a real-time turbo-loader case.
