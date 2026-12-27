# The picture unit

What `crates/ppu` does, where each fact comes from, and whether a test looks at it.

`tests/test_picture.py` shows scenes on the emulator with a small program of ours and draws the same
scenes with a second renderer, `tests/picture/reference.py`. That one was written from the documents,
and it is plain and slow. Every pixel must agree. This finds slips in either renderer. It cannot find
a rule that the documents have wrong, or that we read wrongly twice: nothing here has been compared
with a real console.

    SNESBREAKER=path/to/snesbreaker python3 tests/test_picture.py              (ca65, ld65, Pillow)
    SCENES=200 SNESBREAKER=... python3 tests/test_picture.py TestScenes.test_random
    python3 -I tests/screens.py path/to/snesbreaker path/to/PeterLemon/SNES PPU

Sources:

- **W**: the SNESdev wiki, https://snes.nesdev.org/wiki/ and the page's name
- **A**: anomie's regs.txt, revision 1157; much of it is at https://wiki.superfamicom.org
- **F**: fullsnes, https://problemkaputt.de/fullsnes.htm , and the port's number

Tests:

- **random**: `test_random`, whole frames of random memories and registers, in all eight modes, half of
  them with registers changed between lines by HDMA
- **sizes**, **limits**, **offsets**, **mode 7**, **mosaic**: the other tests of `TestScenes`
- **ports**: `test_ports`, what a program reads back
- **screens**: reference pictures of PeterLemon's programs, taken with emulators

## Sprites

| Fact | Source | Test |
|---|---|---|
| Up to 32 on a line, found from the first sprite on; later ones are lost | W Sprites; A | limits, random |
| Up to 34 tiles, fetched from the last sprite found, each from left to right even if turned over; so the tiles that are lost are in front | W Sprites, Errata; A | limits, random |
| Only sprites and tiles that reach the screen count, but at X = -256 a sprite and all its tiles do | W Sprites, Errata; A | limits, random |
| With OAMADDH bit 7 the first sprite is the one that the OAM address points at | W PPU registers; A | limits, random |
| That is the address that steps, not the one that was written | A | no |
| Y wraps at 256, and a sprite shows one line below its Y | W Sprites | sizes, random |
| Sizes 6 and 7 are 16x32 with 32x64 and with 32x32 | F 2101h | sizes, random |
| The halves of a tall sprite turn over separately | W Errata; A | sizes, random |
| With interlace a sprite has half its height, and 16x32 shows only its upper half | F 2133h; W Errata | sizes, random |
| Tiles wrap within a row of 16 and within their table; the second table is 1 to 4 times 4096 words on | W Sprites; A | sizes, random |
| Of two sprites the earlier is in front, and its priority counts, whatever the other's | W Sprites; A | random |
| Palettes 4 to 7 alone take part in colour math | W Errata, PPU registers | random |
| $213E bit 6 is set as the 33rd sprite is looked at, two dots a sprite, on the line before; bit 7 at the start of the line itself | F 213Eh | ports, to about half a line |
| The flags end with vertical blank, but stay in forced blank | F 213Eh | ports |
| Sprites are looked at and fetched for the next line, so a change of OBSEL or of forced blank takes effect a line later | not modelled: UNPINNED | no |
| The time flag is also set wrongly in one case that the maker's manual describes | W Errata; not modelled | no |

## Backgrounds

| Fact | Source | Test |
|---|---|---|
| Tilemaps, tiles, depths and palettes of modes 0 to 6; tiles of 16x16, which carry into the next row of tiles | W Backgrounds; A; F | random, screens |
| The order of layers and priorities in each mode | A, Backgrounds | random, screens |
| The first line shown is line 1, so a background appears one line higher than its scroll says | none that we read; the screens agree | screens |
| Modes 5 and 6: tiles 16 dots wide; the sub screen gives the left dot of each pixel | A | random, screens |
| Modes 5 and 6 with interlace: twice the lines, one field in each frame | A | random, screens |
| Offset-per-tile: not for the first column; bits 13 and 14 choose the background; the low three bits of the horizontal scroll stay; in mode 4 bit 15 chooses the direction | W Offset-per-tile; A | offsets, random |
| Its entries follow background 3's scroll but for the low three bits, and are 16x16 if that background's tiles are; in mode 6 they are always 8 pixels wide | W Offset-per-tile; A | offsets, random |
| Direct colour: BBGGGRRR and the palette's three bits below; background 1 only, in modes 3, 4 and 7 | A; F | random, mode 7 |

## Mosaic

| Fact | Source | Test |
|---|---|---|
| Blocks begin at the left edge and at line 1, and show their upper left pixel | A; F 2106h | mosaic, random |
| A new size waits until the row of blocks is finished | F 2106h | mosaic |
| The first background to get a mosaic in the middle of a picture starts a row at the current line | A, $2106; F does not say so, and A does not say F's rule: UNPINNED | no |
| In modes 5 and 6 a block of size X has 2X dots, and with interlace 2X half lines; so size 1 already joins two dots | A, $2106; F 2106h | mosaic, random |
| Mode 7's second background has its mosaic downwards by background 1's switch and across by its own | A | mode 7, random |

The picture of MosaicMode5 among the screens has blocks of X dots. Both documents say 2X, so the model
keeps 2X and the difference stands.

## Mode 7

| Fact | Source | Test |
|---|---|---|
| The sum of the products, each without its low six bits but for the one that steps with X | A, "Mode 7" | mode 7, random |
| Scroll less centre keeps its sign and ten bits | A; F | mode 7, random |
| Flips turn the screen before the matrix | A | mode 7, random |
| Past the edge: wrapped, transparent, or tile 0 | A; F 211Ah | mode 7, random |
| EXTBG: the second background is the first with bit 7 as its priority, and without direct colour | A | mode 7, random |

## Windows and colour math

| Fact | Source | Test |
|---|---|---|
| A window whose left edge is beyond its right one is empty; inverted, it is everything | A, $2126; F | random |
| Two windows are joined only if both are on | F | random |
| Half does not apply where the main screen was made black, nor where the sub screen was empty and the fixed colour stood in | A | random, screens |
| The backdrop has its own switch | W PPU registers | random |
| The left dot of a pixel, in high resolution, does as the pixel before did: with its main colour, or with the fixed colour if that was used there | A, "Hires math" | random, screens |
| The first dot of a line has no pixel before it, and gets no math | A calls it unknown; UNPINNED, but every line of four pseudo-hires screens agrees | screens |
| Brightness N is (N + 1)/16 | F 2100h | random, screens |
| Brightness 0 is 1/64 | F says black; a test program by undisbeliever (inidisp_brightness_0) says that a console is not. The amount is UNPINNED, after one screen | screens |
| Brightness takes time to change | W Errata; not modelled | no |

## Memories and ports

| Fact | Source | Test |
|---|---|---|
| OAM's first 512 bytes take words, the last 32 take bytes and repeat | W PPU registers; A | ports |
| The OAM address is loaded again as vertical blank begins, unless in forced blank | A; F 2102h | ports |
| and by a write to $2100 on that line while the screen is still blanked | A, $2100; F | no |
| While the picture is drawn the OAM address is somewhere else | A; F. Not modelled: a program that uses OAM then gets what it asks for. UNPINNED | no |
| CGRAM takes words of 15 bits; bit 7 of the high byte reads as PPU2's bus | W PPU registers; A | ports |
| CGRAM during drawing | the model lets every access through: UNPINNED | no |
| VRAM's read latch is filled when the address is written, and before each step | W PPU registers; A | ports |
| VMAIN: steps of 1, 32 and 128 after the low or the high byte; turning 8, 9 or 10 bits of the address | W; F 2115h | ports |
| VRAM takes nothing from line 0 until vertical blank, but the address steps. What the read latch holds then is UNPINNED: 0 here | W PPU registers | ports, writes within the picture |
| Scroll registers share latches: one for all, one more for the horizontal ones' low three bits | W PPU registers | no: only whole pairs are written |
| $2134-$2136: M7A times the last byte written to M7B, signed | W PPU registers | ports |
| $213C, $213D: low byte, then bit 8 with PPU2's bus; $213F starts them again and ends "latched" | W; A | ports, the line counter |
| $2137 and some write-only ports read as a bus: the CPU's or PPU1's | W PPU registers; A | ports, two of them |

## When a register takes effect

A write counts from the dot where the beam is. The real chips fetch tiles some dots ahead and look at
sprites a line ahead, so a write in the middle of a line may show a few dots elsewhere: UNPINNED. The
tests change registers only between lines.

## Pictures that differ

`KNOWN` in `tests/screens.py` has the reasons. Two of them are no pictures of what the ROM shows:

- InterlaceMoogle.png is the same file as the artwork in GFX/BG.png, with 2404 colours. The tiles, map
  and palette in the ROM's sources, decoded by a few lines of Python, give our screen in every dot of
  both fields.
- InterlaceFont.png has its rows of text at other distances than the ROM. Moved to where it fits best,
  1338 of 229,376 dots still differ. The second renderer, given the emulator's VRAM, draws our screen.
