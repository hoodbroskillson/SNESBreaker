"""Shows what Super Mario World (USA) can do to Mario's speed and place in a frame, from its own code. docs/bound.md says what for.

    python3 -I tools/smw/speed.py BINARY ROM [--seconds N] [--seed N] [--workers N] [--state FILE]

The game has one routine that changes his running speed and the run meter. This goes through it with a given speed and
meter and every content that the rest of the memory can have: a byte that is not known is the set of all its values,
where the routine can branch both ways it goes both ways, and where a byte picks a place in a table each place is tried.
It starts from every speed that is a multiple of 1/2 up to the top, checks that no other speed comes out, and that what
comes out obeys the rules. Two more pieces of code get the same: the one that moves him by his speed, which has to do so
exactly, and the one for walls, which may push him by one pixel. That covers every frame, as far as this holds:

- the bytes in GIVEN are as it says there, and he does not fly before the run meter was full
- nothing else changes his speed, his place or the meter, but that a wall can take the whole units of the speed away

Random play in the hall then tests both: every frame has to be one that they were found to allow.
The ROM is read here and nothing of it is in this file.
"""
import argparse
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bound import FULL, METER, MODE, NEED, PART, PLACE, RISE, RULES, SPEED, TRIGGER, TURN, consoles_at_hall, presses
from play import DYING, LEVEL

START = 0xD5F2                     # where the routine for the speed begins, in bank 0
MOVE = 0xDC4F                      # the one that moves him, to the side if X is 0
WALL, WALL_END = 0xEA13, 0xEA20    # what a wall that he touches does to his place. A has the side: 1 or 2, or 3 for both
PUFF = 0xFE4A                      # draws a puff of smoke. It is not followed: all that is taken of it is that X and Y stay
SPEED_LOW, SPEED_HIGH, SLIPPERY, FACING, SLOPE, ON_SLOPE, FLIGHT = 0x7A, 0x7B, 0x86, 0x76, 0x13E1, 0x13EE, 0x1407
ANY, BIT = frozenset(range(256)), frozenset((0, 1))
FLAT = frozenset((0,))
WINGS = frozenset((0, 0x68, 0x70))    # in flight he counts as on one of two slopes of their own
GIVEN = {SLIPPERY: FLAT, FACING: BIT, SLOPE: FLAT, ON_SLOPE: FLAT}    # before the meter was full; then SLOPE is one of WINGS
_, EARLY, LATE = RULES["routine"]    # the most he gains and the top speed, before the meter was full and after
DIRECTION = 0x01                   # the routine keeps the way he wants to go here
# What it stores elsewhere counts as not known afterwards. That can only add ways, and far fewer have to be told apart.
KEPT = {SPEED_LOW, SPEED_HIGH, METER, SLOPE, DIRECTION, PLACE[0], PLACE[0] + 1, PART}
STEP = 128                         # speeds come in multiples of this
BRANCHES = {0x10: ("n", 0), 0x30: ("n", 1), 0xD0: ("z", 0), 0xF0: ("z", 1), 0x90: ("c", 0), 0xB0: ("c", 1),
            0x50: ("v", 0), 0x70: ("v", 1)}
# What an instruction does, and how it says with what: a number, a place in the first page,
# the same plus X, a place, a place plus X or Y.
LOADS = {0xA9: ("a", "#"), 0xA5: ("a", "d"), 0xAD: ("a", "m"), 0xBD: ("a", "x"), 0xB9: ("a", "y"), 0xB5: ("a", "e"), 0xA2: ("x", "#"),
         0xA6: ("x", "d"), 0xAE: ("x", "m"), 0xA0: ("y", "#"), 0xA4: ("y", "d"), 0xAC: ("y", "m"), 0xBC: ("y", "x")}
STORES = {0x85: ("a", "d"), 0x8D: ("a", "m"), 0x86: ("x", "d"), 0x8E: ("x", "m"), 0x84: ("y", "d"), 0x8C: ("y", "m"),
          0x64: (None, "d"), 0x9C: (None, "m"), 0x95: ("a", "e"), 0x9D: ("a", "x")}
SUMS = {0x29: ("and", "#"), 0x49: ("xor", "#"), 0x5D: ("xor", "x"), 0x59: ("xor", "y"), 0x05: ("or", "d"),
        0x0D: ("or", "m"), 0x69: ("add", "#"), 0x65: ("add", "d"), 0x79: ("add", "y"), 0x7D: ("add", "x"), 0x75: ("add", "e"), 0x09: ("or", "#"), 0xE9: ("sub", "#"),
        0xF9: ("sub", "y"), 0xFD: ("sub", "x")}
COMPARES = {0xC9: ("a", "#"), 0xC5: ("a", "d"), 0xCD: ("a", "m"), 0xD9: ("a", "y"), 0xC0: ("y", "#"), 0xE0: ("x", "#")}
MOVES = {0x8A: ("x", "a", 0), 0x98: ("y", "a", 0), 0xAA: ("a", "x", 0), 0xA8: ("a", "y", 0), 0x1A: ("a", "a", 1),
         0xE8: ("x", "x", 1), 0xC8: ("y", "y", 1), 0xCA: ("x", "x", -1)}


def signed(number, bits):
    return number - (1 << bits) if number >> (bits - 1) & 1 else number


class Way:
    """One way through the routine: registers, flags and bytes of memory, each as the set of what it can be."""
    def __init__(self, memory, at=START):
        self.at, self.wide, self.back, self.saved, self.memory = at, False, (), (), memory
        self.a = self.x = self.y = ANY
        self.n = self.z = self.c = self.v = BIT

    def copy(self, **changes):
        other = Way.__new__(Way)
        other.__dict__.update(self.__dict__, memory=dict(self.memory), **changes)
        return other

    def key(self):
        return (self.at, self.wide, self.back, self.saved, self.a, self.x, self.y, self.n, self.z, self.c, self.v,
                frozenset(self.memory.items()))


class Routine:
    def __init__(self, path):
        with open(path, "rb") as file:
            self.rom = file.read()
        self.rom = self.rom[len(self.rom) % 1024:]    # without the header that some dumps have

    def read(self, way, place, wide):
        """What a byte or a word can be."""
        if not wide:
            return frozenset((self.rom[place & 0x7FFF],)) if place >= 0x8000 else way.memory.get(place, ANY)
        high = self.read(way, place + 1, False)
        return frozenset(low | h << 8 for low in self.read(way, place, False) for h in high)

    def outcomes(self, speed, meter, flying):
        """Every speed and meter that can come out."""
        memory = {**GIVEN, SLOPE: WINGS if flying else FLAT, FLIGHT: ANY if flying else FLAT, SPEED_LOW: frozenset((speed & 255,)),
                  SPEED_HIGH: frozenset((speed >> 8 & 255,)), METER: frozenset((meter,))}
        return {(signed(s, 16), m) for way in self.ends(Way(memory)) for s in self.read(way, SPEED_LOW, True)
                for m in self.read(way, METER, False)}

    def ends(self, start, last=None):
        """Every way from there, at the end of the routine or at the place `last`."""
        found, ways, seen = [], [start], set()
        while ways:
            way = ways.pop()
            while way.key() not in seen:
                seen.add(way.key())
                ends = self.follow(way) if way.at != last else None
                if ends is None:
                    found.append(way)
                    break
                if ends:
                    way, *more = ends
                    ways += more
        return found

    def follow(self, way):
        """Does one instruction. If there are several ways on, it gives them all; None is the end."""
        code, first, second = (self.rom[(way.at + n) & 0x7FFF] for n in range(3))
        word, here = first | second << 8, way.at
        if code in BRANCHES:
            flag, wanted = BRANCHES[code]
            return [way.copy(at=here + 2 + (signed(first, 8) if value == wanted else 0), **{flag: frozenset((value,))})
                    for value in getattr(way, flag)]
        if code == 0x80:
            way.at = here + 2 + signed(first, 8)
        elif code == 0x4C:
            way.at = word
        elif code == 0x20 and word == PUFF:
            way.at, way.a, way.n, way.z, way.c, way.v = here + 3, ANY, BIT, BIT, BIT, BIT
        elif code == 0x20:
            way.at, way.back = word, way.back + (here + 3,)
        elif code == 0x60:
            if not way.back:
                return None
            way.at, way.back = way.back[-1], way.back[:-1]
        elif code in (0xC2, 0xE2) and first == 0x20:
            way.at, way.wide = here + 2, code == 0xC2
        elif code == 0x08:
            way.at, way.saved = here + 1, way.saved + ((way.wide, way.n, way.z, way.c, way.v),)
        elif code == 0x28:
            way.at, (way.wide, way.n, way.z, way.c, way.v), way.saved = here + 1, way.saved[-1], way.saved[:-1]
        elif code in (0x18, 0x38):
            way.at, way.c = here + 1, frozenset((int(code == 0x38),))
        elif code in MOVES:
            source, target, more = MOVES[code]
            self.put(way, target, frozenset(value + more for value in getattr(way, source)))
            way.at = here + 1
        elif code in (0x0A, 0x4A):
            top = 15 if way.wide else 7
            way.c = frozenset(value >> top & 1 if code == 0x0A else value & 1 for value in way.a)
            self.put(way, "a", frozenset(value << 1 if code == 0x0A else value >> 1 for value in way.a))
            way.at = here + 1
        else:
            return self.with_memory(way, code, first, word)
        return []

    @staticmethod
    def put(way, register, values):
        """Sets a register, and the flags that go with it."""
        bits = 16 if register == "a" and way.wide else 8
        values = frozenset(value & (1 << bits) - 1 for value in values)
        setattr(way, register, values)
        way.n, way.z = frozenset(value >> (bits - 1) for value in values), frozenset(int(value == 0) for value in values)

    def with_memory(self, way, code, first, word):
        table = next((t for t in (LOADS, STORES, SUMS, COMPARES, {0x24: ("bit", "d"), 0xC6: ("less", "d")}) if code in t), None)
        if table is None:
            raise SystemExit(f"the routine has an instruction that is not known here: {code:02X} at {way.at:04X}. Is it the USA ROM?")
        what, how = table[code]
        index = {"x": "x", "e": "x", "y": "y"}.get(how)
        if index and len(getattr(way, index)) > 1:    # one way for each place in the table
            if len(getattr(way, index)) > 16:
                raise SystemExit(f"anything could be read at {way.at:04X}")
            return [way.copy(**{index: frozenset((value,))}) for value in getattr(way, index)]
        wide = way.wide and not (table is LOADS and what != "a")
        place = first if how in "de" else word
        if index:
            place += next(iter(getattr(way, index)))
        way.at += 2 if how in "de" or how == "#" and not wide else 3
        if table is STORES:
            values = getattr(way, what) if what else frozenset((0,))
            if place in KEPT:
                way.memory[place] = frozenset(value & 255 for value in values)
            if wide:
                if len(values) > 1:
                    raise SystemExit("a word of which too little is known is stored")
                if place + 1 in KEPT:
                    way.memory[place + 1] = frozenset(value >> 8 for value in values)
            return []
        values = self.read(way, place, wide) if how != "#" else frozenset((word if wide else first,))
        bits = 16 if wide else 8
        if table is LOADS:
            self.put(way, what, values)
        elif table is COMPARES:
            less = frozenset(a - b for a in getattr(way, what) for b in values)
            way.c, way.z = frozenset(int(d >= 0) for d in less), frozenset(int(d == 0) for d in less)
            way.n = frozenset(d >> (bits - 1) & 1 for d in less)
        elif what == "bit":
            way.z = frozenset(int(a & b == 0) for a in way.a for b in values)
            way.n, way.v = (frozenset(b >> n & 1 for b in values) for n in (bits - 1, bits - 2))
        elif what == "less":
            values = frozenset(value - 1 & 255 for value in values)
            if place in KEPT:
                way.memory[place] = values
            way.n, way.z = frozenset(v >> 7 for v in values), frozenset(int(v == 0) for v in values)
        elif what in ("add", "sub"):
            other = values if what == "add" else frozenset(value ^ (1 << bits) - 1 for value in values)
            total = frozenset(a + b + c for a in way.a for b in other for c in way.c)
            way.c, way.v = frozenset(t >> bits for t in total), BIT
            self.put(way, "a", total)
        else:
            self.put(way, "a", frozenset({"and": a & b, "or": a | b, "xor": a ^ b}[what] for a in way.a for b in values))
            if what == "and" and 1 < len(way.a) <= 4:    # so that it stays known which way he is turned
                ends = [way.copy() for _ in way.a]
                for end, value in zip(ends, way.a):
                    self.put(end, "a", frozenset((value,)))
                return ends
        return []


def explore(job):
    path, speed, meter, late = job
    return (speed, meter, late), Routine(path).outcomes(speed, meter, late)


def check(path, pool):
    """All that can come out, for each start, and what of it breaks a rule.

    The routine adds a number to the meter and compares the sum with 0 and FULL. So one meter in the
    middle stands for all but the few at either end, which are tried as well."""
    jobs = [(path, n * STEP, meter, late) for late, (_, top) in ((False, EARLY), (True, LATE))
            for n in range(-top // STEP, top // STEP + 1) for meter in ((0, FULL // 2, FULL - 2, FULL - 1, FULL) if late else (0, FULL // 2, FULL - 3))]
    table, wrong = {}, []
    for start, ends in pool.map(explore, jobs, chunksize=4):
        table[start] = ends
        (speed, meter, late), (gain, top) = start, LATE if start[2] else EARLY
        for after, filled in ends:
            if (after % STEP or abs(after) > top or abs(after) > max(abs(speed) + gain, TURN) or filled > meter + RISE
                    or filled > meter and abs(speed) < NEED):
                wrong.append((start, (after, filled)))
    return table, wrong


def check_moves(path):
    """How many cases were tried of moving him and of walls, and those that do something else than they should."""
    routine, cases, wrong = Routine(path), 0, []
    sixteenths = 16 * 0x10000
    for x in (0, 1, 0x7F, 0xFF, 0x100, 0x24C, 0x1FFF, 0xFFFF):
        at = {PLACE[0]: frozenset((x & 255,)), PLACE[0] + 1: frozenset((x >> 8,))}

        def places(ends):
            return {n * 16 + part // 16 for way in ends for n in routine.read(way, PLACE[0], True) for part in routine.read(way, PART, False)}

        for part in range(0, 256, 16):
            for high in range(256):
                way = Way({**at, PART: frozenset((part,)), SPEED_HIGH: frozenset((high,))}, MOVE)
                way.x = frozenset((0,))
                cases += 1
                if places(routine.ends(way)) != {(x * 16 + part // 16 + signed(high, 8)) % sixteenths}:
                    wrong.append(("move", x, part, high))
            for side in (1, 2, 3):
                way = Way({**at, PART: frozenset((part,))}, WALL)
                way.a = frozenset((side,))
                cases += 1
                if not places(routine.ends(way, WALL_END)) <= {((x + by) * 16 + part // 16) % sixteenths for by in (-1, 1)}:
                    wrong.append(("wall", x, part, side))
    return cases, wrong


def compare(console, seed, seconds, table):
    """Plays at random and gives the count of frames, and those that the routine does not explain."""
    chance, until, frames, odd = random.Random(seed), time.time() + seconds, 0, []
    while time.time() < until:
        seen, late = console.load(0), False
        for pad in presses(chance):
            place = int.from_bytes(seen[-2], "little") * 16 + seen[-1][0] // 16
            speed, meter = signed(int.from_bytes(seen[0], "little"), 16), seen[1][0]
            seen = console.step(pad)
            if seen[3][0] != LEVEL or seen[2][0] == DYING:
                break
            after, filled = signed(int.from_bytes(seen[0], "little"), 16), seen[1][0]
            late = late or filled >= FULL
            frames += 1
            known = FULL // 2 if filled < FULL else FULL - 1
            # A wall takes the whole units away before the routine or after it.
            ends = {s for begin in (speed, speed & 255) for s, m in table[begin, known, late]
                    if (m >= FULL) == (filled >= FULL)}
            given = all(each[0] in (WINGS if late and place == SLOPE else values)
                        for each, (place, values) in zip(seen[5:], GIVEN.items())) and (late or not seen[4][0])
            still = (speed, meter) == (after, filled)    # the game waits, or the routine was left out
            gone = int.from_bytes(seen[-2], "little") * 16 + seen[-1][0] // 16 - place
            moved = any(abs(gone - by) in (0, 16) for by in (speed >> 8, 0))
            if not moved or not given or not still and after not in ends and after not in {s & 255 for s in ends}:
                odd.append((speed / 256, meter, after / 256, filled, [each[0] for each in seen[4:]], gone))
    return frames, odd


def main():
    parser = argparse.ArgumentParser(description="Shows what the game can do to Mario's speed in a frame.")
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("--seconds", type=float, default=40)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--state", help="where to keep the state at the start of the hall")
    options = parser.parse_args()
    with ProcessPoolExecutor(options.workers) as pool:
        table, wrong = check(options.rom, pool)
    print(f"{len(table)} starts, {sum(map(len, table.values()))} different ends; {len(wrong)} break a rule")
    for each in wrong[:20]:
        print(each)
    cases, wrong_moves = check_moves(options.rom)
    print(f"{cases} cases of moving and of walls; {len(wrong_moves)} do something else")
    for each in wrong_moves[:20]:
        print(each)
    consoles, _ = consoles_at_hall(options)
    for console in consoles:
        console.watch(SPEED, METER, TRIGGER, MODE, FLIGHT, *GIVEN, PLACE, PART)
        console.save(0)
    with ThreadPoolExecutor(options.workers) as pool:
        parts = list(pool.map(lambda n: compare(consoles[n], options.seed * 1000 + n, options.seconds, table),
                              range(len(consoles))))
    odd = [each for part in parts for each in part[1]]
    print(f"{sum(part[0] for part in parts)} frames of random play; {len(odd)} are not as the code allows")
    for each in odd[:20]:
        print(each)
    for console in consoles:
        console.close()
    sys.exit(bool(wrong or wrong_moves or odd))


if __name__ == "__main__":
    main()
