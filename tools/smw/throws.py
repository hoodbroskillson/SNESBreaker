"""Finds a quicker next hit on Bowser in Super Mario World (USA), by varying a short list of moves.

    python3 -I tools/smw/throws.py BINARY ROM MOVIE --after MOVIE [--seconds N] [--seed N] [--frames N] [--not-before N]

The movie to go on from ends in the fight, best some 80 frames before the Mechakoopas come, or with the first hit of a
round. A hit is always made in the same way: wait somewhere, jump on a Mechakoopa, pick it up, carry it, throw it up.
So a try is a list of 12 numbers, such as where to wait, when to jump and how long to carry, and a new try changes
some numbers of a good one. The beam in bowser.py, which knows nothing of this, found hits up to 100 frames later.

A try in which Mario gets hurt counts as lost: the game then stands still for 48 frames.
The second hit counts only 77 frames after the first, so give --not-before 72 for it.
"""
import argparse
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bowser import CARRIED, FLYING, ON_ITS_BACK, TRIGGER, WATCHED, Situation
from console import A, B, LEFT, RIGHT, UP, Y, Console
from play import read

WAYS = LEFT, 0, RIGHT
# where to wait, when to jump, how long to hold the jump, its way and for how long, how long to keep jumping after the
# stomp, how long to walk with the Mechakoopa and which way, when to jump with it and for how long, when to throw, and
# whether the first jump is a spin
RANGES = (5, 250), (0, 160), (1, 60), (0, 2), (0, 40), (0, 25), (0, 40), (0, 2), (0, 40), (0, 25), (0, 55), (0, 1)
STEPS = -9, -4, -2, -1, 1, 2, 4, 9
KEPT = 60
MISSED, CARRIES, STOMPED, NOTHING, LOST = 400, 1000, 2000, 3000, 5000


class Try:
    """One list of moves, played from the console's state."""

    def __init__(self, console, before, moves, limit, not_before):
        self.console, self.before, self.limit, self.not_before = console, before, limit, not_before
        self.pads, self.now, self.lost = [], None, False
        self.stomped = self.carried = None    # the frames in which it happened
        self.miss = MISSED                    # how far a thrown Mechakoopa passed Bowser
        self.over = self.step(0) or self.stomp(*moves[:6], moves[11]) or self.throw(*moves[6:11])

    def step(self, pad):
        """True if there is no need to go on."""
        seen = self.console.step(pad)
        self.now = Situation(seen)
        self.pads.append(pad)
        self.lost = self.now.lost or seen[WATCHED.index(TRIGGER)][0] != 0
        doing = {koopa[0] for koopa in self.now.koopas}
        if ON_ITS_BACK in doing:
            self.stomped = self.stomped or len(self.pads)
        if CARRIED in doing:
            self.carried = self.carried or len(self.pads)
        return self.lost or self.now.hits > self.before or len(self.pads) >= self.limit

    def stomp(self, place, when, hold, way, steer, again, spin):
        jump = A if spin else B
        while len(self.pads) < when:
            away = place - self.now.x - self.now.speed * abs(self.now.speed) // 40
            if self.step(Y | (RIGHT if away > 2 else LEFT if away < -2 else 0)):
                return True
        for i in range(70):
            if self.stomped:
                break
            if self.step(Y | (jump if i < hold else 0) | (WAYS[way] if i < steer else 0)):
                return True
        for i in range(60):
            lying = [koopa[1] for koopa in self.now.koopas if koopa[0] == ON_ITS_BACK]
            if self.carried or not lying:
                break
            nearest = min(lying, key=lambda x: abs(x - self.now.x))
            if self.step(Y | (RIGHT if nearest > self.now.x else LEFT) | (jump if i < again else 0)):
                return True
        return not self.carried

    def throw(self, walk, way, jump, hold, when):
        for i in range(when):
            if self.step(Y | (WAYS[way] if i < walk else 0) | (B if jump <= i < jump + hold else 0)):
                return True
        for i in range(70):
            if self.step(UP):
                break
            up = [koopa for koopa in self.now.koopas if koopa[0] in (ON_ITS_BACK, FLYING) and koopa[2] < self.now.y - 8]
            if self.now.bowser and len(self.pads) >= self.not_before:
                x, y = self.now.bowser
                self.miss = min([self.miss] + [abs(k[1] - x) + max(0, k[2] - y) / 2 for k in up])
            if i > 6 and not any(koopa[3] < 0 for koopa in up):
                break
        return True

    def worth(self):
        """Less is better. For a hit it is the frames up to it."""
        if self.lost:
            return LOST - len(self.pads)
        if self.now.hits > self.before:
            return len(self.pads)
        if self.carried:
            return CARRIES + self.carried + self.miss
        if self.stomped:
            return STOMPED + self.stomped
        return NOTHING + min((abs(koopa[1] - self.now.x) for koopa in self.now.koopas), default=200)


def search(console, state, before, chance, options, good):
    """Adds to `good`, which all workers share: (worth, moves, pads), the best first."""
    console.load_file(state)
    console.save(1)
    start = time.time()
    while time.time() - start < options.seconds:
        moves = [chance.randint(*ends) for ends in RANGES]
        if good and chance.random() < 0.8:
            old = good[min(int(chance.expovariate(0.25)), len(good) - 1)][1]
            changed = {chance.randrange(len(RANGES)) for _ in range(chance.choice((1, 1, 2, 3)))}
            for i, (least, most) in enumerate(RANGES):
                if i not in changed:
                    moves[i] = old[i]
                elif chance.random() < 0.8:
                    moves[i] = max(least, min(most, old[i] + chance.choice(STEPS)))
        console.load(1)
        limit = min(options.frames, good[0][0] + 12) if good and good[0][0] < CARRIES else options.frames
        done = Try(console, before, moves, limit, options.not_before)
        if all(moves != each[1] for each in list(good)):
            good.append((done.worth(), moves, done.pads))
            good.sort(key=lambda each: each[0])
            del good[KEPT:]


def main():
    parser = argparse.ArgumentParser(description="Finds a quicker next hit on Bowser.")
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", required=True, help="a movie to go on from, ending in the fight")
    parser.add_argument("--seconds", type=int, default=70, help="how long to look")
    parser.add_argument("--frames", type=int, default=290, help="the latest hit")
    parser.add_argument("--not-before", type=int, default=0, help="a throw passes Bowser unharmed before this frame")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    options = parser.parse_args()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    first, good = consoles[0], []
    for pad, second in read(options.after):
        first.step(pad, 1, second)
    for each in consoles:
        each.watch(*WATCHED)
    first.save(0)    # a state in a slot, unlike one in a file, knows the way there, which `movie` needs
    before = Situation(first.step(0)).hits
    first.load(0)
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(len(consoles)) as pool:
        state = os.path.join(folder, "state")
        first.save_file(state)
        chances = [random.Random(options.seed * 100 + i) for i in range(len(consoles))]
        list(pool.map(lambda c, r: search(c, state, before, r, options, good), consoles, chances))
    worth, moves, pads = good[0]
    if worth >= CARRIES:
        raise SystemExit("no hit found; try another --seed")
    first.load(0)
    first.play(pads)
    first.movie(options.movie)
    print(f"a hit after {worth} frames with {moves}; {first.frames} frames in {options.movie}")
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
