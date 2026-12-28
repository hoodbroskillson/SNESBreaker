# Code through the controllers in Super Mario World

`tools/smw/credits.sbm` is a movie from power on. In Yoshi's Island 2 it makes the processor leave the
game's code, slide through addresses with nothing behind them, and arrive at $4218, where the
controllers' buttons can be read. From there the buttons are the program. The program here switches the
game to its staff credits; nothing in memory is ever forced from outside.

    snesbreaker run ROM --movie tools/smw/credits.sbm --frames 5200 --peek 0100 --peek 13C6 --png credits.png

$7E0100 is then 1B, the staff roll, and $7E13C6 is 08. With no more buttons it goes on to the pictures
of the enemies and to "The End", about 15,000 frames later.

The glitch and the way through the open bus are not ours. They are those of the published and
console-verified [speedrun 6432S](https://tasvideos.org/6432S), of which only summaries could be read from
where this was written. The way of playing, the last stretch and the program were found here.

## What happens

1. Yoshi's tongue catches a coin (sprite 21) in slot 9 in the frame in which Mario collects it. The tongue
   now holds a slot that is empty.
2. While it holds on, the camera comes to where a Chargin' Chuck (sprite 91) is loaded, into slot 9.
3. Yoshi swallows the Chuck, which the game never expects. $01C4BF treats it as a power-up and takes a
   jump from beyond the end of the table at $01C554: to $01:4A13.
4. Nothing answers there, so each read gives the last byte on the bus. The instructions that result are
   ORA ($01,X), ORA [$17],Y, ASL $06, INC $FEFE,X, COP, and the first three again, then JSR ($FCFC,X) to
   $01:2626, ROL $26, a few more, and SED up to $01:4016.
5. $4016 is read as an instruction. With a multitap in port 1 it is FB, XCE, which turns on the 6502
   emulation. BRK and COP now lead to a bare RTI and do no harm.
6. $4017 is FF, SBC $FFFFFF,X, which reads $0008; that makes the next one ORA [$07], and that leaves 4B,
   PHK, in the open addresses up to $420F.
7. $4210 is 42 and $4212 is 02: WDM and COP, two bytes each. $4214 to $4217 hold the last division, for
   the tongue's length: four times 0, two BRKs. So the tongue must have caught the coin at a length that
   is a multiple of four. At other lengths the program is thrown off at $4214.
8. $4218 is E0, CPX, which skips $4219. $421A is the first byte that is free.

## The program

Eight bytes a frame, from $4218. The last five are always STZ $10, WAI and BRA $4218, so that the
branch can be read from the old frame's buttons or the new one's. $7E0010 at 0 makes the game's own
interrupt take its long way, by the end of which the automatic reading is over; otherwise the processor
sees half-shifted words. WAI also wakes at the interrupt on line 36, so each frame's program runs twice
and must not mind.

| Frame | Bytes | |
|---|---|---|
| 1 | E0 41, FB, 64 10, CB, 80 F8 | XCE: leave the emulation |
| 2 | A2 08, D8, 64 10, CB, 80 F8 | LDX #8; CLD |
| 3 | 0B AB, EA, 64 10, CB, 80 F8 | PHD; PLB: data bank 0 |
| 4 | 20 20 CA, 4C 72 80, 80 F8 | JSR $CA20 sets $0100 to 18 and $13C6 to X; JMP $8072, the main loop |

## Bigger programs

    python3 -I tools/smw/ace.py PROGRAM MOVIE [--idle FRAMES]

This makes a movie that puts a file at $7F0000 and jumps there, with the same way in. Three bytes a
frame are enough to write a small loader to $0B00, a byte in two frames, since LDA #n and STA $0Bxx may
each run twice. The loader then turns the interrupts off and copies all four words of each frame. The
picture stands still meanwhile and the music goes on.

A program of 30,602 bytes is loaded 7889 frames after power on, of which 3826 are its own bytes. It was
compared in work RAM with the file and was the same.

## What it rests on

- **Two multitaps**, one in each port, with four pads. Their documentation speaks of port 2 only.
- **Buttons a real pad cannot press.** The words need the four lowest bits, which a pad always sends as 0,
  and left with right. On a real console it takes a device that plays the movie into the ports.
- **What the open bus holds at $4000-$43FF.** The model gives the last byte the CPU *read* there, even after
  a write. Its source calls that a suspicion. The movie does not need it to be right: with the model
  changed so that written bytes show there too, and also with one bus for everything, `credits.sbm` still
  reaches the staff credits, in the same 3927 frames. In between the slide takes another path.
- The value left in $4214 to $4217 by a finished division, and the bits of $4210 and $4212 that are open.
- When the automatic reading begins and ends, in [timing.md](timing.md).
- **The state at power on.** It is `PowerOn::nominal`. The movie still works with work RAM, VRAM or sound
  RAM at 0, or the sound clock half a cycle later. With the beam at line 100 at power on it does not.

It has not been tried on a console or in another emulator.
