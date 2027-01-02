# What is known about this emulator, and how

A search takes two savestates with equal bytes for the same state, and drops one of them. If a field that matters were missing from the bytes, the search could drop the faster way and claim a bound that is false. So the savestates get most of the attention here.

There are four kinds of knowledge, from strong to weak:

1. **Verdict**: Rattle proves the crate in a build with Bazel. The run “Check proofs and tests” on GitHub does that for every change to the code. A commit for which it passed has all of the next section proved in this sense.
2. **Trial**: `tools/trial.py CRATE` accepts the crate. It runs the same prover, but trusts its own caches and does not link or check the final theorem. Treat it as strong evidence only.
3. **Tested**: a program compared results on many cases.
4. **Argued**: the reason is in a comment, and nothing checks it.

The proofs are about the model, that is the crates under `crates/`. That the model is like the real console is a matter of tests alone. No theorem here says anything about it.

## Accepted by the trial

All nine crates: `codec`, `cpu`, `spc`, `apu`, `ppu`, `cart`, `snes`, `search`, `bound`.

**No crash and no endless loop.** Every function returns for every argument that its contract allows: no index out of range, no overflow, no division by zero. So one step of the console always ends, whatever the ROM holds and whatever a loaded state holds.

**Codec** (`crates/codec`). The specification has an encoder and a decoder for each kind of number and for lists of words. Each `put_` function appends exactly what the encoder gives, and each `Reader` method gives exactly what the decoder gives. Reading undoes writing, whatever bytes follow. A value out of its range, a `bool` that is neither 0 nor 1, or too few bytes marks the reader as bad.

**The chips' states** (`state.rt` in `cpu`, `spc`, `apu`, `ppu`). `specs/State.antt` lists the fields and their ranges (`Valid`). `save` appends `encode` of the state, and `load` computes `decode`. From that, in `specs/Lemmas/State.antt`:

- `again`: decoding what was encoded gives the same state back, and leaves what follows.
- `injective`: if the bytes are equal, whatever follows them, the states are equal.

| Chip | Holds for | Fields that the bytes leave out |
| --- | --- | --- |
| CPU | every state; the type carries the ranges | none |
| SPC700 | every state; the type carries the ranges | none |
| Sound unit with DSP and timers | every state within `Valid` | `ram`, `ipl` |
| Picture unit | every state within `Valid` | `vram`, `pal` |

For the last two chips, `Valid` is a condition. It is not shown that running keeps a state within it. If a state ever left it, `load` would refuse it, which the test below would show as a failure.

**Small facts about the processors.**

- CPU: every address it puts on the bus is below 2^24. The SPC700's is a 16-bit number by its type.
- CPU: `mode`, `step` and `held` are always below 64, 16 and 2^24. SPC700: `mode` and `step` are below 64 and 16. So the decode tables never give a mode out of range.
- While an instruction's first byte is fetched, the pins of either processor are fixed by the program counter (and bank) alone. Nothing else in the state can show there.
- CPU: after any cycle, the remembered NMI and IRQ lines are the ones just given. After a cycle with reset, the listed registers have their reset values.

**Nobody is ahead of the fastest** (`crates/bound`). Whoever obeys five rules about place, speed and run meter in every frame is
never ahead of the one who always takes the most, and `fewest` counts a number of frames before which not even that one is at the
goal. Whether a game obeys the rules is tested only: [bound.md](bound.md).

## Tested only

`make statecheck`, then `python3 -I tests/test_state.py OUT/statecheck [ROM...]`:

- **No field is forgotten.** The test reads the struct definitions and asks that each field is saved and loaded, or is on a list with a reason. It looks at names only.
- **A loaded console goes on as the original.** The console that loads has another past and another region, so its fields differ to begin with. The output of each step, the states, whole pictures and parts of pictures are compared. The states are taken during DMA, before HDMA, during multiplication and division, during pad reading and inside instructions.
- **Damaged states** are cut short, made longer or changed in up to three bytes. A refused one leaves the console as it was. An accepted one is saved again as the same bytes, except for bytes that do not matter at the time, and runs for 3000 steps.

One run saw this:

| Program | Region | Steps | States loaded | During DMA | Dividing | Inside an instruction | Damaged: refused, accepted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `tests/asm/state.s` | NTSC | 2,158,340 | 166,027 | 13,901 | 3,257 | 128,919 | 3,257, 6,877 |
| `tests/asm/state.s` | PAL | 1,275,308 | 75,019 | 6,098 | 1,411 | 58,177 | 1,509, 3,095 |
| A commercial game, its first 60 frames | NTSC | 2,844,589 | 28,165 | 0 | 0 | 19,770 | 575, 1,180 |

All were equal. Most states were followed for 200 to 3000 steps; twelve in each run were followed to its end.

**Would the test notice a missing field?** Each field in turn was taken out of both `save` and `load`. This was done by hand, with runs of several lengths, and is not part of the test. Some run then failed for every field but five:

- a voice's `header` and `output`, which are always set again before they are used;
- the picture unit's `dot`, which the console sets before each use;
- the CPU's `held`, the address it shows in cycles without an access, where the console does not look at it;
- the CPU's `irq_line`, which matters only in the cycle that ends a `WAI`. No run saved a state just there.

All five are saved. The first four cannot make a search wrong, only slower, since they can keep apart two states that behave the same.

## Argued only

- **The console's own part of the state** (`crates/snes/src/state.rt`: clock, DMA, multiplier, pads, interrupts). The trial says that it cannot crash. That it reads back the same, and that equal bytes mean equal states, has no theorem.
- **What the console's state leaves out or cuts down.** Of `clock` only the low eight bits are saved, since nothing looks at more. `shift`, `dma_begun`, `dma_index` and `dma_clocks` are saved as 0 while nothing can read them before they are set again. `pads` and `taps` are set as each step begins. The reasons are in the comments there.
- **The inputs**: ROM, board and boot ROM are not in the state. Loading a state of another cartridge is refused only if the sizes of the memories differ. To tell cartridges apart is up to the caller.
- **A state changed on purpose** can hold values within the ranges that no real run reaches. It loads and cannot crash, but it is not a state of the machine.

## Not covered

- That the model is like the hardware, beyond the tests of each chip.
- That a step depends on nothing but the state and the input. The crates have no global data and no input or output, which leaves little room, but no theorem says it.
- That the search is right.
- The compiler and the machine that run all this.

## Adding a field

For `cpu`, `spc`, `apu` and `ppu`, add a line to the table in `tools/gen/state.py` and run it. It writes the code, the specification and the proofs. For the console's own fields, edit both functions in `crates/snes/src/state.rt`. Then run the test and the trial.
