# Searching for the shortest input (`snesbreaker search`)

The search starts from one state of the console and tries inputs, shorter ones first, until one of
them meets a goal in WRAM. What it finds is then the shortest there is, within the limits below, and
what it does not find is not there.

```sh
snesbreaker search ROM [--load-state FILE] [--start-movie FILE] [--start-frames N] \
    --buttons SET[,SET]... --goal COND... [--avoid COND]... --max-depth N [--max-states N] \
    [--threads N] [--write-movie FILE] [--beam N --score PLACE[,PLACE]... [--score-min]]
```

- **The start** is power-on, or the savestate, followed by the start movie, or its first N frames.
  With `--start-frames` longer than the movie, or without a movie, the rest are frames with no button.
- **A move** is one SET of buttons on controller 1, held for one whole frame; controller 2 stays
  released and RESET is not pressed. A SET is `-` for none, or names joined by `+`: `right+y`.
- **A frame** ends when vertical blank begins, as in `run` and in movies.
- **PLACE** is an address in WRAM in hexadecimal, `100` or `7E0100`, then `.w` or `.l` for two or three
  bytes, low byte first, then `&MASK`: `15&80`. **COND** is a PLACE, one of `== != < <= > >=`, and a
  hexadecimal number. Numbers are compared without sign. Quote it from the shell.
- **The goal** is reached when all `--goal` conditions hold as a frame ends. An input is refused if any
  `--avoid` condition holds at any frame's end on its way, the start and the end included.
- `--max-states` (20000) is the most states kept in all, or in one layer of a beam search.
- `--threads` (one for each processor) is how many consoles play side by side. It changes nothing but the
  time: results are taken in a fixed order.
- `--write-movie` writes the start movie and the input found. Play it with `run`, and with the same
  `--load-state` and power-on options.

## What the answers mean

"No input" below means none made of the given button sets, from this start, that passes no state to be
avoided.

| Last lines | Exit code | Meaning |
|---|---|---|
| `found depth D` | 0 | This input reaches the goal in D frames, and no input does in fewer. It was played again from the beginning, without the search's savestates, before this was printed. |
| `none within depth D` | 1 | No input of D frames or fewer reaches the goal. |
| `none of any length` | 1 | No input of any length does: every state that can be reached was tried. |
| `gave up at N states, none within depth D` | 2 | The limit was met. No input of D frames or fewer reaches the goal. Longer ones were not all tried. |
| `no answer` | 3 | A check failed. This says nothing about the game. |
| usage, or a file that cannot be read | 3 | |

`none of any length` is rare, because consoles hardly ever come back to a state: the sound unit's
clock alone keeps them apart. It is what comes out when every way on is avoided.

A result is about one start, one list of button sets and buttons that change only between frames. It is
no bound for a whole game: another start, another button, or, in a game that reads the controllers at
other times than once a frame, a change within a frame could do better.

## Beam search gives upper bounds only

`--beam N --score PLACE,..` keeps only the N best states of each depth. Scores are the places written one
after another, the first the most significant; larger is better unless `--score-min`. It can go much
deeper. What it finds works, and is played again too, but a shorter input may exist; when it finds
nothing, that shows nothing (exit code 2). Its code cannot produce one of the answers above.

## Why to believe an answer

1. **States are never confused.** A state is the bytes of its savestate. The table finds candidates by a
   hash and compares every byte before it calls two the same; that it does is a contract
   (`intern_with_hash` in crates/search/src/table.rt). On top of that, `Store::put` reads back what it
   kept and compares it with the whole savestate, so a mistake in the paging below stops the search.
2. **A separate checker decides.** The search records, for every state and every move, where the frame led.
   `certify` (crates/search/src/check.rt) reads only that record. Its contract, `Checked`, says that
   each answer comes with a complete record: for `found` at depth D, every state on record at a depth
   below D-1 had every move tried, each led to a state on record or to one to be avoided, none won, and
   the path found is on record. If the record falls short, there is no answer.
3. **A theorem says what a complete record means.** `sound` in crates/search/proofs/Soundness.antt: for
   any game (a kind of state and a step for each move), if the record is true to it and `Checked` holds,
   the answer means what the table above says, for every input. Its core is that all states an admissible
   input can pass through in d moves are on record.

Items 1 (the table), 2 and 3 pass the prover's trial, and so does the whole crate as `#![total]`: no
panic, always ends. A trial is not a proof; only a build with Bazel gives a verdict.

**What is assumed**, and not in any contract:

- The record is true (`Faithful`): that the few lines in `Player::play` (crates/search/src/play.rt),
  `play` (src/search.rt), which spreads the frames over threads, and `Search::note` write down for each
  state and move what that frame did. That needs a formal account of `Snes::cycle`.
- A savestate holds everything that matters later, so that loading one gives a console that behaves
  as the one saved. The replay of a found input does not rely on this, but its minimality does, and
  so does every negative answer.
- The model is like the real console, and the compiler, the command line and the movie files are right.

`tests/test_search.py` checks all of it together from outside. It plays every input one by one with
`snesbreaker run`, and compares the shortest one *and the number of different states first met at each
depth* with what the search printed.

## Measurements

Super Mario World (USA), Mario standing in Yoshi's house, 1760 frames from power-on. Five button sets:
`-`, `right`, `right+y`, `right+b`, `right+y+b`. How soon can he be one whole pixel to the right?

| Depth | New states | Frames played | Met before |
|---:|---:|---:|---:|
| 1 | 5 | 5 | 0 |
| 2 | 25 | 25 | 0 |
| 3 | 125 | 125 | 0 |
| 4 | 553 | 625 | 72 |
| 5 | 2,367 | 2,765 | 398 |
| 6 | 3,235, then found | 3,431 | 195 |

Six frames: `right,right,right,-,right,-`. All 3,906 inputs of five frames or fewer, each played on its
own from the start, fail as well, and give the same numbers of new states at depths 1 to 5.

In a level, from its first frame (frame 1656 of `tools/smw/yoshis-island-2.sbm`, Mario at x = 10 hex):

| Goal | Button sets | Fewest frames | Frames played | Time, four cores |
|---|---|---:|---:|---:|
| x >= 12 hex | `-`, `right`, `right+y`, `right+y+b` | 8 | 39,973 | 57 s |
| x >= 14 hex | `-`, `right`, `right+y` | 10 | 34,216 | 50 s |

- **What keeps states apart.** At first nearly every input makes a state of its own; at depth 10 of the
  second search a fifth of the frames led to a known one. Three things multiply: where Mario is and how
  fast, which depends on the order of the buttons; the last buttons, which the game remembers for a frame;
  and where in its waiting loop the CPU stood when the picture ended. To take states as one that differ
  only in WRAM that is always written before it is read (rubbish under the stack, work space) was tried. It
  is sound, but saved only a fifth of the states at depth 9 and none at depth 10, and cost more than it saved.
- **Memory.** A savestate has 266 KB, but states are alike: each different page of 128 bytes is kept once,
  and so is each list of pages. In the search above that comes to about 0.6 KB a state.
- **Speed.** On four shared cores the search plays about 780 frames a second (1284 frames in 1.65 s),
  and one core about 290. A plain run without a picture plays about 370 on one core. Of that a quarter is
  the clock with the beam and the sound unit's cycles, and most of the rest the two processors.
