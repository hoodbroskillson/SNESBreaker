# The pipe

`snesbreaker pipe ROM` keeps a console running and obeys one command a line on standard input, with
one line back on standard output for each. A program outside can play, look into memory, go back,
and search. `tools/smw/console.py` is a client in Python. The idea is from RATNes'
[`ratnes pipe`](https://github.com/mikolalysenko/ratnes); the commands here are fewer.

    snesbreaker pipe ROM [--load-state FILE] [--region ntsc|pal] [--ipl FILE] [--power-on-... N]

The first line out is `ok snesbreaker-pipe 1`. After that every answer starts with `ok`, or is
`err` and a reason; a command that is refused changes nothing. `quit`, or the end of the input,
ends the program.

A pad is four hexadecimal digits, as $4218 shows it:

| 8000 | 4000 | 2000 | 1000 | 0800 | 0400 | 0200 | 0100 | 0080 | 0040 | 0020 | 0010 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B | Y | Select | Start | Up | Down | Left | Right | A | X | L | R |

PADS below is two of these, for the first controller of each port. After `taps` has put a multitap into
a port PADS is four, in the order of $4218, $421A, $421C and $421E; the word for a line that has no pad
must be there but does nothing.

A frame ends when vertical blank starts, as in `snesbreaker run`. A place is `ADDRESS` or
`ADDRESS:COUNT`: the address in hexadecimal inside work RAM, 00000 to 1FFFF for $7E0000 to $7FFFFF,
and the count of bytes in decimal.

| Command | What it does | Answer |
|---|---|---|
| `step PADS [COUNT]` | holds these for COUNT frames, 1 if not given | moved |
| `reset PADS` | one frame, with RESET pressed at its start | moved |
| `play PAD1 PAD1 ...` | one frame for each word; the other pads are idle | moved |
| `taps A B` | 1 or 0 for each port: whether it has a multitap from here on. `load` does not change it | `ok` |
| `trace PADS PATH` | one frame, with a line in the file for each instruction, below | moved |
| `watch PLACE ...` | chooses the bytes that every `moved` ends with | moved |
| `peek PLACE ...` | reads work RAM | `ok` and one hexadecimal word a place |
| `save SLOT` | keeps the state in memory, slots 0 to 65535 | moved |
| `load SLOT` | goes back to it | moved |
| `drop SLOT` | forgets it | `ok` |
| `movie PATH` | writes the inputs since power on that led here, for `run --movie` | `ok BYTES` |
| `save-file PATH` | writes a savestate, for `run --load-state` | `ok BYTES` |
| `load-file PATH` | goes to one | moved |
| `picture on` or `off` | whether the frames after this are drawn; off at first | `ok` |
| `png PATH` | writes the last frame, if it was drawn | `ok BYTES` |
| `hash` | a hash of the state, the one that `run --hash` prints | `ok HASH` |

A line of `trace` has the bank and address of the instruction and its first byte, and then the state
before it: `014016 FB A=4A5F X=0009 Y=0074 S=01E6 D=0000 B=01 P=F9 E=0 V=58 H=630`, where V is the line
of the picture and H the clock within it.

`moved` is `ok FRAMES` and then the watched places. FRAMES counts from power on along this line of
play, so `load` takes it back. After `load-file` it counts from that state, and `movie` is refused,
because nothing says how that state was reached.

A state is about 266 KB; `save` and `load` take well under a millisecond. `step` without pictures
ran 650 frames a second of Super Mario World on a machine with nothing else to do.

`step` and `play` leap over turns of a loop in which a game only waits, for the next picture say, and
let the sound unit catch up afterwards (`crates/snes/src/leap.rt`). That changes no state: `trace`,
like `snesbreaker run`, plays every cycle, and `tests/test_leap.py` compares the two.
