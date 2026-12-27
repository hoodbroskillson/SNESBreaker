# Timing

What the console's clockwork does, where each fact comes from, and how sure it is.

- **measured**: a program of ours in `tests/timing/` shows it in the model, against the documented
  number. The model is what was measured, never a real console.
- **documented**: a source says it; no test here looks at it.
- **UNPINNED**: no source that we could read settles it. The model does what is written here.

Run the tests with `SNESBREAKER=path/to/snesbreaker python3 tests/test_timing.py` (needs ca65 and ld65).

Sources, and the letters used below:

- **T**: https://wiki.superfamicom.org/timing , anomie's timing document
- **H**: https://wiki.superfamicom.org/dma-and-hdma , anomie's DMA document
- **R**: https://wiki.superfamicom.org/registers , anomie's register document
- **F**: https://problemkaputt.de/fullsnes.htm , nocash. Its chapter on timing could not be read here:
  the copy that we could fetch ends before it.
- **S**: the SNESdev wiki: https://snes.nesdev.org/wiki/Timing , `/MMIO_registers`,
  `/DMA_registers`, `/Errata`, `/Open_bus`, `/Controller_reading`

Units are master clocks, h counts from the start of a line, and a dot is 4 clocks.

## The beam

| Fact | Source | State |
|---|---|---|
| A line has 1364 clocks | T S | measured |
| NTSC without interlace: line 240 of field 1 has 1360 | T S | measured |
| PAL with interlace: line 311 of field 1 has 1368 | S | measured |
| 262 or 312 lines, one more in field 0 with interlace | T S | measured |
| Dots 323 and 327 have 6 clocks, and none do on the short line | T | measured, but S has four dots of 5 clocks instead; the two differ by at most a dot in what a latch shows |
| Long dots on the 1368-clock line | S | UNPINNED: treated as on other lines, with a 341st dot |
| $4212: horizontal blank from dot 274 to dot 1; vertical blank from h = 0 of line 225 (240) to h = 0 of line 0 | T | measured (not with overscan) |
| Reading $2137 latches the beam 4 clocks before the cycle's end; writing $4201 latches a dot later | T, the difference only | the difference is measured, the 4 clocks are UNPINNED |
| $2137 latches only while $4201 bit 7 is 1; its fall latches too | R S | the second is measured, the first documented |
| Interlace changed in mid-frame counts from the next end of a line | | UNPINNED |
| Overscan changed in mid-frame: $4212 follows at once; the NMI flag rises only if the line where blank starts begins under that setting | | UNPINNED |

## Pauses for refreshing WRAM

| Fact | Source | State |
|---|---|---|
| 40 clocks a line | T S | measured |
| At h = 538 on the first line, then at the multiple of 8 clocks later that is nearest to 536: 534 and 538 in turn | T | measured |
| Other CPU revisions refresh elsewhere: https://nesdev.nes.science/f12/t14196.xhtml says that revisions differ, not how | | UNPINNED |
| It starts when the CPU's cycle, or DMA's byte, has ended | | UNPINNED |

## NMI

| Fact | Source | State |
|---|---|---|
| The flag rises at h = 2 of line 225 (240) | T | measured |
| It falls at h = 0 of line 0, or when $4210 is read | T S | measured |
| Turning NMI on while the flag is up gives an NMI at once, and none if $4210 was read | S (Errata) | measured |
| An NMI that comes in a DMA is taken after it, even if the line is high again by then | T | measured |
| Clearing $4200 bit 7, or reading $4210, in the very cycle in which the flag rises: the CPU still takes the NMI | | UNPINNED |
| Reading $4210 as the flag rises clears it. $4211 has a short hold (below); F tells of none for $4210 | | UNPINNED. PeterLemon's StarWars polls $4210: with a hold it would run 15 frames ahead by frame 263 |

## Timer IRQ

| Fact | Source | State |
|---|---|---|
| Hits 14 + 4 x HTIME clocks after a line's start; for HTIME 338 and 339 that is in the next line | T | measured |
| For HTIME 0, and with V alone, 1374 clocks after the start of the line before: h = 10 | T | measured |
| After the short line that makes h = 14 | T, by its formula | UNPINNED |
| HTIME over 339, or VTIME past the last line, never hits | S | measured |
| Dot 153 never hits on the short line and on a frame's last line | T | measured |
| Turning the timer on just before the hit still gives it | T | documented |
| Reading $4211 clears it, but not in the first 4 clocks ("4-8" in the source) | F | measured with 4; the exact length is UNPINNED |
| Clearing both timer bits of $4200 clears the flag | T F | documented |

## When the CPU looks

| Fact | Source | State |
|---|---|---|
| NMI and IRQ are looked at just before an instruction's last cycle | T | measured in part, by CLI and by NMI after DMA |
| CLI, SEI, PLP, SEP and REP change I too late for their own check; RTI does not | T | CLI measured, the others documented |
| NMI goes before IRQ | T | documented |
| An interrupt's first cycle is the fetch of the opcode that will not run, and not an internal one | T | measured |
| WAI ends 12 clocks after the cycle that sees the line, also with I set, and then without an interrupt | T | measured |
| RESET's own first cycles | | UNPINNED: two internal ones |

## DMA

| Fact | Source | State |
|---|---|---|
| After the write to $420B the CPU runs one more cycle | T S | measured |
| Then 2 to 8 clocks up to a multiple of 8 since reset; 8; 8 for each channel; 8 for each byte | T | measured |
| Then 2 to 8 clocks until the whole pause is a multiple of the CPU's *next* cycle | T | measured, with next cycles of 6 and 8 |
| A refresh inside the DMA counts as part of that pause | | UNPINNED |
| Where in its 8 clocks a byte is read and written: both at the end | T says it is unknown | UNPINNED |
| The count ends at 0, 0 means 65536, the bank stays | H S | the first is measured, the others documented |
| The A bus reaches no registers, and WRAM cannot be on both ends | H S | measured |

## HDMA

| Fact | Source | State |
|---|---|---|
| Set up at about dot 6 of line 0, run at about dot 278 of lines 0 to 224 (239) | T H | the lines are measured; the request at h = 20 and h = 1104 is UNPINNED within about 8 clocks |
| Overhead of "about 18": the same two alignments as DMA's, and 8 | T H | measured, taken as that sum |
| Set-up: 8 a channel, 24 if indirect | T H | measured |
| Each line: 8 a channel that still runs, 16 for a new indirect address, 8 a byte, and nothing if none runs | T H | measured |
| All channels move their bytes first, then all of them read their tables | https://github.com/undisbeliever/snes-test-roms , a comment in hdma-timing-demonstration.asm | documented |
| A table that ends on the last running channel gives only the high byte of its indirect address, over a low byte of 0, and saves 8 clocks | H | measured |
| Whether that also holds in the set-up. H tells of it for the lines only | | UNPINNED: it does not |
| HDMA ends a DMA on the same channel, and holds up others | H | measured |
| $420C is read when the CPU's cycle has ended | | UNPINNED |

Known faults of real CPUs that are **not** modelled (S, Errata): the crash of revision 1 when a DMA
ends as HDMA begins; the lost DMA of revision 2 after HDMA to $2100; and the HDMA that stops for a
frame when a DMA whose last byte was 0 ends as HDMA is set up. The console here calls itself
revision 2 in $4210.

## Controllers

| Fact | Source | State |
|---|---|---|
| The automatic reading begins between dots 32.5 and 95.5 of the first line of blank, at dot 74.5 in the first frame, and then at multiples of 256 clocks later | T, https://tasvideos.org/Forum/Posts/347136 | measured over six frames |
| It takes 4224 clocks, while $4212 bit 0 is 1 | T | measured |
| Inside: the results are cleared and the strobe is up for 128 clocks; then every 256 clocks a bit is taken, and shifted into $4218-$421F 128 clocks later | described in https://github.com/rmstdope/neser/pull/3231 after another emulator; it adds up to 4224 | UNPINNED |
| So $4218 shows half-shifted words while busy. T only calls them unreliable | | UNPINNED |
| Reading $4016 in that time takes bits away from it | S says it clocks the pads | documented |
| Turning it on late, or off while it runs: on is looked at only as it begins | | UNPINNED |
| $4016 bits 7-2 and $4017 bits 7-5 are open, $4017 bits 4-2 are 1 | S | measured |
| After sixteen bits a pad sends ones; an empty port sends 0 | S for the empty port | the first is measured, the second documented |
| Each port has a second data line, bit 1 of $4016 and $4017, which $421C-$421F show. A multitap puts a second pad there | the same page as below | documented |
| A multitap's second line is 1 while the strobe is up, and its pads send a one as their seventeenth bit | https://snes.nesdev.org/wiki/Multitap , for port 2 | as said there |
| It sends ones after the seventeenth, and does the same in port 1 | | UNPINNED |

The pads that a real one shows when $4201 selects its other two are
**not** modelled: the first two are always there. An `Input` says which ports have a multitap, and in a
movie `----` in place of the third or fourth pad says that a port has none.

## Multiplication and division

| Fact | Source | State |
|---|---|---|
| A product is there 8 CPU cycles after $4203, a quotient and remainder 16 after $4206 | T S | measured, on the very cycle |
| Before that the registers show the work so far, one bit a cycle | T S | the steps themselves are UNPINNED |
| Dividing by 0 gives $FFFF and the dividend | S R | measured |
| Writing again while one is running gives wrong results (S, Errata) | | which ones is UNPINNED |
| It waits while the CPU does | T | documented |

## Reset, open bus, speed

| Fact | Source | State |
|---|---|---|
| RESET sets $4200, $420B, $420C and $420D to 0 and $4201 to $FF | F | documented |
| It keeps WRAM, $4202-$420A and $43xx | F | measured for WRAM, $4202 and $4315 |
| It brings the beam to a known place, so a program runs the same after each | T | measured. Which place is UNPINNED: line 0, h = 0, field 0 |
| At power on consoles differ: https://forums.nesdev.org/viewtopic.php?p=305289 | | `PowerOn` has `v` and `h` for it |
| An address with nothing behind it reads as the last byte on the bus | S | measured |
| The CPU's own registers do not put their byte on that bus. Their open bits show the last byte that the CPU *read*, even after a write | S, as a suspicion | measured where both agree; the difference is documented only |
| Bytes on the bus fade in about two frames | S | not modelled |
| Internal cycles leave the bus alone | https://wiki.superfamicom.org/open-bus | documented |
| 6, 8 or 12 clocks an access; $420D makes banks $80-$FF take 6 for ROM | T S | documented |
