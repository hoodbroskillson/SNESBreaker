"""Compares each room of a movie of Super Mario World (USA) with a run over flat and empty ground.

    python3 -I tools/smw/ideal.py BINARY ROM MOVIE [--places]

For every room that he crosses on foot or in flight it prints the frames that he took to get furthest from where he
began, and the frames that the speed rules of docs/bound.md allow for that distance, with the top speeds that running
keeps up and no allowance. That is a yardstick, not a bound: in other levels than the hall of that page the rules were not
tested, and slopes, enemies and springs can give more. What it is good for is to see where time goes. With --places it
also prints where he falls back by three frames or more within ten. Water, riding and rooms that scroll by themselves are
not what it is made for.
"""
import argparse
import os
import sys
from bisect import bisect_left

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bound import FULL, METER, MODE, NEED, PLACE, RISE, RULES, SPEED, TURN
from console import Console
from play import AREA, END_TIMER, KEYHOLE, LEVEL, ROOM, WATER, WHICH_LEVEL, read

SHORTEST, STEP = 150, 10    # rooms with fewer frames are left out; --places looks at so many frames at a time


def ideal(speed, meter, frames):
    """How many pixels the yardstick is on after each frame, from this speed and meter on."""
    _, early, late = RULES["steady"]
    place, places = 0, []
    for _ in range(frames + 1):
        places.append(place // 16)
        place += speed // 256
        meter += RISE if speed >= NEED else 0
        gain, top = late if meter >= FULL else early
        speed = min(max(speed + gain, TURN), top)
    return places


def rooms(console, pads):
    """The frames of each room, from the one in which he first moves to the one in which the goal is his or he leaves."""
    console.watch(MODE, PLACE, SPEED, METER, END_TIMER, KEYHOLE, AREA, ROOM, WHICH_LEVEL, WATER)
    last, frames = None, []
    for n, (pad, second) in enumerate(pads):
        seen = [int.from_bytes(each, "little") for each in console.step(pad, 1, second)]
        now = (seen[6], seen[7]) if seen[0] == LEVEL and not seen[4] and not seen[5] else None
        if now != last:
            if last and len(frames) >= SHORTEST:
                yield frames
            last, frames = now, []
        if now and (frames or seen[2]):
            frames.append((n, *seen[1:4], seen[8], seen[9]))


def main():
    parser = argparse.ArgumentParser(description="Compares a movie's rooms with a run over flat ground.")
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--places", action="store_true", help="also where he falls back")
    options = parser.parse_args()
    console = Console(options.binary, options.rom)
    print(" frame  level  from    to  took  ideal  behind")
    for frames in rooms(console, read(options.movie)):
        first, start, speed, meter, level, _ = frames[0]
        gone = [abs(each[1] - start) if each[1] < 0x8000 else 0 for each in frames]
        took = gone.index(max(gone))
        places = ideal(min(speed, 0x10000 - speed), meter, took)
        behind = [n - bisect_left(places, pixels) for n, pixels in enumerate(gone[:took + 1])]
        wet = sum(1 for each in frames if each[5]) > 50
        print(f"{first:6}  {level:5X}  {start:4X}  {frames[took][1]:4X}  {took:4}  {took - behind[-1]:5}  {behind[-1]:6}"
              + ("  water" if wet else ""), flush=True)
        if options.places:
            for n in range(0, took - STEP, STEP):
                if behind[n + STEP] - behind[n] >= 3:
                    print(f"        {behind[n + STEP] - behind[n]} frames from {first + n} on, at x = {frames[n][1]:X}")
    console.close()


if __name__ == "__main__":
    main()
