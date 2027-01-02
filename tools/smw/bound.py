"""Tests the rules from which docs/bound.md gets its lower bound, for the first hall of Bowser's castle.

    python3 -I tools/smw/bound.py BINARY ROM [--seconds N] [--seed N] [--workers N] [--state FILE]
                                 [--rules routine|steady]

It plays tools/smw/star-road.sbm up to the hall, which takes most of a minute; --state keeps the state there for the next
time. From there it first goes on with the movie, and then presses buttons at random, often after running plainly for a
while, since much is only possible with a full run meter, and sometimes mostly to the left. After every frame it checks the rules, and says where
one was broken. That none was broken is no proof: the rules are what the theorem takes for granted.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, DOWN, LEFT, RIGHT, UP, X, Y, Console
from play import DYING, LEVEL, read

HALL = 30150                       # the frame of the movie in which he can first move there
PLACE, PART, SPEED, METER, TRIGGER, MODE = (0x94, 2), 0x13DA, (0x7A, 2), 0x13E4, 0x71, 0x100
GOAL = 0x24C0                      # the leftmost place from which door 2 opens. Places count 1/16 pixel
# Each has EXTRA, which is how far he may get in all beyond what the speeds give, by walls or flight; then the gain in speed
# and the top speed, before the run meter was full and after. The speeds of the first are all that the game's routine can give,
# as speed.py shows. Those of the second are what running keeps up, and hold only as far as they were tested.
RULES = {"routine": (384, (384, 37 * 256), (1536, 107 * 128)), "steady": (512, (384, 36 * 256), (1536, 48 * 256))}
EXTRA, EARLY, LATE = RULES["steady"]
TURN, NEED, RISE, FULL = 1152, 34 * 256 + 1, 2, 112
WAYS = RIGHT, RIGHT, RIGHT, 0, LEFT, RIGHT | DOWN, DOWN, RIGHT | UP, UP
BUTTONS = Y, Y, Y, 0, Y | B, Y | B, B, A, A | Y, X
LONGEST = 225


class Look:
    """What the theorem sees: how far he has been, how fast he goes either way, and how full the meter has been.

    Speed above the top counts as the top. What he gets from it all the same, or from a push, comes out of EXTRA, and
    what is left of that is part of the place: who takes it only uses what he already had."""
    def __init__(self, seen, before=None):
        place, part, speed, meter = (int.from_bytes(each, "little") for each in seen[:4])
        self.reached = place * 16 + part // 16 if place < 0x8000 else 0
        self.meter, self.left = meter, EXTRA
        if before:
            self.reached, self.meter = max(self.reached, before.reached), max(self.meter, before.meter)
            self.left = before.left - max(0, self.reached - before.reached - before.speed // 256)
        self.speed = min(speed, 0x10000 - speed, (LATE if self.meter >= FULL else EARLY)[1])
        self.place = self.reached + max(0, self.left)


def broken(a, b):
    """The rules that the frame from a to b does not obey, as `Obeys` in crates/bound/specs has them."""
    gain, top = LATE if b.meter >= FULL else EARLY
    rules = {"place": b.place <= a.place + a.speed // 256, "speed": b.speed <= max(a.speed + gain, TURN),
             "top": b.speed <= top, "meter": b.meter <= a.meter + RISE,
             "need": b.meter <= a.meter or a.speed >= NEED}
    return [name for name, good in rules.items() if not good]


def presses(chance):
    """Runs plainly for a while, mostly, and then anything."""
    turned = LEFT | RIGHT if chance.random() < .15 else 0
    pads = [RIGHT | Y] * (chance.choice((0, 20, 40, 60, 80, 85, 90, 100, 130)) if chance.random() < .8 else 0)
    while len(pads) < LONGEST:
        way = chance.choice(WAYS)
        way ^= turned if way & turned else 0
        pads += [way | chance.choice(BUTTONS)] * chance.choice((1, 1, 2, 3, 5, 8, 15))
    return pads


def test(console, seed, seconds, first):
    """Counts of frames, runs and broken rules, what was broken, how soon he was at the goal, and how much of EXTRA he used."""
    chance, until, count, found, best, most = random.Random(seed), time.time() + seconds, Counter(), [], None, 0
    while time.time() < until:
        before = Look(console.load(0))
        count["runs"] += 1
        for n, pad in enumerate(first if count["runs"] == 1 and first else presses(chance)):
            seen = console.step(pad)
            now = Look(seen, before)
            count["frames"] += 1
            count["full"] += now.meter >= FULL
            most = max(most, EXTRA - now.left)
            for rule in broken(before, now):
                count[rule] += 1
                found.append(f"{rule}: {vars(before)} then {vars(now)}, x={int.from_bytes(seen[0], 'little'):X}")
            if now.reached >= GOAL:
                best = min(best or LONGEST, n + 1)
                break
            if seen[5][0] != LEVEL or seen[4][0] == DYING:
                break
            before = now
    return count, found, best, most


def fewest(binary, start, place):
    """The number of frames that the checked calculation gives from that place."""
    words = [",".join(map(str, each)) for each in ((place, start.speed, start.meter), EARLY, LATE, (NEED, RISE, FULL))]
    return int(subprocess.run([binary, "bound", "--start", words[0], "--goal", str(GOAL), "--early", words[1],
                               "--late", words[2], "--turn", str(TURN), "--meter", words[3]],
                              check=True, capture_output=True, text=True).stdout)


def consoles_at_hall(options):
    """A console for each worker, with the start of the hall loaded, and what the movie presses from there on."""
    movie = os.path.join(os.path.dirname(os.path.abspath(__file__)), "star-road.sbm")
    pads = [pad for pad, _ in read(movie)]
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    with tempfile.TemporaryDirectory() as folder:
        state = options.state or os.path.join(folder, "hall")
        if not os.path.exists(state):
            for at in range(0, HALL, 50):
                consoles[0].play(pads[at:min(at + 50, HALL)])
            consoles[0].save_file(state)
        for console in consoles:
            console.load_file(state)
    return consoles, pads[HALL:HALL + LONGEST]


def main():
    global EXTRA, EARLY, LATE
    parser = argparse.ArgumentParser(description="Tests the rules of the lower bound by playing at random.")
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("--seconds", type=float, default=50)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--state", help="where to keep the state at the start of the hall")
    parser.add_argument("--rules", choices=RULES, default="steady", help="which of the two sets in docs/bound.md")
    options = parser.parse_args()
    EXTRA, EARLY, LATE = RULES[options.rules]
    consoles, pads = consoles_at_hall(options)
    for console in consoles:
        console.watch(PLACE, PART, SPEED, METER, TRIGGER, MODE)
        console.save(0)
    with ThreadPoolExecutor(options.workers) as pool:
        start = Look(consoles[0].load(0))
        parts = list(pool.map(lambda n: test(consoles[n], options.seed * 1000 + n, options.seconds,
                                        pads if n == 0 else None), range(len(consoles))))
    count = sum((part[0] for part in parts), Counter())
    print(f"{count['runs']} runs, {count['frames']} frames, {count['full']} of them after the meter was full")
    for line in [line for part in parts for line in part[1]][:20]:
        print(line)
    print(f"he got {max(part[3] for part in parts) / 16} pixels beyond the speeds in one run at most; {EXTRA / 16} are allowed")
    least = fewest(options.binary, start, start.place)
    print(f"by the rules he needs at least {least} frames; the soonest here took {min((p[2] for p in parts if p[2]), default='-')}")
    if options.rules == "routine":
        low, high = 1, least    # what he needs if a wall pushes him in every frame is between these
        while high - low > 1:
            tried = (low + high) // 2
            good = fewest(options.binary, start, start.reached + 16 * (tried - 1)) >= tried
            low, high = (tried, high) if good else (low, tried)
        print(f"if a wall pushed him in every frame he would still need at least {low}")
    for console in consoles:
        console.close()
    bad = sum(count[rule] for rule in ("place", "speed", "top", "meter", "need"))
    print(f"rules broken: {bad} times")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
