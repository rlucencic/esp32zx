# esp32zx roadmap

Proposed work in priority order. See [Development](README.md#development) for the current project.

1. **Hybrid's occasional failure with acceleration.** BleepLoad's Hybrid fails
   at 1 of 7 start frames with fast loading, none without (CLAUDE.md,
   Testing, "Tape survey"); the other 15 BleepLoad tapes end alike at 4
   start frames. Trace where its loader decides in a failing phase
   (`ZX_PCLOG` at the bit decision, against a passing phase) and find what
   acceleration's flat count of passes gets wrong there. Low value: it
   loads on a retry.
