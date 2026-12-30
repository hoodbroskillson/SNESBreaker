"""Finds a way to beat Bowser in Super Mario World (USA), from his roof to the credits.

    python3 -I tools/smw/bowser.py BINARY ROM MOVIE --after MOVIE [--seconds N] [--seed N]

The movie to go on from ends on the roof. Bowser is hit by throwing a Mechakoopa up at him, twice in each of
three rounds, and in between flames rain down. The fight is searched stage by stage: a stage ends when he
is hit or begins something else. In each, every worker keeps one state for each kind of situation, goes back to
one of them again and again, and presses buttons at random for a while, as explore.py does. A situation in which a
Mechakoopa lies on its back, is carried, or flies up counts for more, in that order. While there is none, later
is better, since all he can do is stay alive. The next stage goes on from the earliest end anyone found, and
if nobody finds its end, not in twice the time either, the one before is searched again. An early hit can mean
a long wait for the next Mechakoopa, or be one that Mario does not live to use. So after the first hit of a round
the search goes on from one that leaves a Mechakoopa ready, and tries four others before it searches again.
"""
import argparse
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import B, LEFT, RIGHT, UP, Y, Console
from play import DYING, LEVEL, MODE, PLACE, POWER, TRIGGER, read

ALL = 12
KIND, STATUS, SPRITE_X, SPRITE_Y, SPRITE_ROW = (0x9E, ALL), (0x14C8, ALL), (0xE4, ALL), (0xD8, ALL), (0x14D4, ALL)
STAGE, HITS, PASSES = (0x151C, ALL), (0x187B, ALL), (0x1534, ALL)    # of Bowser: the hits left in this round
WATCHED = MODE, TRIGGER, PLACE, POWER, KIND, STATUS, SPRITE_X, SPRITE_Y, SPRITE_ROW, STAGE, HITS, PASSES
BOWSER, BALL, MECHAKOOPA = 0xA0, 0xA1, 0xA2
ON_ITS_BACK, FLYING, CARRIED = 9, 10, 11
AIR = 150          # a Mechakoopa above this was thrown up
ROOF = 0           # the slot of the state where the fight begins; the others are the workers'
SOONER = 30        # seconds for the others to find an earlier end of the stage
FIRST_HITS = 30    # so many ways to the first hit of a round are looked at
READY = 70         # frames that each step in `help` is worth then
LAST_SCENE = 6000  # frames in which the credits must have begun


class Situation:
    def __init__(self, seen):
        mode, trigger, place, power, kinds, status, xs, ys, rows, stages, hits, passes = seen
        self.x, self.y = (int.from_bytes(place[i:i + 2], "little", signed=True) for i in (0, 2))
        self.power = power[0]
        self.lost = trigger[0] == DYING or mode[0] != LEVEL
        there = [i for i in range(ALL) if status[i]]
        him = next((i for i in there if kinds[i] == BOWSER), None)
        self.stage = None if him is None else (hits[him], stages[him])
        self.passes = 0 if him is None else passes[him]
        self.ball = next((xs[i] // 32 for i in there if kinds[i] == BALL), None)
        self.help = 0, 0      # how much a Mechakoopa helps, and for one that flies, how high it is and if below him
        for i in there:
            if kinds[i] == MECHAKOOPA:
                y = ys[i] - (256 if rows[i] else 0)
                if status[i] in (ON_ITS_BACK, FLYING) and y < AIR:
                    below = him is not None and abs(xs[i] - xs[him] - 16) < 40
                    this = 4, (AIR - y) // 16 + 5 * below
                else:
                    this = {ON_ITS_BACK: 2, CARRIED: 3}.get(status[i], 1), 0
                self.help = max(self.help, this)

    def cell(self, frame):
        age = (frame // 90, self.ball) if self.help[0] else (frame // 24,)
        return self.help, self.power, self.x // 24, self.y // 40, self.passes, age


class Kept:
    def __init__(self, slot, frame, now, before, pads, tries=0):
        self.slot, self.frame, self.now, self.before, self.pads, self.tries = slot, frame, now, before, pads, tries

    def path(self):
        parts, at = [], self
        while at:
            parts.append(at.pads)
            at = at.before
        return [pad for part in reversed(parts) for pad in part]


def buttons(now, chance):
    """What to press next, one pad for each frame."""
    long, way, pick = chance.choice((4, 8, 12, 20)), chance.choice((0, LEFT, RIGHT)), chance.random()
    if now.help[0] == 3:      # he carries one, so throw it up, perhaps out of a jump, or walk under Bowser
        if pick < 0.35:
            return [Y | UP] * chance.choice((1, 3)) + [UP] * chance.choice((2, 4)) + [0] * long
        if pick < 0.55:
            return [Y | B | way] * long + [Y | UP] * 2 + [UP] * 3
        return [Y | way] * long if pick < 0.8 else [Y | B | way] * long
    if pick < 0.35:
        return [Y | way] * long
    if pick < 0.6:
        return [way | Y] + [Y | B | way] * long
    if pick < 0.8:
        return [0 if pick < 0.7 else way] * long
    return [Y | B | way] * long


def one_worker(console, state, until, chance, ends):
    """Looks for the end of this stage. Puts what it finds into `ends`, shared by all: frames and pads."""
    console.load_file(state)
    now = Situation(console.step(0))
    stage, slots, first_help = now.stage, 2, float("inf")
    console.save(1)
    kept = {now.cell(1): Kept(1, 1, now, None, [0])}
    while time.time() < until[0]:
        some = chance.sample(list(kept.values()), min(6, len(kept)))
        at = min(some, key=lambda k: k.tries / 2 - 4 * k.now.help[0] - k.now.help[1] / 2 - (k.now.power > 0)
                 - min(k.frame, first_help) / 16)
        at.tries += 1
        console.load(at.slot)
        for _ in range(chance.choice((1, 3, 8))):
            used = []
            for pad in buttons(at.now, chance):
                now = Situation(console.step(pad))
                used.append(pad)
                if now.lost or now.stage != stage:
                    break
            if now.lost:
                break
            frame = at.frame + len(used)
            if now.stage != stage:
                ends.append((frame, Kept(None, frame, now, at, used).path(), now.stage))
                until[0] = min(until[0], time.time() + SOONER)
                break
            if now.help[0]:
                first_help = min(first_help, frame)
            cell = now.cell(frame)
            old = kept.get(cell)
            if old and old.frame <= frame:
                at = Kept(None, frame, now, at, used)
                continue
            console.save(slots)
            at = kept[cell] = Kept(slots, frame, now, at, used, old.tries if old else 0)
            slots += 1
    for slot in range(1, slots):
        console.drop(slot)


def in_order(console, state, ends):
    """The ends of a stage, the one to go on from first. For most that is the earliest. After the first hit of a
    round the next Mechakoopa counts too: with none left there is a wait for one, and best is one on its back."""
    ends = sorted(ends, key=lambda end: end[0])
    if not ends[0][2] or ends[0][2][0] != 1:
        return ends[:1]
    different, some = {}, []
    for end in ends[:60]:
        different.setdefault((end[0], len(end[1]), tuple(end[1][-60:])), end)
    for end in list(different.values())[:FIRST_HITS]:
        console.load_file(state)
        console.play(end[1])
        some.append((end[0] - READY * Situation(console.step(0, 0)).help[0], len(some), end))
    return [end for _, _, end in sorted(some)[:5]]


def fight(consoles, folder, seconds, seed):
    """Every pad from here to his last hit. The first console stands where the fight begins."""
    chance = random.Random(seed)
    states, ways, patience, others = [os.path.join(folder, "0")], [[]], 1, []
    consoles[0].save_file(states[0])
    with ThreadPoolExecutor(len(consoles)) as pool:
        for turn in range(1, 200):
            until, ends = [time.time() + seconds * patience], []
            seeds = [chance.random() for _ in consoles]
            list(pool.map(lambda c, s: one_worker(c, states[-1], until, random.Random(s), ends), consoles, seeds))
            if not ends and patience == 1 and not others:
                print("no end of this stage found; once more, for twice as long", flush=True)
                patience = 2
                continue
            patience = 1
            if not ends:
                print("no end of this stage found; back to the one before", flush=True)
                if len(states) > 1:
                    states.pop()
                    ways.pop()
                if not others:
                    continue
                print("another first hit instead", flush=True)
                _, pads, stage = others.pop(0)
            else:
                (_, pads, stage), *others = in_order(consoles[0], states[-1], ends)
            consoles[0].load_file(states[-1])
            consoles[0].play(pads)
            states.append(os.path.join(folder, str(turn)))
            ways.append(pads)
            consoles[0].save_file(states[-1])
            print(f"{sum(map(len, ways))} frames: hits left in this round {stage and stage[0]}, "
                  f"he does {stage and stage[1]}", flush=True)
            if stage is None or stage[0] == 0:
                return [pad for way in ways for pad in way]
    raise SystemExit("he was not beaten")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", required=True, help="a movie to go on from, ending on Bowser's roof")
    parser.add_argument("--seconds", type=int, default=150, help="for each stage, at most")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    options = parser.parse_args()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    first = consoles[0]
    for pad, second in read(options.after):
        first.step(pad, 1, second)
    for each in consoles:
        each.watch(*WATCHED)
    if Situation(first.step(0)).stage is None:
        raise SystemExit("the movie to go on from does not end on Bowser's roof")
    # A state in a slot, unlike one in a file, knows the way there, which `movie` needs.
    first.save(ROOF)
    with tempfile.TemporaryDirectory() as folder:
        pads = fight(consoles, folder, options.seconds, options.seed)
    first.load(ROOF)
    first.play(pads)
    print(f"he is beaten {len(pads)} frames after the start", flush=True)
    for _ in range(LAST_SCENE // 60):
        first.step(0, 60)
        if first.peek(MODE)[0][0] != LEVEL:
            break
    else:
        raise SystemExit("the credits did not begin")
    first.movie(options.movie)
    print(f"{first.frames} frames in {options.movie}")
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
