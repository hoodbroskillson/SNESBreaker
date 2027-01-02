# A lower bound that no search could give (`snesbreaker bound`)

[`snesbreaker search`](search.md) tries every input, so it can only speak of a few frames. This is about more than a
hundred, and it works in another way. Instead of inputs it looks at what one frame can bring at most.

## The result so far

**The first hall of Bowser's castle in Super Mario World (USA), from the state in which `tools/smw/star-road.sbm` enters it
(after frame 30150) to x = 24C hexadecimal, the leftmost place from which the second door opens: an input that obeys the
rules below in every frame needs at least 174 frames.** The movie needs 222.

| Part | How it is known |
| --- | --- |
| Who obeys the rules is never ahead of the fastest that the rules allow | theorem `sound`, in `crates/bound/proofs/Soundness.antt` |
| That fastest one is not at the goal after any fewer than 174 frames | contract of `fewest`, in `crates/bound/src/lib.rt` |
| The game obeys the rules | **tested only**, by `tools/smw/bound.py` |
| The start and the goal are the ones named | measured |

So this is not yet a theorem about the game. It is one about everybody who obeys five rules, and the rules are short enough to
be checked against the game, by more tests or, some day, by a proof about its code. A single frame of play that breaks one
takes the bound away. Please send it if you find one.

## The rules

The theorem sees three numbers: the furthest **place** so far, in 1/16 pixel; the **speed** to either side, in 1/256 of that a
frame; and the fullest that the run **meter** has been so far. A frame is *early* as long as the meter has never been full
(112) and he has not been at x = B8. After that it is *late*.

| | early | late |
| --- | --- | --- |
| The place grows by at most the speed, and a push of | 0 | 16, one pixel |
| The speed grows by at most | 384 | 1536 |
| but may always come to 1152, as in turning round, and is never above | 9472 | 13184 |

The meter grows by at most 2 a frame, and only if the speed was at least 8705.

One stretch is cut out: between x = 64 and x = 74 is the sign, whose edge can push him on early. All that happens there counts
for nothing, which gives him the 16 pixels for free.

Several numbers are more generous than what was seen. In flight the top speed is 51.5, but no flight kept it up. The push of a pixel is
seen now and then at the edges of blocks, never frame after frame as the rules allow. That one costs the bound most: without it the
answer would be 205.

## Trying to break them

    python3 -I tools/smw/bound.py BINARY ROM --seconds 50 --seed 1 --state HALL

It follows the movie once, then presses buttons at random and checks each frame against the rules. That is how the rules came to be
what they are. The first ones had no late frames, no pushes and no turning, and random play broke each of these within a minute. A
later version took the speed to the right only, and was broken by running to the left, which also fills the meter.
The rules as they stand held in six rounds with the seeds 21 to 26: 928,424 frames in 4,071 runs, 280,818 of them after the meter was
full.

Random play finds what is common, not what is rare. Glitches that take long to set up, such as being moved through walls, would
hardly be met this way.

## The command

    snesbreaker bound --start 256,0,0 --goal 9152 --early 0,384,9472 --late 16,1536,13184 \
        --mark 2688 --turn 1152 --meter 8705,2,112

- `--start` is place, speed and meter, `--goal` a place, `--early` and `--late` are push, gain and top speed, and `--meter` is the
  speed from which it grows, by how much, and when it is full. All are decimal. `--mark` is the place from which frames are late.
- The goal above is 24C0 hexadecimal less the 256 that are cut out.
- It prints the number of frames. Nothing in `--late` may be less than in `--early`, as the theorem needs that; otherwise it refuses.
- `--limit` (1000000) ends the count. The answer is then the limit, which is still a lower bound. So is an answer that ends early
  because a number got too large.

`tests/test_bound.py` needs no cartridge. Players who obey random rules race against the answer, and the one who always takes the
most has to arrive exactly when it says.
