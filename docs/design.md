# How it is built

## One function

`Snes::cycle(&mut self, &Input, &mut Output)` in `crates/snes` is the whole console. A step is one bus
cycle of the main processor, one byte of DMA, one line's HDMA, or one pause for refreshing WRAM. The
beam, the sound unit and the counters all move by the clocks that the step took. `Output` is only
written: nothing in the console reads it back.

| Crate | What it is |
|---|---|
| `cpu`, `spc` | the two processors: `pins` says what the next cycle does on the bus, `clock` ends it |
| `apu` | the SPC700 with its timers and ports, and the S-DSP |
| `ppu` | both picture chips, drawn dot by dot up to the beam whenever a register is touched |
| `cart` | the ROM and its board |
| `snes` | the buses, DMA, interrupts and time |
| `codec` | bytes for savestates |
| `search` | the search and the checker of its answers |

`crates/` has no input or output, no global data, no `unsafe` and no trait objects. Files, the command
line and threads are in `src/`.

## Rules

1. **A fact has a source or a test.** Otherwise it is marked `UNPINNED`, and the document of that chip lists
   it. When two sources disagree, the document says which was followed, and why.
2. **Chance is an input.** `PowerOn` holds what differs from console to console or from day to day:
   the RAMs' contents, the processor's registers, the sound unit's speed and phase, and where the beam is. A
   movie, a search or a bound belongs to one `PowerOn`.
3. **Failures stay visible.** `tests/screens.py` names each picture that differs, and why if that is known.
4. **Equal means equal in every byte.** The search never calls two states the same because of a hash.
5. **The answer is not taken from the search.** It writes a record, and `certify` reads it.

Rules 1, 2, 4 and 5 are RATNes's, applied to another console.

## Known disagreements

- **(direct,X) in emulation mode**, low byte of D not 0: the recorded traces do not wrap the pointer's high
  byte in its page, the console results behind gilyon's test ROM do. We follow the console: 264 traces differ.
- **PeterLemon's screenshots**: five of the 79 that could be compared in the main folders differ, listed
  with reasons by the test. In one, mosaic in hi-res, the picture may be right and two documents wrong.
- **Dots 323 and 327**: one source has two long dots, another four. [timing.md](timing.md)

## What a build says

`make dev` checks no proof. `tools/trial.py CRATE` checks one crate's proofs, quickly, but trusts what it
is told about the others. `bazel build //:snesbreaker` checks everything and gives the verdict; the
workflow in `.github/workflows/check.yml` does that for each push and then runs the tests.

A verdict covers what the contracts say, and no more: [properties.md](properties.md). That the
model is like the hardware is a matter for tests.
