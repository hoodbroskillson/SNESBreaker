# A lower bound that no search could give (`snesbreaker bound`)

[`snesbreaker search`](search.md) tries every input, so it can only speak of a few frames. This is about more than a
hundred, and it works in another way. Instead of inputs it looks at what one frame can bring at most.

## The result so far

**The first hall of Bowser's castle in Super Mario World (USA), from the state in which `tools/smw/star-road.sbm` enters it
(after frame 30150) to x = 24C hexadecimal, the leftmost place from which the second door opens: an input that obeys the
rules below in every frame needs at least 208 frames.** The movie needs 222.

| Part | How it is known |
| --- | --- |
| Who obeys the rules is never ahead of the fastest that the rules allow | theorem `sound`, in `crates/bound/proofs/Soundness.antt` |
| That fastest one is not at the goal after any fewer than 208 frames | contract of `fewest`, in `crates/bound/src/lib.rt` |
| The game obeys the rules | **tested only**, by `tools/smw/bound.py` |
| The start and the goal are the ones named | measured |

So this is not yet a theorem about the game. It is one about everybody who obeys five rules, and the rules are short enough to
be checked against the game, by more tests or, some day, by a proof about its code. A single frame of play that breaks one
takes the bound away. Please send it if you find one.

## The rules

The theorem sees three numbers: the **place**, in 1/16 pixel; the **speed** to either side, in 1/256 of that a frame; and the
fullest that the run **meter** has been so far. A frame is *early* as long as the meter has never been full (112), and *late* after
that.

| | early | late |
| --- | --- | --- |
| The place grows by at most the speed | | |
| The speed grows by at most | 384 | 1536 |
| but may always come to 1152, as in turning round, and counts at most as | 9216 | 12288 |

The meter grows by at most 2 a frame, and only if the speed was at least 8705.

He does get a little further than that. Running swings between 36 and 37 sixteenths of a pixel a frame early and 47 and 49 late,
flight reaches 51, and edges of walls push him on by up to a pixel a frame. So the place is the furthest that he has been, plus what
is left of an allowance of 32 pixels for a whole crossing. What he gets beyond the table uses up what he was given at the start.
Without the allowance the answer would be 219.

The allowance is the weakest rule. The most ever used is 14.5 pixels, in 28 beam searches that wanted just that, and 9.5 when he was to
fly as early as he can. Flight costs more on the way up than it brings, which is why it does not add up frame after frame, but
nothing proves that.

## Trying to break them

    python3 -I tools/smw/bound.py BINARY ROM --seconds 50 --seed 1 --state HALL

It follows the movie once, then presses buttons at random and checks each frame against the rules. That is how the rules came to be
what they are. The first ones had no late frames, no pushes and no turning, and random play broke each of these within a minute. A
later version took the speed to the right only, and was broken by running to the left, which also fills the meter.
The rules as they stand held in six rounds with the seeds 61 to 66: 933,197 frames in 4,099 runs, 280,037 of them after the meter was
full, with at most 5.6 pixels of the allowance used. The 28 beam searches mentioned above broke none either.

Random play finds what is common, not what is rare. Glitches that take long to set up, such as being moved through walls, would
hardly be met this way.

## The command

    snesbreaker bound --start 768,0,0 --goal 9408 --early 384,9216 --late 1536,12288 --turn 1152 --meter 8705,2,112

- `--start` is place, speed and meter, `--goal` a place, `--early` and `--late` are gain and top speed, and `--meter` is the
  speed from which it grows, by how much, and when it is full. All are decimal.
- He starts at 256. The other 512 are the allowance.
- It prints the number of frames. Nothing in `--late` may be less than in `--early`, as the theorem needs that; otherwise it refuses.
- `--limit` (1000000) ends the count. The answer is then the limit, which is still a lower bound. So is an answer that ends early
  because a number got too large.

`tests/test_bound.py` needs no cartridge. Players who obey random rules race against the answer, and the one who always takes the
most has to arrive exactly when it says.
