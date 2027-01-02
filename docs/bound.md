# A lower bound that no search could give (`snesbreaker bound`)

[`snesbreaker search`](search.md) tries every input, so it can only speak of a few frames. This is about more than a
hundred, and it works in another way. Instead of inputs it looks at what one frame can bring at most.

## The result so far

It is about **the first hall of Bowser's castle in Super Mario World (USA)**, from the state in which
`tools/smw/star-road.sbm` enters it (after frame 30150) to x = 24C hexadecimal, the leftmost place from which the second door opens.
The movie needs 222 frames. There are three bounds, from the one that takes least for granted to the highest:

| Rules | An input that obeys them in every frame needs at least | How the rules are known |
| --- | --- | --- |
| *routine*, with a wall pushing him in every frame | **157 frames** | every way through the game's own code for speed, run meter, place and walls was tried |
| *routine* | **197 frames** | the same, but how often walls push is tested |
| *steady* | **204 frames** | tested only |

What holds for all:

| Part | How it is known |
| --- | --- |
| Who obeys the rules is never ahead of the fastest that the rules allow | theorem `sound`, in `crates/bound/proofs/Soundness.antt` |
| That fastest one is not at the goal after any fewer frames | contract of `fewest`, in `crates/bound/src/lib.rt` |
| The start and the goal are the ones named | measured |

So this is not yet a theorem about the game. It is one about everybody who obeys five rules, and the rules are short enough to
be checked against the game. A single frame of play that breaks one takes the bound away. Please send it if you find one.

## The rules

The theorem sees three numbers: the **place**, in 1/16 pixel; the **speed** to either side, in 1/256 of that a frame; and the
fullest that the run **meter** has been so far. A frame is *early* as long as the meter has never been full (112), and *late* after
that.

1. The place grows by at most the speed.
2. The speed grows by at most 384 early and 1536 late, but may always come to 1152, as in turning round.
3. The speed is never above a top, which is in the table.
4. The meter grows by at most 2 a frame,
5. and only if the speed was at least 8705.

| | Top speed, early | late | Allowance |
| --- | --- | --- | --- |
| *routine* | 9472, or 37 sixteenths of a pixel a frame | 13696, or 53.5 | 24 pixels |
| *steady* | 9216, or 36 | 12288, or 48 | 44 pixels |

**The allowance.** Edges of walls push him on by up to a pixel a frame on top of his speed. So the place is the furthest that he has
been, plus what is left of an allowance for a whole crossing. A push then uses up what he was given at the start. In *steady* the
allowance is also for speed above the top, which then counts as the top: running swings between 36 and 37 early and 47 and 49 late,
and flight reaches 51.

The allowance is the weakest rule, as nothing proves it. Under *routine* the most ever used was 8 pixels of 24, from two walls in
one crossing. Under *steady* it was 14.5 pixels of 44
at most, in 28 beam searches that wanted just that, and 9.5 when he was to fly as early as he can. In the low hall taking off costs more than
flight brings. But in a level with an open sky he keeps up 51.5 for hundreds of frames, as `ideal.py` below shows in level 15. So the
44 pixels are made to cover that here too: running at 37 until the meter is full, then flight at 51.5 to the end, and the 8 pixels from
walls, come to 41. (This page gave 208 frames with an allowance of 32 pixels for a while. That was too little for such a flight.)

**Without an allowance.** A wall pushes by one pixel a frame at most. So to show that he cannot be there within N frames, let him start
N pixels further on, and take one pixel back after each frame: a push then only makes up for what is taken. With N = 156 the theorem says
that he is not there after 156 frames, so he needs 157.

Where a push can happen at all is known in outline. The hall has three things with right-hand edges at his height before the goal, the two
number signs and the block between them. Elsewhere his body would have to be in the floor or the ceiling, and it was seen only in
the moment in which he hits the ceiling, or the block from below: 4 times in roughly 140,000 frames. That is tested, not shown.

## Every way through the game's code

    python3 -I tools/smw/speed.py BINARY ROM --state HALL

One routine of the game, at $00D5F2, changes his running speed and the meter, and random play can only show what it did, not what it
can do. So `tools/smw/speed.py` reads the routine from your ROM and goes through it for each speed that is a multiple of 1/2 up to the top,
with the rest of memory unknown: where it could branch either way it goes both, and it tries each entry of a table that could be meant.
Of 16,860 ends from 1522 starts all obey rules 2 to 5, and all speeds that come out are among those started from, so no others can arise.

Two more pieces of code got the same treatment. The one at $00DC4F moves him by exactly the whole units of his speed, for every speed
and fraction. The one at $00EA13 moves him by exactly one pixel to either side when he touches a wall. So rule 1 holds too, and a push is
never more than a pixel a frame. What is not shown is how often he can be pushed. That is the allowance.

That leaves these things, which the tool tests by playing at random and asking of every frame if it is one that the code allows:

- The ground is flat and not slippery, and he does not fly before the meter was full. In flight he counts as on one of two slopes.
- Nothing else changes speed, meter or place in this hall, except that walls take away the whole units of the speed.
- The tool itself reads the processor's instructions as the processor does.

In 208,919 frames of random play every frame was one that the code allows.

It was worth it. Before, the late top speed was given as 51.5, the most that a million frames of random play and a search for fast flight
had met. The routine allows 53.5.

## Trying to break them

    python3 -I tools/smw/bound.py BINARY ROM --rules routine --seconds 50 --seed 1 --state HALL

It follows the movie once, then presses buttons at random and checks each frame against the rules. That is how the rules came to be
what they are. The first ones had no late frames, no pushes and no turning, and random play broke each of these within a minute. A
later version took the speed to the right only, and was broken by running to the left, which also fills the meter.

*Routine* held in three rounds with the seeds 81 to 83: 470,848 frames in 2,074 runs, 135,794 of them after the meter was full, with no
more than 4.1 pixels of the allowance used. *Steady* held in six rounds with the seeds 61 to 66: 933,197 frames in 4,099 runs, 280,037 of them after
the meter was full.

Random play finds what is common, not what is rare. Glitches that take long to set up, such as being moved through walls, would
hardly be met this way.

## The rest of the route

    python3 -I tools/smw/ideal.py BINARY ROM tools/smw/star-road.sbm --places

This measures every room of the movie against the *steady* speeds on flat and empty ground, without an allowance. It is a
yardstick and no bound, since in the other rooms the rules were not tested, and slopes, springs and enemies can give more.
Long flight does, too: with the cape he goes at 51.5 where running gives 48, and catches up by a frame in fourteen.
It tells where time goes. Of the rooms that are mostly a run in one direction:

| Room | Frames to its far end | Yardstick | Behind | Why |
| --- | --- | --- | --- | --- |
| Level 2A | 1633 | 1630 | 3 |  |
| Level 27 | 1724 | 1716 | 8 | a jump to a higher ledge early on |
| Level 26, first | 1018 | 940 | 78 | some 40 in the pipe at the end, 16 in the water at x = 5F5, which is too wide for a jump |
| Level 25, Iggy's castle, first | 803 | 677 | 126 | two pits of lava under a low ceiling, crossed along a fence in short jumps |
| Level 15 | 1600 | 1561 | 39 | about 80 to get the feather and stand still while it works. Flying then wins half of it back |
| Level 13, first | 554 | 431 | 123 | has to go back to get under a brick wall |
| Level 13, second | 434 | 414 | 20 | the turn at the start |
| Level 59 | 1199 | 1170 | 29 | turns back at x = D37, near the end |
| Level 31, first hall | 220 | 218 | 2 |  |
| Level 31, second hall | 349 | 346 | 3 |  |
| Level 31, third hall | 379 | 348 | 31 | blocks and statues near the start keep the run meter from filling. A new search came out at the same frame |
| Level 31, last before the roof | 713 | 670 | 43 | no single place |

So nearly all that is left in these rooms is in the shape of the levels. The rooms that are not in the table are swum, scroll by
themselves, wait for something or go back and forth, and this says nothing about them.

## The command

    snesbreaker bound --start 640,0,0 --goal 9408 --early 384,9472 --late 1536,13696 --turn 1152 --meter 8705,2,112

- `--start` is place, speed and meter, `--goal` a place, `--early` and `--late` are gain and top speed, and `--meter` is the
  speed from which it grows, by how much, and when it is full. All are decimal.
- He starts at 256. The other 384 are the allowance of *routine*.
- It prints the number of frames. Nothing in `--late` may be less than in `--early`, as the theorem needs that; otherwise it refuses.
- `--limit` (1000000) ends the count. The answer is then the limit, which is still a lower bound. So is an answer that ends early
  because a number got too large.

`tests/test_bound.py` needs no cartridge. Players who obey random rules race against the answer, and the one who always takes the
most has to arrive exactly when it says.
