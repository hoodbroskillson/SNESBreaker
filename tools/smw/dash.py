"""Finds a quick way along a stretch of a level of Super Mario World (USA), with no older way to follow.

    python3 -I tools/smw/dash.py BINARY ROM MOVIE --after MOVIE --to X [--low Y] [--power N] [--shut X0,X1,Y0,Y1 ...]

The movie to go on from ends where the stretch begins. What counts is how far right he is, and for the next moments
his speed and the run meter. Of the states that are alike in place, speed and meter only the best is kept, and of
those the best few. X and Y are hexadecimal. --to ends the stretch, or a change of room does.

Where the way leads up first, the search runs on below and sticks. Two options lead it:
--low     each pixel below this height costs half a pixel of the way, which takes him over wide pits
--shut    a state inside this box is lost. It closes a way that leads nowhere
"""
import argparse
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, LEFT, RIGHT, UP, Y, Console
from play import DYING, LEVEL, WATCHED, Mario, read

CHOICES = (RIGHT | Y, RIGHT | Y | B, RIGHT | Y | A, LEFT | Y, LEFT | Y | B, UP | RIGHT | Y, 0)
SPEED, METER, HEIGHT = .8, .5, .5    # what one of each is worth in pixels of the way
PIT = 0x1B0      # below this he falls out of the level
START = 0        # the slot of the state to go on from


class Search:
    def __init__(self, options):
        self.to, self.low, self.power = int(options.to, 16), options.low and int(options.low, 16), options.power
        self.shut = [[int(n, 16) for n in box.split(",")] for box in options.shut]
        self.hold, self.beam, self.chance = options.hold, options.beam, random.Random(options.seed)

    def lost(self, mario):
        return (mario.trigger == DYING or mario.power < self.power or mario.y > PIT
                or any(a <= mario.at <= b and c <= mario.y <= d for a, b, c, d in self.shut))

    def done(self, mario):
        return mario.mode != LEVEL or mario.at >= self.to

    def worth(self, mario):
        below = max(0, mario.y - self.low) if self.low is not None else 0
        return mario.at + SPEED * mario.x_speed + METER * mario.meter - HEIGHT * below

    @staticmethod
    def like(mario):
        return mario.at // 14, mario.y // 14, mario.x_speed // 8, mario.meter // 28, mario.in_air

    def expand(self, console, states, folder, name):
        made = []
        for path, pads in states:
            for choice in CHOICES:
                console.load_file(path)
                mario = Mario(console.play([choice] * self.hold))
                if not self.lost(mario):
                    made.append((mario, os.path.join(folder, f"{name}.{len(made)}"), pads + [choice] * self.hold))
                    console.save_file(made[-1][1])
        return made

    def run(self, consoles, folder, limit):
        start = os.path.join(folder, "start")
        consoles[0].save_file(start)
        states, began = [(start, [])], time.time()
        with ThreadPoolExecutor(len(consoles)) as pool:
            for turn in range(limit // self.hold):
                shares = [states[n::len(consoles)] for n in range(len(consoles))]
                parts = pool.map(lambda n: self.expand(consoles[n], shares[n], folder, f"{turn}.{n}"),
                                 range(len(consoles)))
                made = [state for part in parts for state in part]
                ends = [state for state in made if self.done(state[0])]
                if ends:
                    return max(ends, key=lambda state: self.worth(state[0]))[2]
                self.chance.shuffle(made)    # so that equals are not always taken in the same order
                made.sort(key=lambda state: -self.worth(state[0]))
                kept = {}
                for state in made:
                    if len(kept) < self.beam:
                        kept.setdefault(self.like(state[0]), state)
                for path, _ in states:
                    os.remove(path)
                states = [(path, pads) for _, path, pads in kept.values()]
                for path in {state[1] for state in made} - {path for path, _ in states}:
                    os.remove(path)
                if not states:
                    raise SystemExit(f"all are lost {(turn + 1) * self.hold} frames after the start")
                if turn % 12 == 11:
                    print(f"{time.time() - began:.0f} s, {(turn + 1) * self.hold} frames: he is at {made[0][0].at:X}, "
                          f"{made[0][0].y:X}", flush=True)
        raise SystemExit(f"no end within {limit} frames")


def main():
    parser = argparse.ArgumentParser(description="Finds a quick way along a stretch of a level.")
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", required=True, help="a movie to go on from, ending where the stretch begins")
    parser.add_argument("--to", required=True, help="the x at which the stretch ends")
    parser.add_argument("--low", help="below this y each pixel costs half a pixel of the way")
    parser.add_argument("--shut", action="append", default=[], help="X0,X1,Y0,Y1: a box he may not be in")
    parser.add_argument("--power", type=int, default=0, help="what he may not lose: 1 big, 2 with the cape")
    parser.add_argument("--beam", type=int, default=45, help="how many states to keep")
    parser.add_argument("--hold", type=int, default=6, help="frames between two choices")
    parser.add_argument("--frames", type=int, default=900, help="the longest way")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    options = parser.parse_args()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    first = consoles[0]
    for pad, second in read(options.after):
        first.step(pad, 1, second)
    for each in consoles:
        each.watch(*WATCHED)
    first.save(START)    # a state in a slot knows the way there, which `movie` needs
    with tempfile.TemporaryDirectory() as folder:
        pads = Search(options).run(consoles, folder, options.frames)
    first.load(START)
    mario = Mario(first.play(pads))
    first.movie(options.movie)
    print(f"{len(pads)} frames to {mario.at:X}, {mario.y:X}; {first.frames} frames in {options.movie}")
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
