# Super Mario World (USA)

The first game to be searched. Bring your own ROM: nothing of the game is in this repository.

    python3 -I tools/smw/play.py BINARY ROM MOVIE       # plays a level by search, in minutes
    python3 -I tools/smw/explore.py BINARY ROM MOVIE    # finds a way where running right is not enough
    python3 -I tools/smw/aim.py BINARY ROM MOVIE --after MOVIE --way POINTS --until key    # along points given by hand
    python3 -I tools/smw/addresses.py BINARY ROM MOVIE  # checks the addresses below
    snesbreaker run ROM --movie MOVIE --frames 4232 --peek 1F2E --peek 1ECC --png map.png

`tools/smw/yoshis-island-2.sbm` is a movie that `play.py` found: from power on through Yoshi's
Island 2 and back to the map. It is a proof that the game can be played on this model, not a fast
time: the goal is 1635 frames after the level starts.

## From power on

Frames after power on at which $7E0100 takes each value, in that movie. B is tapped for two frames
in every eight from power on, so menus are answered at once.

| Frame | Mode | |
|---|---|---|
| 87 | 01 | Nintendo presents |
| 194 to 333 | 02-06 | the title is loaded |
| 337 | 07 | title screen |
| 338 | 08 | file select |
| 345 | 0A | one or two players |
| 484 | 14 | the message at Yoshi's house, which is a level to the game |
| 1379 | 0E | overworld |
| 1490 | 0F | Yoshi's Island 2 is entered |
| 1656 | 14 | the level can be played |
| 3291 | 14 | the goal: $1493 becomes FF |
| 3890 | 0C | the level fades out |
| 3991 | 0E | overworld |

With no button pressed the title comes at 408 and the demo runs until 1835.

These frames depend on the sound chip's own clock, because the game waits for it while music is
sent over. With `--power-on-apu-hz 1025000` in place of 1024000 the overworld comes at 1380 and the
level at 1644, twelve frames sooner, and this movie no longer finishes. So a movie of this game
belongs to one PowerOn. Other contents of work RAM (`--power-on-wram 0`) or another phase of
the sound clock (`--power-on-apu-phase 128`) made no difference to how this movie ends.

## The credits, early

`tools/smw/credits.sbm` makes the game run code that comes in through the controllers, and reaches the
staff credits 3927 frames after power on, and `ace.py` makes such a movie for any program: [ace.md](ace.md).

## Addresses

All in bank $7E. Sources: the [SMW RAM map](https://sites.google.com/site/smwrammap/) where the
name is marked M. The larger map at SMW Central could not be read from where this was written, so
names marked K are from general knowledge of the game and rest on the experiment alone. Every row
was checked by `tools/smw/addresses.py` except where it says otherwise.

| Address | Meaning | Seen here |
|---|---|---|
| 0100 | game mode (M) | the table above |
| 0013 | frame counter (M) | one more each time the main loop runs; goes on in a pause and a death |
| 0014 | frame counter of the play (M) | stands still in a pause and while he dies |
| 0015, 0016 | buttons held, and newly down: B Y Select Start Up Down Left Right, where A also counts as B and X as Y (M) | as said |
| 0017, 0018 | the same for A X L R (M) | as said |
| 0071 | what holds the player: 0 nothing, 9 dying (M) | 9 when he walks into a Koopa |
| 0072 | in the air: 0B rising, 24 falling (M) | as said |
| 007B | speed to the right, signed, 1/16 dot a frame (M) | 24 hex running; 30 with a full run meter; 35 at the most, see [bound.md](bound.md) |
| 007D | speed down, signed (M) | -62 six frames into a jump |
| 0094, 0096 | player's x and y in the level, 16 bits (M) | 16 and 352 at the start |
| 00D1, 00D3 | the same, one frame old (M) | equal to the last frame's 0094 and 0096 |
| 001A | camera's x, 16 bits (K) | he is always within 256 dots after it |
| 0019 | power-up: 0 small (K) | only 0 was seen |
| 009D | not 0 stops everything else (K) | 30 while he dies |
| 0DBE | lives less one (K) | 4, and 3 after a death |
| 0DBF | coins (K) | 13 at the end of the movie |
| 0F30 | counts frames down to one unit of the clock (M) | 41 frames a unit: it is set to 40 and counts to below 0 |
| 0F31-0F33 | the clock's three digits (M) | as said |
| 13BF | number of the level (K) | 2A for Yoshi's Island 2 |
| 13D4 | paused (K) | 1 after Start |
| 13D9 | on the map: 3 he stands, 4 he walks (K) | `play.py` steers by it |
| 13E4 | run meter, up to 70 (K) | 70 when 007B is at its highest |
| 13EF | on the ground (K) | 1 at the start; not checked in the air |
| 1493 | counts down after the goal (M) | FF at the goal, 0 599 frames later |
| 1EA2 + level | what is known of a level; 80 is finished (K) | 1ECC goes from 02 to 82 at frame 3992, then 8A |
| 1F17, 1F19 | place on the map (K) | 68, 78 at Yoshi's house; 98, 88 at Yoshi's Island 2; not in the script |
| 1F2E | exits found (K) | 0, and 1 from frame 4067 |

To ask whether a level is finished, look at 1493 for the goal itself and at 1EA2 + level and 1F2E
for the game's own record of it.

## Slow frames

In the movie 0013 misses a step in 38 frames of the level, all from 3794 to 3887, while the circle
closes after the goal: the main loop then ends too late for the next picture. Whether a real console is
as slow there has not been compared.

## The search

`play.py` is a beam search. A choice is a pad held for some frames: run, a high or a short jump, a jump
half way, or let go of the direction. States where Mario dies are dropped. The others are ordered by how
far to the right they are, with something added for speed and for a full run meter, and the first ones are
kept, no two of them alike in place and speed. All consoles share the work.

| Kept | Frames held | Goal, frames into the level | Time on four cores |
|---:|---:|---:|---:|
| 10 | 8 | 1638 | 52 s |
| 40 | 6 | 1635 | 173 s |

The movie here is the second. The search is not exhaustive and its times bound nothing.

It fails where the way does not lead to the right, as in Yoshi's Island 3: Mario has to climb to the left
first, or he meets a pit too wide to jump. `explore.py` finds such ways. It keeps one state for each block
of the level that he has been in, goes back to them again and again, and presses buttons at random. With
`--along` that movie, `play.py` then keeps the states that have come furthest on the same way.

| Level | How | Goal, frames into the level |
|---|---|---:|
| Yoshi's Island 2 | `play.py --beam 40 --hold 6` | 1635 |
| Yoshi's Island 3 | `explore.py`, two runs of two to three minutes | 3234, 3156 |
| Yoshi's Island 3 | `play.py --along` the second of these, `--beam 40`, 324 s | 2056 |
| Yoshi's Island 3 | `play.py --along` that one | 1904 |
| Yoshi's Island 4 | `explore.py`, two runs | 2874, 2064 |
| Yoshi's Island 4 | `play.py --along` the second, `--beam 36`, 251 s | 1654 |
| Iggy's Castle, with the fight | `explore.py`, two runs of up to seven minutes | 3948, 3582 |
| Iggy's Castle | `play.py --along --to-last-room`, 320 s, then `explore.py` with three seeds | 312 fewer |

`tools/smw/first-world.sbm` is all of it in one movie of 15749 frames: from power on, by way of Yoshi's
Island 2, 3 and 4 and Iggy's Castle, to the map beyond, with 7E1F2E (exits found) at 4. In front of a boss
the explorer also tells places apart by the block on which the boss stands. Without that it won the fight
once in three runs; with it, three times in three from the same state, in 5 to 30 seconds.
Threads share the explorer's work, so two runs with one seed differ; the movies do not.

With `--along`, the followed movie's own state is always among those kept. That matters: in Yoshi's Island
4 the search alone gathered in the water and never got out, however wide it was. Now the movie passes it
there and it goes on from the movie, so the outcome is never slower than what it began with. That took a
way of 1878 frames through this level to 1494 in 230 s, in a run that came to it at another moment than the
movie here does.

A lead can be lost again just before the goal. In the Donut Ghost House the beam was a thousand frames ahead of
the movie it followed and still came out no sooner, because it could not do one thing there. Pictures of the places
where the leaders gathered showed what `--along` had to learn:

- **A vine that has grown** makes a room another place: under it, he could stand there before too. Out of sight it
  can't be seen, so with a vine in view the way without one counts as well.
- **On top of a pipe is not in it**: a standing Mario must be nearly as high as the movie was.
- **A pipe that hangs down** wants up in the middle of a jump.
- **Where the way goes back to the left**, he may steer left in the air, and speed to the left is the good one.
- **A door is a few pixels wide**, so of two states equally far, the one nearer to where the movie stood is better.
- **His size** is a part of the way: a level that ends with a mushroom spoils the presses kept for later levels.

- **Right under a ledge is not on it**, and a jump that brushes past a ledge soon loses the credit for it.
- **A run-up means going back.** A gap high in Morton's shaft can't be reached by a jump from standing, and the
  leaders tried just that for hundreds of frames. Now a place counts for less the longer the leaders stay in it.
- **Water is no worse than land** where the way goes through it, and each stroke is a new press of B. Before that
  the leaders hopped about above a pool in Vanilla Dome 2 that they had to dive into.
- **Whether a P switch runs** is a part of the way: the last door of a ghost house in Vanilla Dome is there only then,
  and leaders a thousand frames ahead stood where it would have been. So is a switch that has come out of
  its block, or the leaders land on top of the block and pass on.
- **A hidden block** beside a pipe is the step onto it, but who bumps it falls back and is behind. What shows is the
  coin it gives, so a few states with another count of coins are always kept, and more while nothing gets further.
- **When all are lost**, as over the lava before that pipe, the search goes back some 160 frames and tries with more.
- **Tricks as a whole.** The keyhole of the Forest of Illusion lies under blocks that only a spin jump breaks, two of
  them one after the other, and no step of that looks like progress. When nothing gets further, a state that is where
  the movie once was may do what the movie did for the next 48 frames. That he has the key is part of the way too.
- **A switch that is not needed.** On Chocolate Island 1 the old run stepped on a P switch in passing. The search
  asked for the same switch at every place after it and stalled for 1,500 frames, with Mario next to the pipe he had
  to enter. After fifty choices without progress it now stops asking for switches and vines, for fifty choices.
- **Beside a pipe is not in it.** The old run's way down that pipe counted as places too, so standing next to it
  looked as good as having entered. Going through a pipe is now a part of the way of its own.
- **The sprint.** Mario runs at 48 only with a full run meter, and at 36 without. When a movie was followed the meter
  counted for nothing, so the search gave it up for a lead of a frame or two. On Chocolate Island 1 it then trotted
  nearly all the way, and took 2364 frames where the old run took 1893. Giving it up once cost 36 frames. When a full
  meter counted as 28 frames for all states, none would slow down to climb a ledge. So it counts for one half of them,
  and not for the other. That gave 1884 frames, and 1830 in the next pass.
- **The same clock for all.** The search goes on choice by choice, and a choice that led through a door took a hundred
  frames more than the others but counted the same. So it took every door it found: given a way to Morton's room of
  4255 frames, it came back with one of 4858. Now such a state waits aside until the others have come to that
  frame, and the same search gave 4060.
- **Detours that are needed.** The search skips a detour of the old run if it can, which is where most gains come from.
  In the ghost house of Vanilla Dome it was one: before the switch he takes the coins from around a door that it would
  turn to blocks, and nothing the search sees tells that. Twice it lost a lead of 600 frames before the walled-in door.
  With `--every-detour` no more than 120 frames of the way count at once, so it only runs the same way faster.
- **Loops.** Neither way of following sees a long detour that is not needed among others that are. Where the way comes
  back to a place 90 frames later or more, `--without-loops` leaves out what is between and searches on from there for
  450 frames. A ride round a rail in Donut Plains is needed: there he was stuck without it. But what a loop was for can
  show much later, and then only the search to the goal tells. In the ghost house of Vanilla Dome he runs past a door to
  the wall and back, 246 frames, and without that he was well ahead for 1700 frames. Then he stood before the last
  door, which is at that same wall: the coins he had not taken there were blocks around it.
- **Stragglers.** If all who came far are lost, the search goes back a little and keeps more states. A few that had
  stayed far behind used to hide that it had to. Now it goes back when no state is within 1000 frames of the furthest.
- **Doors at a run.** He is before a door for a few frames only, and one choice pressed up once. Where the way presses
  up, the search now taps it all through a choice.
- **No credit is not a new start.** A state that had lost all credit along the way was scored as if there were no way to
  follow, by its place in pixels, which is far more. In a search from the middle of a level it won over all others.
- **What a thing is for.** In Forest of Illusion 3 a springboard has to be brought to a pipe eight blocks high. The board
  is not in what the search sees, so he went back and forth for 300 frames around it. A small search that scores how far
  the board has come had him over the pipe at frame 898 instead of 1341.
- **In a shaft** he comes no further to the right, so how far along the way he is decides when to give up.

With these the ghost house takes 2828 frames instead of 3896, from map to map. It also pays to search again along the
way just found, as that shows how to take each hard place at once: Morton's boss room was reached after 6143 frames
before, 5908 in the first pass and 4304 in the second.

Not every lost lead is a fault. In Vanilla Dome 1 the sand sinks into the lava and comes back on its own clock, and in
Morton's shaft the walls move, so whoever comes early waits. And some tricks can't be found again by a search like this:
in Vanilla Dome 1 a kicked shell breaks the wall. When the start of a level moves, it is then best to wait on the map for
as many frames as let the old presses go furthest, and to search from there.
Nor does it know what a detour was for: in that ghost house the switch turns the coins about the door to blocks, so some
have to be taken first, and the search that ran straight to the switch stood before a walled-in door.

### Donut Plains

`tools/smw/donut-plains.sbm` goes on without a break, 47141 frames from power on: through the first
world, with an older and slower fight at its end, and then the levels below, back to the map with 7E1F2E at 10.

| Level | `explore.py` | after `play.py --along`, `--beam 36` |
|---|---:|---:|
| Donut Plains 1 | 2532, 2772 | 1696 |
| Donut Plains 2 | 4866, 4920 | 4796 |
| Donut Ghost House | 2898 | 2796 |
| Donut Plains 3 | 3528 | 2688 |
| Donut Plains 4 | 2898 | 2592 |
| Morton's Castle, with the fight | 8280, in six runs one after another | 8280 |

    snesbreaker run ROM --movie tools/smw/donut-plains.sbm --frames 47141 --peek 0100 --peek 1F2E

ends with 0E, the map, and 0A.

### Vanilla Dome

`tools/smw/vanilla-dome.sbm` goes on from Morton's Castle, 82885 frames from power on, and ends on the map with
7E1F2E at 16. The way into the dome is one the game walks by itself; it then asks whether to save.

| Level | first way | after `play.py --along`, `--beam 24` |
|---|---:|---:|
| Vanilla Dome 1 | 4307 | 3720 |
| Vanilla Dome 2 | 4932, in one run | 3352 |
| Vanilla Ghost House | 4710, in three runs, helped | 4500 |
| Vanilla Dome 3 | 6611, in three runs | 6408 |
| Vanilla Dome 4 | 1856, by the first rush alone | 1856 |
| Lemmy's Castle, with the fight | 7554, in two runs | 7560 |

Behind the first pipe is a stretch of ground on the second layer. It begins to sink when Mario touches it,
soon by half a dot a frame, and it does not come up again unless he goes back to the start. So he has to run
across. The explorer alone came 1310 dots far in 300 seconds: it presses buttons at random and is slow.
The beam search crossed in 624 frames, found in about 20 seconds, and then stood before a wall for good.
So the explorer now begins with the beam search, and explores from the places on that way.
From behind the first pipe the two together found the goal in 174 seconds.
To count a full run as a place of its own was tried too, and came less far, 1044 dots.

In Vanilla Dome 3 Mario crosses lava on a raft of skulls (sprite 61), which goes on without him when he steps
off. The explorer did not see it, and stood on an island in the lava, safe and with no way on. Where the raft is,
seen from Mario, is now part of his place, and from just before the raft the goal was then found in 73 seconds.

Lemmy comes out of pipes with two decoys. His hits are counted in the sprite's byte of 7E1534, not in 7E1626 as
Morton's are, and 7E1528 is 8 for a decoy. He counts rounds in 7E151C: 1 he rises, 2 he can be hit, 4 he was hit,
3 he sinks. With the count and the round as part of the place, the fight was won in 36 seconds of searching.

Vanilla Ghost House was not found in one go. Its exit door shows only while the P switch runs, and the switch
also turns coins into blocks: those round the door wall it in, unless Mario took some of them before. The game
remembers taken coins when he leaves the room and comes back. So the way is to the coins, out by another door
and round, to the switch, and back to the exit. The explorer does not know which coins are gone, so it cannot
prefer such places. It was given the end of one run as the start of the next, three times, the second time by
hand: from the top of a vine that is not on the way. Jumping straight back from the coins to the switch
was tried too, but a bubble floats in the gap, and in about 800 timings Mario met it or fell short.

On the map the game walks Mario to a new level by itself, but not after Lemmy's Castle: there he has to go into a
pipe and then up. So the tools search the map too, breadth first, and take the first level that 7E1EA2 + level
does not show as finished. From Lemmy's Castle that finds Cheese Bridge Area (level 0F) in five seconds. For about 30 frames after Mario comes
to stand the map does not listen to buttons: at first the search took that for a castle that cannot be entered,
and walked back to Yoshi's House, which is never shown as finished and is now left out.

### Twin Bridges

`tools/smw/twin-bridges.sbm` goes on from Lemmy's Castle, 99745 frames from power on, and ends on the map with
7E1F2E at 13 hex, 19 exits.

| Level | first way | after following it with a beam of 24 |
|---|---:|---:|
| Cheese Bridge Area | 3918, in one run | 3920 |
| Cookie Mountain | 2984, in two runs | 2920 |
| Ludwig's Castle, with the fight | 4722, in three runs | 4728 |

In Ludwig's Castle a ceiling with spikes comes down, half a dot a frame, and the way is to the left for 2400 dots.
The explorer took 1500 frames for it and was crushed. The rush at the start could only go right; now it is tried to
the right and then to the left, and to the left it came through in about 830 frames.

### Forest of Illusion

`tools/smw/forest.sbm` goes on from Ludwig's Castle to the end of Roy's Castle, 121058 frames from power on, and ends
on the map with 7E1F2E at 17 hex, 23 exits. After Forest of Illusion 1 the count goes up only when the path opens, 65 frames after Mario is
on the map.

| Level | first way | after following it with a beam of 24 |
|---|---:|---:|
| Forest of Illusion 1 | 1944, in two runs | 1904 |
| Forest of Illusion 2 | 4512, in one run | 4248 |
| Forest of Illusion 3, secret exit | 3598, joined from three searches | 3592 |
| Roy's Castle | 6066, in two runs | 5206, the fight searched anew |

The forest is a loop, and the way out is the secret exit of Forest of Illusion 3. With `--secret` both tools take only
a keyhole for a goal (7E1434 counts while it takes him), and the gate for a loss. With `--level` they go to that level
even if it is finished. For the explorer a key in Mario's hands, and being big, count as another room.

The key of Forest of Illusion 3 is in a cave behind the last tall pipe, under a row of blocks that only a big Mario
breaks, with a spin jump. Three things were missing for it. The explorer now tries DOWN, after UP, from each new piece
of ground, since pipes look like any other ground to it. The beam that follows a movie can go down pipes and spin.
And it tells rooms apart by where their data is in the ROM: a bonus room in the middle of this level has the same
coordinates as the cave, and the beam took being there for being nearly done. The spin jump itself was found by hand,
as was the frame on which he goes down the pipe.

Roy's Castle is crossed on a row of blocks that crawls over lava and spikes, building itself in front and vanishing
behind. To the tools it is two sprites of kind B1, the head with 0 at 7E151C and the tail. For the explorer, where
the head is counts as part of a place, and each block that it crawls counts as 48 pixels on the way, as its path
winds: with 16, a stretch back to the left looked like standing still, and in Larry's Castle the search ended there.
That holds only while Mario is within 112 pixels of the head. The first version counted every block, and so held a
safe ledge from which the row had gone on without him for the best place of all.

A castle is shortened in two parts. The beam of `play.py --along` is good up to the boss's room and poor in it: a state
that stands next to Roy counts for as much as one that hits him, and the 466 frames gained on the way were gone before
the third hit. So `--to-last-room` stops at the door, and explore.py fights from there. Four seeds of 150 seconds at
most gave fights of 1224, 1530, 1512 and 1620 frames, where the first one found had taken 1618.

Morton's Castle, the longest level, went from 8280 frames to 7306 that way much later. The beam found nothing to gain
in the climb, but the last two screens below his door had taken 1908 frames, with walls that move at random. From
the foot of them `explore.py` with `--aim` at the door found ways of 1260 and 1120 frames, and the beam made 1046 of the
second. Without `--aim` it did not find the door: the furthest place from where he stood was the bottom of the shaft.
Six more fights took 1116 to 1590 frames; the first one had taken 1221.

### Chocolate Island

`tools/smw/chocolate-island.sbm` goes on from Roy's Castle, 144469 frames from power on, and ends on the map
with 7E1F2E at 1C hex, 28 exits.

| Level | first way | after following it with a beam of 24 |
|---|---:|---:|
| Chocolate Island 1 | 1950 | 1892 |
| Choco-Ghost House | 2486, joined from three searches | 2486 |
| Chocolate Island 2 | 2658, in one run | 2278 |
| Chocolate Secret | 5040, in two runs | 4918 |
| Wendy's Castle | 5064, in two runs | 4446, the fight searched anew: 1188, 972, 1458 and 1488 frames |

The last cave of Chocolate Secret has ground that sinks into lava. A place there is safe for a second or so, and the
explorer had saved one as the end of a run. It now plays on at random from a place before it saves it, and he has to
survive five seconds of that in two of eight tries.

In the ghost house the way out is a door on a platform in the middle of the second room, 128 pixels above the floor
and walled off on its left. The explorer ran on to the dead end at the right. It now sees where the nearest ghost is
(sprites AF and B0), jumps with a spin to both sides, and with `--aim X Y` a place nearer to that point counts as
further on. That showed the way, a spin jump off a line of ghosts at the platform's right end, but did not find it in
two runs of 240 seconds. A search of nothing but spin jumps from the floor below, with a random wait before them as
the ghosts float on their own time, found it after 215 tries, in 89 seconds.

### Sunken Ghost Ship and the Valley of Bowser

`tools/smw/valley.sbm` goes on from Wendy's Castle, 181435 frames from power on so far, and ends on the map with
7E1F2E at 23 hex, 35 exits. After the ghost ship the valley comes up out of the sea, and only then does the count go
up.

| Level | first way | after following it with a beam of 24 |
|---|---:|---:|
| Sunken Ghost Ship | 5694, in two runs | 5696, no better |
| Valley of Bowser 1 | 3012, in one run | 2486 |
| Valley of Bowser 2 | 5510, in two runs | 5258 |
| Valley Ghost House | 1584, joined from two searches | 1380 |
| Valley of Bowser 3 | 2988, in one run | 2784 |
| Valley of Bowser 4 | 3138, in one run | 2576 |
| Larry's Castle | 8182, joined from four pieces | 6918, the fight searched anew: 390, 696, 414 and 396 frames |

In the ghost house, runs saved one after another went back through doors to rooms known before. One run from the
entrance of the main room, with `--aim 2600 300` for its right side, was through in less than 240 seconds.

In Larry's Castle a wall of blocks from floor to ceiling closes the second room. A Magikoopa opens it: his spells turn
blocks into enemies. The explorer does not see blocks change, and so had no reason to stay there. From a safe spot
at the wall, a hole one block high was there after 568 frames of doing nothing, and small Mario fits through. Once
the way was known, the beam found one that has him through the wall some 1100 frames sooner.
For the beam, where the head of the snake is belongs to which part of the level it is, or a spot below the snake's
upper track passes for one of the lower track, thousands of frames away.

### Bowser

`tools/smw/whole-game.sbm` plays the game from power on to the credits in 178772 frames, about 50 minutes. It is the
same way as the movies of the worlds above, made shorter as told below, then the front door of Bowser's castle and
Bowser. It ends with 7E0100 at 1B and 7E13C6 at 8. It finds 35 of the
96 exits, as Bowser's castle does not count as one. It is a way through, and says nothing about the best time.

| Part | first way | shortened |
|---|---:|---:|
| Front door to the roof | 5101 | 3088 |
| The fight, to his last hit | 8031 | 7715 |

Fights found by the same tool from other arrivals on the roof took 7670, 8451, 8509, 8817 and 9041 frames. The one in
the movie has the first round of the fight of 7670, which still played from the new arrival; its later rounds did not.
A hit can come too early: once Mario hit him with a Mechakoopa kept from the round before, 1350 frames sooner than
usual, and then had to live through a long wait for the next one, which the search did not manage in its time.
So the tool searches a stage a second time, for twice as long, before it goes back to the one before.
Without such a kept one, the first hit of the second round came 1900 to 1950 frames after he began it, with each seed
tried. That looks like his own clock, but it is not shown to be one.

The way inside goes from the hall through one of its doors, from the second hall through another, and across one
last long room to the roof. There `explore.py` gets nowhere, as there is nowhere to go, so the fight has a tool of its
own, which takes about 40 minutes with four processors:

    python3 -I tools/smw/bowser.py BINARY ROM MOVIE --after ROOF.sbm

What it reads, as seen in the fight, by the place of Bowser's sprite, of kind A0:

| Address | Meaning |
|---|---|
| 187B + place | hits left in this round, from 2; at 0 in the third he is beaten |
| 151C + place | what he does: 7, 8 and 9 the three rounds, 1 just hit for the second time, 3 away while the flames fall, 2 coming back |
| 1534 + place | goes up while he flies about in the first round |

The Mechakoopas are of kind A2, with 9 at 14C8 when they lie on their backs, 0B when Mario carries them; the steel
ball is A1, the flames are 33, and the mushroom thrown before the next round is 74. A hit needs Mario to jump on a Mechakoopa,
pick it up, and let go of Y with up held under Bowser. 14B5 runs down for some 70 frames after a hit, and only at its
end the hit is counted.

Now the search is a beam, sorted by what the best Mechakoopa is doing: it walks, lies on its back, is carried, or
flies up. Each of these has as many seats, and within one it counts how far Mario is from the Mechakoopa, or it from
Bowser. Before, it was told only which of these is worth more, went back to one of the situations it had seen, and
pressed buttons at random. In the short way below the three rounds took 1940, 3501 and 2384 frames then, after several
tries at each, and 1711, 3330 and 2263 with the beam, some of whose tries went over the two hits of a round again.
With `tools/smw/throws.py`, described with the glitched run, they take 1653, 3235 and 2252.
From another moment on the roof they took 1640, 3226 and 2240.
Most of a round is waiting for the Mechakoopas, 1400 to 3000 frames, in which nothing can be won.

The first search made three mistakes worth knowing. When only states without a Mechakoopa got credit for being later, it
turned away from every state that had one. And with one state for each 120 frames it did not live through the
flames, as whoever stood in the wrong place first held the only seat; with 24 frames it took seconds.

A third cost the most time. Going on from the earliest first hit of a round, the second often took 300 to 700 frames
more, or was not found at all, as no Mechakoopa was left. Counting one that lies on its back after the first hit as
worth 70 frames, the last two hits came down from 1205 to 1074 frames in the first try.

### When an early level gets shorter

A level made shorter later on leaves every level after it to begin at another moment. After the first world lost 312
frames, all that still differed in the working memory was the frame counters at 7E0013 and 7E0014 and the coins. So
the old presses were tried again behind 0, 1, 2 and more frames of waiting on the map, and the first try was kept that came
back to the map with the same exits at the same place. Of the 31 levels after the first world 29 could be moved so, 12 of
them with no wait at all, castles with their bosses too, for 166 frames of waiting in all; two of them needed 62 and 44.
The other two were searched again along the old way, and both came out shorter: Forest of Illusion 2 with 4168 frames,
and the Sunken Ghost Ship with 4810 instead of 5691.

When Morton's Castle had lost 974 frames, the 25 levels after it were moved the same way, 22 of them by waiting. Forest
of Illusion 2 came down to 3984 this time, Valley of Bowser 3 from 2783 to 2400, and the ghost ship to 4747, of which the
last room is the old presses after one frame of waiting. So a new search with the present tools gains more than
moving does, even on levels that had been searched before.

So then each of the 31 levels was searched anew in order, along the old way and then along the way just found, until that
gained no more, with all that is told under "The search". Together they lost 10960 frames, and Bowser's castle
and the fight 560. The most came from Morton's castle (9844 to 7992 frames, from map to map), Lemmy's (10149 to 8355),
Donut Ghost House (3896 to 2828) and Chocolate Island 4 (6298 to 5492). Four levels got 1 to 38 frames longer, as the old
presses no longer worked and nothing better was found. The sprint was only counted from Chocolate Island 1 on, so
the levels before it could probably lose more.

They did. Searched again they lost 3182 frames, most of them Morton's castle (610), Forest of Illusion 3 (503), Ludwig's
castle (484) and Lemmy's (492). All 31 were then gone over once more, with the tests for loops, for another 878 frames,
and Bowser's fight, searched round by round with several tries at each, came out 33 frames longer than before. A lead won in
a level can still be worth nothing: in some castles moving walls held him up until the old run had caught up.

To move the presses to Bowser's roof it was enough to search the last 60 frames again. In Wendy's castle 17 frames of
waiting on the map paid for themselves, as he then came to its traps at a better moment.

Why did waiting not always help? The game skips a beat when a frame has too much to do, and whether it does can depend
on things as small as the digits of the score. In Morton's castle the old run had such a slow frame after 4030 frames
and the moved one did not, so from there each press came a frame late, and Mario fell. 7E0013 counts the frames
the game has really worked through. When each press is given for one step of that count instead of one frame of the
console, the old presses play the castle to its end with no wait at all, in 7990 frames instead of 7992.

How big Mario is belongs to what must be the same at the end of a level. One way through the ghost ship ended with a
big Mario, and the next level could no longer be played with the old presses.

Two things had to change in `play.py` for that. From another moment the followed movie can end in Mario's death, and
the search has to go on without it. And in the ghost ship a pipe stands against a wall: he lands six pixels too far
to the right to go down it, and none of the choices was a step that small.

### The short way: Star World

`tools/smw/star-road.sbm` plays the game from power on to the credits in 43621 frames, about 12.1 minutes, of which the last
3900 are waiting after Bowser's last hit. It finds 11 exits, and ends with 7E0100 at 1B and 7E13C6 at 8. Like the
long way it is a way through, and says nothing about the best time.

| Part | frames |
|---|---:|
| Power on to the map after Iggy's castle | 14056 |
| Donut Plains 1, by its key | 2366 |
| Donut Secret 1, by its key | 2771 |
| Donut Secret House, by its boss | 3863 |
| Star World 1, by its key, with the warp there | 1260 |
| Star World 2, by its key | 2311 |
| Star World 3, by its key | 971 |
| Star World 4, by its key | 1814 |
| The warp to the front door, and up to the roof | 3169 |
| The fight, to his last hit | 7140 |

Each level counts from the first frame of one map to that of the next. Where the keys and keyholes are is in the levels' lists of sprites in the ROM, so
nothing had to be explored: `tools/smw/aim.py` searches along points given by hand. This finds the key of Star World 1
from a movie that ends as the level begins:

    python3 -I tools/smw/aim.py BINARY ROM OUT.sbm --after IN.sbm --until key --beside 1.5 \
        --way "ec,30 fc,50 100,90 120,120 170,168 1d8,168 1dc,1a8 1d0,2a8 1d0,2c8"

Later, parts of seven levels were searched a second time without following the way found first, one stretch after
another. `tools/smw/dash.py` is that search, tidied up. It keeps only the best of the states that are alike, and counts
how far right he is, his speed and the run meter. Together with a few jumps, throws and dives tried at random this took
1129 frames off the way to Bowser's roof. The fight depends on the frame it begins in, so it had to be searched again.

    python3 -I tools/smw/dash.py BINARY ROM OUT.sbm --after IN.sbm --to 380 --power 1

The title screens were first passed by pressing B on every eighth frame. Pressed as soon as it counts, the first map is
there 17 frames sooner. To start 15 frames sooner keeps the low four bits of the game's frame counter (7E0013) as they
were in the first level, and then the old presses still fit. They have to be given screen by screen (by 7E0100), as a
loading screen can take a frame more or less. Both movies played so up to the roof, 16 frames sooner, but for one
room in Bowser's castle in which a frame of slowdown was missing: there one press had to be left out. In the fight the game's
random numbers (7E148B) came out differently from the sixth frame on, so it had to be searched again.

What was learned on the way:

- A search that follows an older way stays close to it, and finds the same way a little faster. The one that follows
  nothing needed 330 frames for the start of Yoshi's Island 3 where the old way took 419. It sticks where he has to go
  up or back first, and there it has to be led by hand.
- The first world is 941 frames shorter than in `first-world.sbm`, which had been searched before the search counted the
  sprint. Yoshi's Island 4 alone went from 1649 to 1320 frames inside the level, and some 300 came from shorter waits
  on the map. The second room of Iggy's castle scrolls by itself, half a pixel a frame, so there is little to win in it.
- Flights with the cape are not for a beam. In Star World 3 he has to fly up through a gap two blocks wide, and
  every run-up first leads away from it. Changing a short list of presses at random found it (`--fly`). The first
  flight took some 300 frames. A rough guess of an earlier take-off, changed further, took 186.
- He swims faster with something in his hands, about 2 pixels a frame instead of 1. In Star World 2 a baby Yoshi
  hatches at the start; carried to the key, it saved 538 frames. The search has to count what it eats, as it
  grows up after a few fish and he has to let go. In Donut Secret 1 there is a block to grab only late,
  and fetching it cost what it gained, but a shell from the dry room serves as well, see below.
- Pressing Y on a floor of grab blocks picks up the floor. He has to press it in the air.
- In Star World 4 the block with the key can only be reached under a ceiling. Gliding, he falls one pixel for every
  2.25 forward, which is too much from there. Taking off with a full run meter, diving, and pulling up under the
  ceiling is enough.
- The big ghost of Donut Secret House can be hit at certain moments only, given by its own timers. The second and
  third hits come within 2 frames of the first moment possible, 448 frames apart.
- At the door of a ghost house or castle Mario walks in by himself first. A or B pressed as soon as the picture is there
  ends that scene. The searches followed a way in which nobody had pressed it, and as they only look at the rooms
  after it, none of them noticed. In Donut Secret House it saved 398 frames. Following a way from another moment, the search
  also found one that is 41 frames shorter through its next two rooms.
- `play.py` tells small Mario from big Mario. To follow a small Mario's way with a big one, that has to be changed in the
  way, or the search follows nothing. Along the old way through Bowser's castle Mario with the cape was first 203
  frames slower than the small one, and after a second search as fast.

### Measured against good players

The [speedrunning wiki](https://smwspeedruns.com/11_Exit) gives for each level what the game's clock should show at the
end. One unit of that clock is about 41 frames. Set beside what it shows in the movie, this told where to look: 17 units were
missing in front of Bowser, 6 in Donut Secret 1, 5 in Iggy's castle, 3 in Star World 4, 2 in Yoshi's Island 4,
and one or none elsewhere. Searching again and again around the old way had found none of it. Going after the
first three took 697 frames off, and after the other two 166 more:

- **Other doors.** In both halls of Bowser's castle Mario had run past nearer doors. The second door, over a net above
  spikes, brings him to the next hall 325 frames sooner than the third, and the seventh to the last room some 115 sooner than
  the eighth. Behind the first door the picture scrolls by itself, half a pixel a frame. Behind the fifth, spiked
  pillars come down by a timer before he can be through. Waiting for them between two of them cost him
  the cape, and was then about as fast as the seventh.
- **The shell kept in hand.** In the last room of Donut Secret 1 Mario swims twice as fast with the shell he brings along.
  He used to lose it where he has to go up a wall. Searched with a score that counts the time left at the speed
  he has with the shell and without, he keeps it. Thrown, it also hits the block with the key from the side, where he used to
  swim around and below. The key goes into the keyhole 109 frames sooner.
- **Iggy to the left.** All hits had pushed him to the right, where he fell some 210 frames after Mario came in. To the left
  he falls after 109, and the win comes 96 frames sooner. Eleven tries with other random numbers ranged from 109 to 132.
- **One long flight.** In Star World 4 most of the loss was in the second half, before the block with the key. Now Mario lands on a platform
  halfway, runs until the meter is full, and flies from there to just under the ceiling in front of the block. The key goes
  into the keyhole 98 frames sooner.
- **Big again.** The main room of Yoshi's Island 4, searched without the old way, is left
  97 frames sooner, and now with a big Mario. The rooms of Iggy's castle after it had been played with a small Mario, but all
  except the one with the fences also worked with a big one. That one was searched again and is 15 frames shorter.

In the second room of Iggy's castle the big Mario was crushed at first, whatever the frame counter was. Trying out which byte of memory
made the difference led to 7E00E4 + 8, the place of a sprite in the room before. The crusher starts from what is left there. Left
at 130 it comes down on him, at 28 or less or 160 or more it doesn't, and leaving the room before two frames later gives 177.

The levels in between were not searched again. They play from another moment if the game's frame counter (7E0013)
differs by a multiple of 8 from before, and mostly not otherwise. After Iggy this was so by luck, and after Donut Secret 1
he waits 5 frames on the map for it, and one before Star World 1.

### The short way with glitches

`tools/smw/star-road-glitched.sbm` takes the same route in 42884 frames, about 11.9 minutes, again with 3900 of them
waiting after Bowser's last hit. It also ends with 7E0100 at 1B, 11 exits and 7E13C6 at 8. It is a movie of its own because
runs with and without such glitches are compared with different records. The glitch is known from the fastest
published runs of this route. What exactly has to happen was worked out from the game's code and from trials, and the presses were searched.

Iggy's castle is beaten in its first room, by touching a goal sphere that Mario brought along in his item box:

- **The sphere.** When Yoshi has swallowed an enemy that counts as food with a power in it, the game looks up what Mario gets
  by the enemy's kind and Mario's power, in tables meant for mushrooms and flowers only. For a Clappin' Chuck and a
  Mario with fire it reads D7, and the box later drops kind 4A, the sphere. `tools/smw/swallow.py ROM` lists the others.
- **Swallowing a Chuck.** Yoshi's tongue doesn't take him. But if Mario collects a coin that the
  tongue has just caught, in the same frame, the tongue goes on holding an empty place in the list of enemies for some 9
  frames. In Yoshi's Island 1 the Chuck appears at the right edge just then, in that very place. The coin has to be an
  enemy first: a piranha plant, burnt by the fire Yoshi spits after eating a red shell.
- **Leaving with it.** The goal of Yoshi's Island 1 is followed by a long walk to the switch palace. Dying is quicker, and the
  box keeps what it has. There is no pit near, so he gets crushed: falling past the edge of a pipe at speed
  49, with a step of 4 pixels in the right frame, he lands inside it, and ducks.
- **Using it.** The sphere appears where the picture is, not where Mario is. After touching it he walks on to the right by
  himself, and would walk into the lava. It has to be dropped where he touches it behind the first pit.

| Part | frames |
|---|---:|
| Power on, and Yoshi's Island 2 riding Yoshi | 4188 |
| Yoshi's Island 1, with the sphere | 2890 |
| Yoshi's Island 3 | 2768 |
| Yoshi's Island 4 | 2300 |
| Iggy's castle, with the sphere | 1214 |
| Donut Plains 1, by its key | 2368 |
| Donut Secret 1, by its key | 2771 |
| Donut Secret House, by its boss | 3864 |
| Star World 1, by its key, with the warp there | 1256 |
| Star World 2, by its key | 2314 |
| Star World 3, by its key | 971 |
| Star World 4, by its key | 1814 |
| The warp to the front door, and up to the roof | 3167 |
| The fight, to his last hit | 7099 |

Here too each part ends with the first frame of the next map. The sphere costs some 3150 frames and saves some 3900. The levels after the castle are those of the other movie,
with the same presses given for the new times. Only the last room before the roof and the fight had to be searched again.

Most of the fight runs on fixed timers. What can be won lies between the Mechakoopas' arrival and the first hit of each
round, and in making the second hit as early as it counts, 77 frames after the first. The beam in `tools/smw/bowser.py`
took 186, 218 and 167 frames up to the first hits, and in the first round Mario got hurt, which stops the game for 48
frames. `tools/smw/throws.py` varies a short list of moves instead: where to wait, when to jump, how far to carry, when to
throw. The rounds now last 1631, 3230 and 2238 frames instead of 1720, 3328 and
2261. This is the best found, not a bound. Earlier first hits are of no use if the second Mechakoopa is then too far away.
Where Bowser is when he drops the Mechakoopas matters as much, and depends on what Mario did while waiting. In one second
round he hung at the left edge of the screen, and no second hit was found in ten minutes. Of six other ways to wait, all equally
long, one led to both hits in 282 frames.

Another glitch was tried and left out. A shell thrown straight up copies a turn block one place to the left, if it rises
5 to 8 pixels left of the block's edge, with no sideways speed, in an even frame. The game pushes it out of the wall
first and then asks where it is. Enough copies in Yoshi's Island 3 would lead to a pair of wings that ends the level. But
a copy turns for 255 frames, and until then it can't be copied itself. Hitting four other blocks ends the turning early, as
the game keeps track of four at a time. For the first tiles that was searched: making a copy solid took 51 frames and
copying it again 71. Ten tiles at that rate would bring the wings some 300 frames too late to gain anything.

### Doors, vines and switches

Donut Ghost House is a maze: doors lead back into rooms seen before, one door is there only while a P switch
runs, and the way out is up a vine that grows only on the second visit to a room. What the explorer needed:

- **To know a room again.** It first counted each door as progress and went round in circles. Rooms are told
  apart by the pointers at 7E00CE, to the list of sprites, and 7E0068, to the background. 7E0065, to the
  layout, looks right but does not do: the game writes other things there during play, and different rooms
  were taken for one.
- **To tell states of a room apart**: whether a P switch runs, and which of springboard, P switch, vine and
  key are about.
- **To try doors.** They open only within a few pixels and in the frame in which up goes down. So one kind
  of walk taps up in every other frame.
- **Other buttons on a vine** than on the ground, mostly up.
- **To care how far he is from the way in**, not how far right: in Morton's Castle a room leads to the left,
  and another one straight up.
- **To see moving walls.** There, slabs slide to and fro in about 1080 frames, and the way up is open only at
  times. Where 7E005B says that the second layer is solid, its place (7E001E) and the way it goes (7E144A)
  are part of Mario's place. The way matters: without it a slab that comes looked like one that leaves, so
  waiting led to places that were known, and the last slab, which shows only for a moment, was never met.
- **To mind where things lie**, a springboard above all.
- **To see that a boss was hit.** Morton takes three. The sprite's count at 7E1626 makes a new room of each
  hit, and the fight then took 35 seconds to find instead of not being found in eight minutes.
- **To count less in the air.** Places in the air are four blocks. With one block, most tries went to places
  where he was falling: from the top of the shaft the door was not found in 500 seconds, and then in 30.

A run that finds no way writes a movie up to the furthest place that is safe, one with four tries or more of
which at most half ended in his death, and `--after` that movie goes on from there.
In a long level several short runs in a row are quicker than one long one, which drowns in old places.

It left the ghost house after 2898 frames, found in about 18 minutes. The order of the rooms was looked up,
to see what kept the search from the way out; the search is not told any of it.

A goal counts only if Mario, with all buttons let go, then leaves the level alive. Without that check the
search followed the castle's movie to a win in 3584 frames in which he beat Iggy and fell into the lava:
the game marks the end of the level, takes a life, and does not count the castle.
