# SNESBreaker

A cycle-by-cycle model of the Super Nintendo in [Rattle](https://github.com/anthropics/rattle), a dialect of Rust
whose compiler checks proofs. It is made after the principles of [RATNes](https://github.com/mikolalysenko/ratnes), which
does the same for the NES: the console is one pure function, so a speedrun can be replayed exactly,
searched, and, for small goals, shown to have no faster input. [docs/design.md](docs/design.md) tells how it is built.

    next_state, output = cycle(state, input)

* **Nothing hidden.** The state is plain data and all of it is in a savestate. What real consoles
  leave to chance (RAM contents, the sound unit's own clock, where the beam stands) is a named
  parameter of power-on, never a silent choice.
* **Small steps.** One step is one bus cycle of the main processor, one byte of DMA, or one line's HDMA.
* **Every fact has a source or a test.** What has neither is marked `UNPINNED` in the code and docs.
* **Search is not trusted.** A separate checker goes over its record before it answers.

## What is known to be right

| Part | Checked by |
| --- | --- |
| 65C816 | 5,080,136 of 5,080,400 [recorded traces](https://github.com/SingleStepTests/65816), every bus cycle. The other 264 are one case in which we follow [console results](https://github.com/gilyon/snes-tests) instead; all tests of that ROM pass |
| SPC700 | all 256,000 [recorded traces](https://github.com/SingleStepTests/spc700) |
| Picture | our own programs against a second renderer, and [PeterLemon's programs](https://github.com/PeterLemon/SNES) against their screenshots: see [docs/picture.md](docs/picture.md) |
| Sound | our own programs against the documents: [docs/sound.md](docs/sound.md) |
| Timing, DMA, interrupts | our own programs against the documents: [docs/timing.md](docs/timing.md) |
| Savestates | a loaded console runs beside its original at over 200,000 points |
| No crash, no endless loop | the prover, for every function in `crates/`; see [docs/properties.md](docs/properties.md) for this and the other theorems |

Nothing has been compared with a real console by this project itself. Timing is as good as the
documents, and `UNPINNED` items may be wrong. Cartridges with a coprocessor are recognised and
refused.

## Use

It needs x86-64 Linux and your own dumps of your own cartridges. None are here, and none may be added.

    tools/preview-toolchain.sh ../rattle    # pinned Rattle source and a prebuilt third-party compiler
    make dev                                # quick build without proofs, to build/snesbreaker
    bazel build //:snesbreaker              # checks every proof

    snesbreaker run ROM --frames 600 --png out.png --wav out.wav
    snesbreaker run ROM --movie FILE.sbm --frames 4232 --peek 0100
    snesbreaker search ROM --load-state S --buttons -,right,right+y --goal '94.w>=81' --max-depth 8
    snesbreaker pipe ROM                    # a line protocol for other programs: docs/pipe.md

The sound unit's 64-byte boot ROM is not here. `--ipl FILE` takes a dump; without it a stand-in written
for this project speaks the same protocol with slightly different timing.

What an answer of `search` means, and what it does not, is in [docs/search.md](docs/search.md). A first lower bound of more than
a hundred frames, for one hall of Super Mario World and under rules that are tested but not proved, is in
[docs/bound.md](docs/bound.md). The
first game being worked on is Super Mario World: [docs/smw.md](docs/smw.md). A movie found by
search, `tools/smw/star-road.sbm`, plays it from power on through Star World and Bowser to the credits, in 43621 frames.
`tools/smw/star-road-glitched.sbm` takes the same route with glitches, in 42884.
Another, `tools/smw/whole-game.sbm`, goes through all seven worlds in 178772. These are ways through, not claims about
the best time.

## Tests

    make dev cpucheck spccheck statecheck
    tests/all.sh build ROMS                 # ROMS: checkouts of SingleStepTests/65816 and /spc700
    python3 -I tests/screens.py build/snesbreaker PETERLEMON

## License

MIT. The search's table and tree, their proofs, `tools/trial.py`, the toolchain scripts and the
shape of the savestate proofs come from RATNes, Copyright (c) 2026 Mikola Lysenko, also MIT; the files
say so.
