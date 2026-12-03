# esp32zx roadmap

Proposed work in priority order. See [Development](README.md#development) for the current project.

1. **Tapes whose decryption outlasts its beeps.** Athena (both TOSEC dumps),
   Road Runner [SpeedLock 4] and Bride of Frankenstein [a3] end on a black
   screen (CLAUDE.md, Testing, "Tape survey"). They decrypt their loader
   with the code Enduro Racer and Hyper Sports have (bytecode through the
   ROM calculator), while "decryption beeps" play: Athena's last 15.5 s and
   our decryption 17.1 s (frame 159 to the loader's first polling frame,
   1013), so its loader starts after the first turbo block. Find whether
   our Z80 is slow there (the calculator's stack is in contended bank 5;
   measure the decryption's T-states against a real 128's, e.g. from a
   reference emulator's timing) or the dumps are short. Hybrid's occasional
   failure with acceleration (1 start frame in 7) belongs here too.
