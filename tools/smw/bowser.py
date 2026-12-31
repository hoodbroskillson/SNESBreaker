"""Finds a way to beat Bowser in Super Mario World (USA), from his roof to the credits.

    python3 -I tools/smw/bowser.py BINARY ROM MOVIE --after MOVIE [--rounds N] [--seed N]

The movie to go on from ends on the roof, or later in the fight. Bowser is hit by throwing a Mechakoopa up at him,
twice in each of three rounds, and in between flames rain down. The fight is searched round by round, by a beam in
each worker, and the next round goes on from the earliest end of the last.

The states of a beam are sorted by how far they are: the hits in this round, and then what the best Mechakoopa
is doing: it walks, lies on its back, is carried, or flies up. Each kind has the same number of seats, or
those that are close to a throw would push out all the others, and it often fails. Within a kind it counts how far
Mario is from the Mechakoopa, or it from Bowser. While there is none he only has to stay alive, and few states do.

With --rounds 1 it stops at the end of this round, and the movie it writes can be gone on from. A movie that ends
just as the Mechakoopas come saves the long wait before them, to try the two hits again with another --seed.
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
from play import DYING, LEVEL, MODE, PLACE, TRIGGER, read

ALL = 12
KIND, STATUS, FALLING = (0x9E, ALL), (0x14C8, ALL), (0xAA, ALL)
SPRITE_X, SPRITE_Y, SPRITE_PAGE, SPRITE_ROW = (0xE4, ALL), (0xD8, ALL), (0x14E0, ALL), (0x14D4, ALL)
STAGE, HITS = (0x151C, ALL), (0x187B, ALL)    # of Bowser: the hits left in this round
HURT = 0x14B5, 1    # runs down after a hit, and only then the hit is counted
SPEED = 0x7B, 1
WATCHED = (MODE, TRIGGER, PLACE, KIND, STATUS, FALLING, SPRITE_X, SPRITE_Y, SPRITE_PAGE, SPRITE_ROW, STAGE, HITS,
           HURT, SPEED)
BOWSER, MECHAKOOPA = 0xA0, 0xA2
ALIVE, ON_ITS_BACK, FLYING, CARRIED = 8, 9, 10, 11
NONE, WALKS, LIES, HELD, RISES = range(5)
FLOOR = 0x98      # a Mechakoopa above this was thrown up
HOLD = 8          # frames between two looks at the states
IDLE = 16, 3      # the beam and the tries while there is no Mechakoopa
LATE = 80         # frames after the first hit in which the others may still catch up
ROOF = 0          # the slot of the state to go on from
LAST_SCENE = 6000    # frames in which the credits must have begun


def signed(byte):
    return byte - 256 if byte > 127 else byte


class Situation:
    def __init__(self, seen):
        mode, trigger, place, kinds, status, falls, xs, ys, pages, rows, stages, hits, hurt, speed = seen
        self.x, self.y = (int.from_bytes(place[i:i + 2], "little", signed=True) for i in (0, 2))
        self.speed = signed(speed[0])
        self.lost = trigger[0] == DYING or mode[0] != LEVEL
        self.stage, self.bowser, self.koopas = None, None, []
        for i in range(ALL):
            x, y = xs[i] + 256 * signed(pages[i]), ys[i] + 256 * signed(rows[i])
            if status[i] and kinds[i] == BOWSER:
                self.stage, self.bowser = (hits[i], stages[i]), (x + 16, y)
            elif status[i] >= ALIVE and kinds[i] == MECHAKOOPA:
                self.koopas.append((status[i], x, y, signed(falls[i])))
        self.hits = 0 if self.stage is None else 2 - self.stage[0] + (hurt[0] > 0)
        self.waits = not self.koopas and not self.hits
        self.best = max(map(self.worth, self.koopas), default=(NONE, 0))

    def worth(self, koopa):
        """What this Mechakoopa is doing, and how good that is among those that do the same."""
        status, x, y, falls = koopa
        away, below = abs(x - self.x), abs(y - self.y - 16) / 5
        over, high = self.bowser or (128, 0)
        if status == CARRIED:
            return HELD, -abs(self.x - over) * 0.3 - self.y * 0.1
        if status not in (ON_ITS_BACK, FLYING):
            return WALKS, -away - 20 * (self.y + 16 > y)
        if y < FLOOR and (y < self.y - 24 or falls < 0) and falls < 16:
            return RISES, -abs(x - over) - max(0, high - y) * 0.1 * (falls > 0)
        return LIES, -away - below

    def kind(self):
        return self.hits, self.best[0], len(self.koopas)

    def cell(self):
        there = tuple(sorted((status, x // 16, y // 24) for status, x, y, _ in self.koopas))
        return self.hits, self.best[0], self.x // 6, self.y // 10, self.speed // 24, there

    def over_since(self, before):
        """Whether the round, or the whole fight, has ended."""
        return self.stage is None or self.stage[0] == 0 or before.stage[0] == 1 and self.stage[0] == 2


class Kept:
    def __init__(self, slot, now, before=None, pads=()):
        self.slot, self.now, self.before, self.pads = slot, now, before, pads

    def path(self):
        parts, at = [], self
        while at:
            parts.append(at.pads)
            at = at.before
        return [pad for part in reversed(parts) for pad in part]


def buttons(now, last, chance):
    """What to press in the next frames. `last` is the pad before them."""
    way, pick = chance.choice((0, LEFT, RIGHT)), chance.random()
    if any(koopa[0] == CARRIED for koopa in now.koopas):
        if now.bowser and chance.random() < 0.5:
            way = RIGHT if now.bowser[0] > now.x else LEFT
        if pick < 0.35:       # throw it up
            wait = chance.randrange(HOLD - 1)
            return [Y | way | chance.choice((0, B))] * wait + [Y | UP] + [UP] * (HOLD - 1 - wait)
        return [Y | way] * HOLD if pick < 0.65 else [Y | B | way] * HOLD
    if now.koopas and chance.random() < 0.6:
        nearest = min(now.koopas, key=lambda koopa: abs(koopa[1] - now.x))
        way = RIGHT if nearest[1] > now.x else LEFT
    if pick < 0.4:
        return [Y | way] * HOLD
    if pick < 0.75:           # a new jump, with a spin
        wait = chance.choice((0, 0, 2, 4, 6))
        return [way | last & (B | Y)] * wait + [way] + [Y | A | way] * (HOLD - 1 - wait)
    return [way] * HOLD if pick < 0.85 else [Y | B | way] * HOLD


def seats(found, beam, chance):
    """Those to go on from: as many of each kind of situation, two thirds of them the best and the rest by lot."""
    kinds = {}
    for each in found:
        kinds.setdefault(each.now.kind(), []).append((each.now.best[1] + chance.random() * 6, len(kinds), each))
    chosen, first = [], sorted(kinds, reverse=True)[:6]
    many = max(4, beam // max(1, len(first)))
    for kind in first:
        some = [each for _, _, each in sorted(kinds[kind], key=lambda one: -one[0])]
        best, others = some[:many * 2 // 3], some[many * 2 // 3:]
        chosen += best + chance.sample(others, min(len(others), many - len(best)))
    return chosen


def one_round(console, state, beam, tries, chance, enough):
    """The pads up to the end of this round, or None. It gives up at the frame in `enough`, shared by all."""
    console.load_file(state)
    states, slot, frame, first_hit = [Kept(1, Situation(console.step(0)), None, [0])], 2, 1, None
    console.save(1)
    while states and frame < enough[0]:
        waits = all(each.now.waits for each in states)
        found = {}
        for at in states:
            for _ in range(IDLE[1] if waits else tries):
                console.load(at.slot)
                used = []
                for pad in buttons(at.now, at.pads[-1], chance):
                    now = Situation(console.step(pad))
                    used.append(pad)
                    if now.lost or now.over_since(at.now):
                        break
                if now.lost:
                    continue
                if now.over_since(at.now):
                    enough[0] = min(enough[0], frame + len(used))
                    return Kept(None, now, at, used).path()
                if now.cell() not in found:
                    console.save(slot)
                    found[now.cell()] = Kept(slot, now, at, used)
                    slot += 1
        for each in states:
            console.drop(each.slot)
        frame += HOLD
        after = list(found.values())
        if first_hit is None and any(each.now.hits for each in after):
            first_hit = frame
        able = [each for each in after if each.now.hits or first_hit is None or frame < first_hit + LATE]
        waits = all(each.now.waits for each in able)
        states = seats(able, IDLE[0] if waits else beam, chance)
        chosen = {each.slot for each in states}
        for each in after:
            if each.slot not in chosen:
                console.drop(each.slot)
    for each in states:
        console.drop(each.slot)
    return None


def main():
    parser = argparse.ArgumentParser(description="Finds a way to beat Bowser, from his roof on.")
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", required=True, help="a movie to go on from, ending on Bowser's roof")
    parser.add_argument("--rounds", type=int, default=3, help="so many rounds from there, at most")
    parser.add_argument("--beam", type=int, default=64, help="how many states to keep")
    parser.add_argument("--tries", type=int, default=6, help="how often to go on from each")
    parser.add_argument("--frames", type=int, default=6000, help="the longest round")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    options = parser.parse_args()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    first, chance = consoles[0], random.Random(options.seed)
    for pad, second in read(options.after):
        first.step(pad, 1, second)
    for each in consoles:
        each.watch(*WATCHED)
    # A state in a slot, unlike one in a file, knows the way there, which `movie` needs.
    first.save(ROOF)
    if Situation(first.step(0)).stage is None:
        raise SystemExit("the movie to go on from does not end on Bowser's roof")
    first.load(ROOF)
    pads, beaten, start = [], False, time.time()
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(len(consoles)) as pool:
        state = os.path.join(folder, "state")
        for turn in range(options.rounds):
            first.save_file(state)
            enough, seeds = [options.frames], [random.Random(chance.random()) for _ in consoles]
            ways = pool.map(lambda c, s: one_round(c, state, options.beam, options.tries, s, enough), consoles, seeds)
            ways = [way for way in ways if way]
            if not ways:
                raise SystemExit("no end of this round found; try another --seed")
            pads += min(ways, key=len)
            first.load(ROOF)
            seen = first.play(pads)
            now = Situation(seen)
            print(f"{time.time() - start:.0f} s: a round of {len(min(ways, key=len))} frames", flush=True)
            beaten = now.stage is None or now.stage[0] == 0
            if beaten:
                break
    if beaten:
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
