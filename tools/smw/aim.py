"""Finds a way to a place, a key or a keyhole in a level of Super Mario World (USA), along points given by hand.

    python3 -I tools/smw/aim.py BINARY ROM MOVIE --after MOVIE --way "X,Y X,Y ..." --until key|hole|held|room|there

play.py goes to the right or along a way already known, and explore.py finds one by itself, slowly. This is for
what lies between: the map of the level says where the key is, and how one could get to it. The points are
Mario's own coordinates, in hex. The movie to go on from ends inside the level, and so does the one it writes.

By default a beam keeps the states that have the least of the way left, where a step beside the line counts
--beside times. With --fly it does not. Then it is a list of buttons, each with a time to hold it, that is
changed at random again and again, and the best ones are changed further. A flight with the cape is a few
presses at the right moments, and a beam throws away each run-up to it, since for a while it leads the wrong way.
A rough --guess of the presses helps it much.
"""
import argparse
import math
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, DOWN, LEFT, RIGHT, UP, Y, Console
from play import CARRIED, WATCHED, Mario, read

CHOICES = (RIGHT | Y, RIGHT | Y | B, LEFT | Y, LEFT | Y | B, 0, Y | B, RIGHT | Y | A, LEFT | Y | A, Y | A,
           DOWN | Y, UP | Y, RIGHT | Y | DOWN, B)
FLIGHT = RIGHT | Y, RIGHT | Y | B, LEFT | Y, LEFT | Y | B, Y | B, Y, RIGHT | B
NEAR = 10    # so many pixels from the last point he is there
SPIN = 10    # what a spin jump is worth, as it breaks the blocks under him
SMALLER = 400    # what losing his size costs, in pixels of the way
BEST = 12    # with --fly: so many of the best are changed further


class State(Mario):
    def __init__(self, seen):
        super().__init__(seen)
        self.holds = CARRIED in seen[15]


def along(points, beside):
    """The pixels left to the last point, given where he is."""
    legs, left = [], 0
    for start, end in zip(points[-2::-1], points[:0:-1]):
        length = math.dist(start, end)
        legs.append((start, end, length, left))
        left += length

    def far(x, y):
        found = []
        for (x0, y0), (x1, y1), length, after in legs:
            part = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / (length * length or 1)
            part = max(0, min(1, part))
            foot = x0 + part * (x1 - x0), y0 + part * (y1 - y0)
            found.append(after + (1 - part) * length + beside * math.dist((x, y), foot))
        return min(found)
    return far


class Aim:
    def __init__(self, consoles, options, first):
        self.consoles, self.options, self.room, self.power = consoles, options, first.room, first.power
        self.points = [tuple(int(n, 16) for n in point.split(",")) for point in options.way.split()]
        self.far = along([(first.at, first.y)] + self.points, options.beside)

    def there(self, state):
        x, y = self.points[-1]
        return {"key": state.has_key, "hole": bool(state.keyhole), "held": state.holds, "room": state.room != self.room,
                "there": abs(state.at - x) < NEAR and abs(state.y - y) < NEAR}[self.options.until]

    def left(self, state):
        """How much is left, in pixels: less is better."""
        return (self.far(state.at, state.y) - state.meter * self.options.meter
                - (self.options.keep if state.holds else 0) - (SPIN if state.spins else 0)
                + (SMALLER if state.power < self.power else 0))

    @staticmethod
    def kind(state):
        return (state.at // 12, state.y // 12, state.x_speed // 16, state.y_speed // 20, state.spins, state.holds,
                state.meter // 40)

    def beam(self, folder):
        """Every state kept goes on with every choice, and of each kind of state only the best one stays."""
        until, pool, made = time.time() + self.options.seconds, [([], folder + "/start")], 0
        self.consoles[0].save_file(pool[0][1])

        def go(job):
            number, console = job
            found = []
            for index, (pads, path) in enumerate(pool[number::len(self.consoles)]):
                for pick, pad in enumerate(CHOICES):
                    console.load_file(path)
                    state = State(console.play([pad] * self.options.hold))
                    if state.lost():
                        continue
                    name = f"{folder}/{made}.{number}.{index}.{pick}"
                    console.save_file(name)
                    found.append((self.left(state), self.kind(state), pads + [pad] * self.options.hold, name,
                                  self.there(state)))
            return found

        while pool and time.time() < until:
            with ThreadPoolExecutor(len(self.consoles)) as threads:
                found = sorted((one for some in threads.map(go, enumerate(self.consoles)) for one in some),
                               key=lambda one: one[0])
            for one in found:
                if one[4]:
                    return one[2]
            for _, path in pool:
                os.remove(path)
            pool, kinds = [], set()
            for left, kind, pads, path, _ in found:
                if kind in kinds or len(pool) == self.options.beam:
                    os.remove(path)
                else:
                    kinds.add(kind)
                    pool.append((pads, path))
            made += 1
            if found and made % 10 == 0:
                print(f"{len(found[0][2])} frames: {found[0][0]:.0f} left, {len(pool)} states", flush=True)
        return None

    def fly(self, folder):
        """The shortest of all lists of presses that got there."""
        until, tried = time.time() + self.options.seconds, []
        start = folder + "/start"
        self.consoles[0].save_file(start)
        guess = [[int(pad, 16), int(count)] for pad, count in
                 (press.split(":") for press in (self.options.guess or "").split())]

        def changed(presses, chance):
            presses = [list(press) for press in presses]
            for _ in range(chance.randint(1, 3)):
                at, what = chance.randrange(len(presses)), chance.random()
                if what < .7:
                    presses[at][1] = max(1, presses[at][1] + chance.choice((-12, -6, -3, -1, 1, 3, 6, 12)))
                elif what < .85:
                    presses[at][0] = chance.choice(FLIGHT)
                elif what < .93:
                    presses.insert(at, [chance.choice(FLIGHT), chance.randint(1, 20)])
                elif len(presses) > 2:
                    presses.pop(at)
            return presses

        def go(job):
            number, console = job
            chance = random.Random(self.options.seed * 100 + number)
            console.load_file(start)
            console.save(2)
            while time.time() < until:
                if len(tried) > 40 and chance.random() < .85:
                    presses = changed(chance.choice(sorted(tried, key=lambda one: one[0])[:BEST])[1], chance)
                elif guess and chance.random() < .8:
                    presses = changed(guess, chance)
                else:
                    presses = [[chance.choice(FLIGHT), chance.randint(1, 60)] for _ in range(8)]
                pads = [pad for pad, count in presses for _ in range(count)][:self.options.frames]
                console.load(2)
                best = None
                for end in range(3, len(pads) + 3, 3):
                    state = State(console.play(pads[end - 3:end]))
                    if state.lost() or state.power < self.power:
                        break
                    here = self.there(state)
                    score = end - 1e6 if here else self.left(state)
                    if best is None or score < best[0]:
                        best = score, presses, pads[:end]
                    if here:
                        break
                if best and all(abs(best[0] - one[0]) > .01 for one in tried[:]):
                    tried.append(best)

        with ThreadPoolExecutor(len(self.consoles)) as threads:
            list(threads.map(go, enumerate(self.consoles)))
        best = min(tried, key=lambda one: one[0], default=None)
        if best:
            print(f"{len(tried)} different ends, the best", "is there" if best[0] < 0 else f"has {best[0]:.0f} left")
        return best[2] if best and best[0] < -1e5 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", required=True, help="a movie to go on from, ending inside the level")
    parser.add_argument("--way", required=True, help="the points to go along, as X,Y in hex")
    parser.add_argument("--until", required=True, choices=("key", "hole", "held", "room", "there"),
                        help="he has a key, is in a keyhole, holds anything, is in another room, or is at the last "
                             "point")
    parser.add_argument("--fly", action="store_true", help="change lists of presses at random instead of a beam")
    parser.add_argument("--guess", help="with --fly: rough presses to begin with, as PAD:FRAMES, the pad in hex")
    parser.add_argument("--beside", type=float, default=2, help="what a pixel beside the way counts")
    parser.add_argument("--meter", type=float, default=0, help="what a step of the run meter is worth, in pixels")
    parser.add_argument("--keep", type=float, default=0, help="what holding something is worth, in pixels")
    parser.add_argument("--beam", type=int, default=30, help="how many states to keep")
    parser.add_argument("--hold", type=int, default=8, help="frames for which one choice is held")
    parser.add_argument("--frames", type=int, default=420, help="with --fly: the longest try")
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    options = parser.parse_args()
    Mario.secret = True
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    for each in consoles:
        each.watch(*WATCHED)
    first = consoles[0]
    for one, two in read(options.after):
        state = State(first.step(one, 1, two))
    first.save(1)    # a state in a slot knows the way there, which `movie` needs
    aim = Aim(consoles, options, state)
    with tempfile.TemporaryDirectory() as folder:
        pads = aim.fly(folder) if options.fly else aim.beam(folder)
    if pads is None:
        raise SystemExit("no way was found")
    first.load(1)
    first.play(pads)
    first.movie(options.movie)
    print(f"there after {len(pads)} frames")
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
