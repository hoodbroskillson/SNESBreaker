# The sound unit

`crates/apu` holds the SPC700 with its RAM, timers and ports, and the S-DSP. One call of
`Apu::cycle` is one SPC700 cycle: the processor's access, then the timers, then one of the S-DSP's 32
steps. `src/boot.rt` is a boot program of our own.

This page lists the facts that the model uses, where each comes from, and how sure it is:

- **test**: `tests/test_sound.py` checks it with a program of our own, against numbers that the test
  works out from the document. That shows that the model follows the document, not that the document
  is right about the console. Nothing here has been compared with a recording of a real console.
- **read**: the code follows the document, and no test looks at it.
- **UNPINNED**: the documents disagree or say nothing, and the model picks one way.

Sources:

- [D] anomie's S-DSP document, <https://www.romhacking.net/documents/191/>
- [S] anomie's SPC700 document, <https://www.romhacking.net/documents/197/>
- [W] SNESdev wiki: <https://snes.nesdev.org/wiki/S-DSP_registers>,
  <https://snes.nesdev.org/wiki/DSP_envelopes>, <https://snes.nesdev.org/wiki/S-SMP>,
  <https://snes.nesdev.org/wiki/Booting_the_SPC700>
- [L] <https://sneslab.net/wiki/Sample_Generation_Loop>
- [T] measurements in <https://nesdev.nes.science/f12/t16140.xhtml>
- [C] tests on consoles told in <https://nesdev.nes.science/f12/t10881.xhtml>

[D] and [S] were read from a mirror. All were read through a tool that sums pages up, not word for word, and the sound chapters of
fullsnes (<https://problemkaputt.de/fullsnes.htm>) could not be opened. A fact marked **read** is worth
a second look at the page itself.

## The S-DSP's schedule

Step 0 is the cycle in which timer 2 ticks and, in every fourth sample, timers 0 and 1. Voice v runs
steps S2 to S9; for v from 1 to 7 they fall at 3v-3, 3v-2 (all of S3), 3v-1, 3v, 3v+1, 3v+2, 3v+3 and
3v+4. Voice 0 has S1 at 17, S2 at 21, S3 in parts at 22, 25 and 30, S4 at 31 and S5 to S9 at 0 to 4.
S1 of voices 1 to 7 falls at 20, 31, 2, 5, 8, 11 and 14. [D] [L]

| Step | What happens |
|---|---|
| S1 | reads SRCN |
| S2 | reads the start or loop address, PITCHL and ADSR1 |
| S3 | reads PITCHH and bends the pitch; reads the BRR header and a byte; makes the output with the envelope as it stands; looks at FLG bit 7, the end flag, KOFF and KON; reads GAIN or ADSR2; moves the envelope |
| S4 | reads VOLL; decodes four samples if they are needed; moves the position |
| S5 | reads VOLR; prepares ENDX |
| S6 | prepares OUTX |
| S7 | ENDX can be read; prepares ENVX |
| S8, S9 | OUTX can be read; ENVX can be read |
| 22-25 | echo address; reads the echo, left at 22 and right at 23; FIR 0, 1-2, 3-5, 6-7 |
| 26, 27 | MVOLL, EVOLL, EFB; MVOLR, EVOLR, PMON; the sample goes out |
| 28 | NON, EON, DIR, and FLG bit 5 for the left echo write |
| 29 | the counter moves; left echo write; EDL, ESA, and FLG bit 5 for the right; clears KON bits that have served |
| 30 | right echo write; echo position; noise; in every other sample looks at KON and KOFF |

Status: **test** for the 11 cycles between ENVX of voices 7 and 0 (`steps`) and for the KON clearing
(`key_on_poll`). The other cycles are **read**.

UNPINNED:

- Within one cycle the SPC700's access comes before the S-DSP's.
- At step 30 KON, KOFF and the noise come before voice 0's S3. [D] lists them after it.
- An S5 to S7 pair carries all of ENDX, so a program's write between them is lost whole. [D] says
  that such a write is lost, not whether other voices' bits are.
- FLG bit 6 is looked at in step 27 for both sides.
- Which samples look at KON: 62 and 126 cycles after timer 0's tick here. [D] says that it is 30 and
  94 after some power-ons and resets. This is chance, and belongs in `PowerOn` (`Dsp::odd`).

## Voices

| Fact | Source | Status |
|---|---|---|
| BRR: four filters, shifts 0 to 12; 13 to 15 give 0 or -2048; clamped to 16 bits, then 15 are kept | [D] | test (`waveform`, sample for sample) |
| Interpolation of four samples: the sum of three wraps, the last is clamped | [D] | test (`waveform`) |
| Each product there keeps one bit below the 15; [D] seems to drop it before the sum | - | UNPINNED |
| The table's 512 values: made by `tools/gen/gauss.py`, not read from a page this time | - | read |
| Pitch 4096 is 32 kHz; the position is held to 7FFF | [D] [W] | test (`pitch`), but for the limit |
| PMON adds pitch * (output of the voice before / 32) / 1024; not for voice 0 | [D] | test (`modulation`) |
| Key on: five silent samples, twelve samples decoded in the middle three | [D] | read |
| KON is looked at in every second sample; the chip's copy is cleared 63 cycles later; a second write replaces the first | [D] | test (`key_on_poll`) |
| KON with KOFF set, or with FLG bit 7: no sound | [D] | test for KOFF (`adsr`) |
| ENDX is set as the last samples of an end block are decoded, cleared by key on (which wins) and by any write | [D] steps | test for the clearing (`end`) |
| [D] also says that ENDX is set at the *start* of the end block. Its step list and its BRR part say otherwise | [D] | UNPINNED |
| An end block without the loop flag silences the voice as soon as its header is read; decoding goes on | [D] | test (`end`) |
| Envelope rates, offsets and the counter from $77FF down | [D] [W] | test for rates 20, 24, 27; the rest read |
| The next value is worked out in every sample and kept only when due, but ends attack or decay, and steers the bent line, at once | [D] | test for decay (`adsr`) |
| With ADSR off, GAIN's top three bits serve as the sustain level | [D] | read |
| Release: 8 less in each sample | [D] [W] | test (`adsr`) |
| ENVX shows the envelope after the move of the same sample | [D] steps | UNPINNED |
| Noise: 15 bits from $4000, taps 0 and 1; rates as the envelope's | [D] | test (`noise`) |
| Products with a volume keep 16 bits, so -32768 * -128 wraps | [D] | read |

## Echo and output

| Fact | Source | Status |
|---|---|---|
| The echo comes back 512 * EDL samples later; EDL 0 uses four bytes | [D] | test (`echo`, `echo_memory`) |
| EDL counts only as the buffer starts over; ESA counts one sample late | [D] | read |
| FIR 0 weighs the oldest sample; seven sums wrap, the last is clamped, the low bit goes | [D] | test for FIR 7 alone |
| FLG bit 5 stops writes, bit 6 mutes; the echo goes on under both | [D] | test (`echo_memory`, `noise`) |
| Sums over voices are clamped after each voice | [D] | read |
| RESET keeps the registers, FLG acts as $E0; ENVX, OUTX and ENDX read 0 | [D] | read |
| Registers at power-on: 0 here, chance on a console | [D] | UNPINNED |

## Timers, ports and the test register

| Fact | Source | Status |
|---|---|---|
| Timers 0 and 1 tick each 128 cycles, timer 2 each 16; that divider never stops | [S] | test (`timers`) |
| Target 0 is 256; the count has 4 bits, and reading clears it | [S] [W] | test (`timers`) |
| Only turning a stopped timer on clears it; writing 1 over 1 does not | [S] [C] | test (`timers`) |
| A tick in the cycle of a read counts after it, so none is lost | [C] | read |
| Counts are $F at power-on and 0 after RESET; RESET keeps the targets | [S] | read |
| $F1 bits 4 and 5 clear ports 0-1 and 2-3; bit 7 shows the boot program | [W] | test (`ports`, `start_state`) |
| [S], as summed up, names those two bits the other way round | [S] | [W] taken |
| $F2 reads without its top bit; S-DSP registers $80 up are read-only mirrors | [S] [W] | test (`registers`) |
| $F0 counts only while the direct page is 0. Bit 0 set or bit 3 clear stops the timers | [S] [W] | test (`test_register`) |
| $F0 bit 1 clear stops writes to RAM, the echo's too, but not under $F0-$FF | [S] | test for the processor |
| $F0 bits 4-5 slow RAM, 6-7 registers, boot program and inner cycles: 1, 2, 5, 10 cycles | [T] | test for 1 and 2 |

UNPINNED: which of the cycles of a slowed access does the access (the last here); that timers and
S-DSP keep their pace meanwhile ([T] has another formula for the timers, and doubts it); what a read
gives while $F0 bit 2 has RAM off ($FF here); lock-ups at the slowest speeds, which some consoles have.

Left out: when both processors use one port in the same moment, a console can read a mix of the old
and the new byte ([S], [W]). Here each side reads the whole byte that was written last.

## The boot program

`tools/gen/boot.py` writes it from the documented protocol [W]. **test** (`upload`): blocks of 1, 2,
127, 128, 255, 256, 257, 511, 512, 513 and 1000 bytes arrive whole and touch no byte after them; the
value between blocks may be 2, 35 or 126 past the last count; the jump lands; and a program that jumps
to $FFC0 gets a second upload. A program starts with the stack at $EF and page 0 clear but for the
address at $00 (`start_state`).

UNPINNED: its timing, and A, X, Y and the flags as a program starts, are its own. A run that has to match
a console needs `--ipl` with a dump.
