"""Checks the RAM addresses of docs/smw.md on our model of the console.

    python3 -I tools/smw/addresses.py BINARY ROM MOVIE

MOVIE is what play.py wrote. Each line printed is one experiment: what was seen, and `ok` or `BAD`.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, L, LEFT, R, RIGHT, SELECT, START, UP, Console, X, Y
from play import menus

BAD = []


def check(name, seen, good):
    print(f"{'ok ' if good else 'BAD'} {name}: {seen}", flush=True)
    if not good:
        BAD.append(name)


def signed(byte):
    return byte - 256 if byte > 127 else byte


class Game:
    def __init__(self, console):
        self.console = console

    def byte(self, at):
        return self.console.peek(at)[0][0]

    def word(self, at):
        return int.from_bytes(self.console.peek((at, 2))[0], "little")

    def record(self, places, pad, count):
        """The bytes at these places after each of so many frames."""
        self.console.watch(*places)
        return [[w[0] for w in self.console.step(pad)] for _ in range(count)]


def standing(g):
    c = g.console
    c.load(1)
    c.step(0, 30)
    rows = g.record([0x13, 0x14, 0xF30], 0, 90)
    steps = {tuple((b[i] - a[i]) & 255 for i in (0, 1)) for a, b in zip(rows, rows[1:])}
    check("$13 and $14 add one each frame in a level", steps, steps == {(1, 1)})
    zero = [i for i, row in enumerate(rows) if row[2] == 0]
    check("$0F30 frames from one zero to the next", zero, len(zero) > 1 and zero[1] - zero[0] == 41)

    def clock():
        a, b, d = c.peek((0xF31, 3))[0]
        return a * 100 + b * 10 + d
    before = clock()
    c.step(0, 41)
    check("$0F31-33 is the clock", (before, clock()), clock() == before - 1)
    c.step(B | Y | SELECT | UP | RIGHT | A | L)
    now, new, low, low_new = c.peek(0x15, 0x16, 0x17, 0x18)
    seen = [now.hex(), new.hex(), low.hex(), low_new.hex()]
    check("$15-18 are the buttons", seen, seen == ["e9", "e9", "a0", "a0"])
    c.step(B | Y | SELECT | UP | RIGHT | A | L)
    seen = [x.hex() for x in c.peek(0x15, 0x16)]
    check("$16 has a button only when it goes down", seen, seen == ["e9", "00"])
    c.step()
    c.step(A | X)
    both = c.peek(0x15)[0].hex()
    check("A counts as B and X as Y in $15", both, both == "c0")


def moving(g):
    c = g.console
    c.load(1)
    c.step(0, 30)
    check("$94, $96 at the level's start", (g.word(0x94), g.word(0x96)), g.word(0x94) == 16)
    check("$72 is 0 and $13EF is not on the ground", (g.byte(0x72), g.byte(0x13EF)),
          g.byte(0x72) == 0 and g.byte(0x13EF) != 0)
    c.watch((0x94, 4), (0xD1, 4))
    rows = [c.step(RIGHT | Y) for _ in range(30)]
    late = all(a[0] == b[1] for a, b in zip(rows, rows[1:]))
    check("$D1-D4 have what $94-97 had one frame before", rows[-1][0].hex(), late)
    check("$7B is speed to the right", signed(g.byte(0x7B)), signed(g.byte(0x7B)) > 0)
    x = g.word(0x94)
    c.step(LEFT | Y, 40)
    check("$7B is negative to the left", signed(g.byte(0x7B)), signed(g.byte(0x7B)) < 0)
    c.load(1)
    c.step(0, 30)
    y = g.word(0x96)
    c.step(B, 6)
    seen = (g.byte(0x72), signed(g.byte(0x7D)), y - g.word(0x96))
    check("a jump: $72, $7D and the way up", seen, seen[0] == 0x0B and seen[1] < 0 < seen[2])
    c.step(0, 18)
    seen = (g.byte(0x72), signed(g.byte(0x7D)))
    check("the fall after it", seen, seen[0] == 0x24 and seen[1] > 0)


def pausing(g):
    c = g.console
    c.load(1)
    c.step(0, 30)
    c.step(START, 2)
    c.step(0, 10)
    rows = g.record([0x13, 0x14, 0x13D4], 0, 5)
    check("START sets $13D4; $13 and $14 then", rows, rows[0][2] == 1)


def dying(g):
    c = g.console
    c.load(1)
    c.step(0, 30)
    lives = g.byte(0xDBE)
    c.watch(0x71, 0x9D)
    while c.step(RIGHT)[0][0] != 9:
        if c.frames > 4000:
            check("$71 becomes 9", "never", False)
            return
    check("$71 is 9 as he dies, and $9D stops the rest", [w.hex() for w in c.watched],
          c.watched[1][0] != 0)
    rows = g.record([0x13, 0x14], 0, 20)
    check("$13 goes on and $14 stands still then", (rows[0], rows[-1]),
          rows[0][0] != rows[-1][0] and rows[0][1] == rows[-1][1])
    c.watch(0x100)
    while c.step()[0][0] != 0x0E:
        if c.frames > 6000:
            break
    check("$0DBE, lives less one, after it", (lives, g.byte(0xDBE)), g.byte(0xDBE) == lives - 1)
    flag = c.peek(0x1EA2 + 0x2A)[0][0]
    check("$1ECC stays without its high bit", hex(flag), flag & 0x80 == 0)


def finishing(g, pads):
    """Plays the movie, noting when things change."""
    c = g.console
    c.load(1)
    places = [0x100, 0x7B, 0x13E4, 0x1493, 0xDBF, 0x1ECC, 0x1F2E]
    c.watch(*places, (0x94, 2), (0x1A, 2))
    marks, top, last = {}, (0, 0), None
    behind = True
    for pad in pads[c.frames:]:
        seen = c.step(pad)
        now = [w[0] for w in seen[:7]]
        if last and now[0] != last[0]:
            marks[f"mode {now[0]:02X}"] = c.frames
        if last and now[3] and not last[3]:
            marks["$1493 set to %02X" % now[3]] = c.frames
        if last and last[3] and not now[3]:
            marks["$1493 back at 0"] = c.frames
        for i, name in ((5, "$1ECC"), (6, "$1F2E")):
            if last and now[i] != last[i]:
                marks[f"{name} {last[i]:02X} to {now[i]:02X}"] = c.frames
        if now[0] == 0x14 and not now[3]:
            top = max(top, (signed(now[1]), now[2]))
            x, camera = (int.from_bytes(w, "little") for w in seen[7:])
            behind = behind and 0 <= x - camera < 256
        last = now
    check("the course of the level", marks, last[6] == 1 and last[5] & 0x80 != 0)
    check("the highest $7B, and $13E4 then", top, top[1] == 0x70)
    check("$1A is the camera: Mario is always inside the 256 dots after it", behind, behind)
    check("$0DBF, coins", last[4], last[4] > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    options = parser.parse_args()
    g = Game(Console(options.binary, options.rom))
    print(menus(g.console))
    g.console.save(1)
    check("$13BF is the level's number", hex(g.byte(0x13BF)), g.byte(0x13BF) == 0x2A)
    standing(g)
    moving(g)
    pausing(g)
    dying(g)
    with open(options.movie) as file:
        lines = file.read().split("\n")[1:]
    finishing(g, [int(line.split()[0], 16) for line in lines if line])
    g.console.close()
    sys.exit(1 if BAD else 0)


if __name__ == "__main__":
    main()
