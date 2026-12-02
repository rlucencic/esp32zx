# esp32zx roadmap

Proposed work in priority order. See [Development](README.md#development) for the current project.

1. **Decode TZX CSW blocks in the pulse path.** Start in `components/zx/tape.c`
   with a known pulse train and test run-length decoding, timing conversion and
   truncated blocks. Compare with the equivalent uncompressed pulse fixture and
   rerun a real-time turbo-loader case.
