"""Checks `snesbreaker search` against trying every input one by one.

usage: python3 -I tests/test_search.py BINARY [SMW_ROM]

The brute force here shares nothing with the search but the console: it writes a movie for every
input up to some length, plays each with `snesbreaker run`, from power-on where that is quick, and
looks at memory and at the savestate afterwards. It keeps no table and merges nothing. From that it
works out what the search should have said: the shortest input, and how many different states are
first met at each depth.

The game is a small program made below. With a ROM of Super Mario World (USA), which is not in this
repository, the same is done for Mario's first steps in a level.
"""
import collections
import concurrent.futures
import hashlib
import itertools
import os
import re
import subprocess
import sys
import tempfile
import unittest

PADS = {"-": 0, "b": 0x8000, "y": 0x4000, "start": 0x1000, "up": 0x0800, "down": 0x0400,
        "left": 0x0200, "right": 0x0100}
BINARY = MARIO = FOLDER = ""

# Every frame it moves a point on a grid: x at $10, which starts at 1, and y at $11. Standing on
# (2, 0) counts up $12.
GRID = bytes.fromhex(
    "78"          # sei
    "6411 6412"   # stz $11, stz $12
    "A901 8510"   # lda #1, sta $10
    "8D0042"      # sta $4200: read the controllers in every vertical blank
    # loop:
    "AD1242 10FB"       # wait for vertical blank,
    "AD1242 4A 90FA"    # for the reading to begin,
    "AD1242 4A B0FA"    # and for it to end
    "AD1942"            # lda $4219
    "4A 9002 E610"      # right: inc $10
    "4A 9002 C610"      # left: dec $10
    "4A 9002 E611"      # down: inc $11
    "4A 9002 C611"      # up: dec $11
    "A510 C902 D006 A511 D002 E612"
    "AD1242 30FB"       # wait for the end of vertical blank
    "4C0D80"            # jmp loop
)


def grid():
    rom = bytearray(0x8000)
    rom[:len(GRID)] = GRID
    rom[0x7FC0:0x7FD5] = b"SEARCH TEST          "
    rom[0x7FD5:0x7FDA] = bytes([0x20, 0, 5, 0, 1])
    rom[0x7FFC:0x7FFE] = (0x8000).to_bytes(2, "little")
    path = os.path.join(FOLDER, "grid.sfc")
    with open(path, "wb") as f:
        f.write(rom)
    return path


def pad(move):
    return sum(PADS[word] for word in move.split("+"))


def movie(name, pads):
    path = os.path.join(FOLDER, name)
    with open(path, "w") as f:
        f.write("snesbreaker movie 1\n" + "".join(f"{p:04X} 0000\n" for p in pads))
    return path


def search(rom, *words):
    run = subprocess.run([BINARY, "search", rom, *map(str, words)], capture_output=True, text=True, timeout=300)
    layers = [int(n) for n in re.findall(r"^depth \d+ states (\d+)", run.stdout, re.M)]
    return run.returncode, run.stdout, layers


def play(rom, start, opening, moves, places):
    """The bytes at `places`, and a digest of the savestate, after an input."""
    name = "-".join(str(pad(m)) for m in moves) or "none"
    path = movie(f"{name}.mov", opening + [pad(m) for m in moves])
    state = path + ".state"
    words = [BINARY, "run", rom, "--movie", path, "--frames", str(len(opening) + len(moves)), "--save-state", state]
    words += ["--load-state", start] if start else []
    words += [w for p in places for w in ("--peek", f"{p:X}")]
    run = subprocess.run(words, capture_output=True, text=True, timeout=60, check=True)
    with open(state, "rb") as f:
        digest = hashlib.sha256(f.read()).digest()
    os.remove(state)
    os.remove(path)
    return tuple(int(line.split("=")[1], 16) for line in run.stdout.split()), digest


class Brute:
    """What every input up to `depth` moves does. `wins` and `dies` judge the bytes at `places`."""

    def __init__(self, rom, start, opening, alphabet, places, wins, dies, depth):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            inputs = [i for n in range(depth + 1) for i in itertools.product(alphabet, repeat=n)]
            seen = dict(zip(inputs, pool.map(lambda i: play(rom, start, opening, i, places), inputs)))
        self.tried = len(inputs)
        self.winners = collections.defaultdict(set)
        first = {}
        alive = {()}
        for i in inputs:  # shorter ones first
            if i and i[:-1] not in alive:
                continue
            memory, digest = seen[i]
            if dies(memory):
                continue
            if wins(memory):
                self.winners[len(i)].add(i)
                continue
            alive.add(i)
            first.setdefault(digest, len(i))
        self.new = collections.Counter(first.values())


class Grid(unittest.TestCase):
    MOVES = ["-", "right", "left", "down", "up"]
    PLACES = [0x10, 0x11, 0x12]
    WORDS = ["--start-frames", 3, "--buttons", ",".join(MOVES), "--goal", "10==3", "--goal", "7E0011==0"]

    @classmethod
    def setUpClass(cls):
        cls.rom = grid()

    def brute(self, depth, dies):
        return Brute(self.rom, "", [0] * 3, self.MOVES, self.PLACES,
                     lambda m: m[0] == 3 and m[1] == 0, dies, depth)

    def compare(self, brute, words, shortest):
        out = os.path.join(FOLDER, "out.mov")
        code, text, layers = search(self.rom, *self.WORDS, *words, "--max-depth", 6, "--write-movie", out)
        self.assertEqual(code, 0, text)
        found = re.search(r"^found depth (\d+) moves (.*)$", text, re.M)
        path = tuple(found[2].split(","))
        self.assertEqual(int(found[1]), shortest)
        self.assertEqual(min(brute.winners), shortest)
        self.assertIn(path, brute.winners[shortest])
        # Layers before the last were searched to their ends.
        self.assertEqual(layers[:shortest - 1], [brute.new[d] for d in range(1, shortest)])
        with open(out) as f:
            self.assertEqual(f.read().split("\n")[1:-1], ["0000 0000"] * 3 + [f"{pad(m):04X} 0000" for m in path])

    def test_shortest(self):
        self.compare(self.brute(2, lambda m: False), [], 2)

    def test_detour(self):
        brute = self.brute(4, lambda m: m[2] != 0)
        self.compare(brute, ["--avoid", "12!=0"], 4)
        print(f"grid: {brute.tried} inputs tried one by one, new states {dict(brute.new)}")

    def test_none_within(self):
        code, text, layers = search(self.rom, *self.WORDS, "--avoid", "12!=0", "--max-depth", 3)
        brute = self.brute(3, lambda m: m[2] != 0)
        self.assertEqual((code, min(brute.winners, default=None)), (1, None))
        self.assertIn("none within depth 3\n", text)
        self.assertEqual(layers, [brute.new[d] for d in (1, 2, 3)])

    def test_none_of_any_length(self):
        # Standing still is to be avoided, and so is every step to the right.
        code, text, _ = search(self.rom, "--start-frames", 3, "--buttons", "-,right", "--goal", "10==9",
                               "--avoid", "10>=1", "--max-depth", 5)
        self.assertEqual((code, "none of any length\n" in text, "itself" in text), (1, True, True))
        code, text, _ = search(self.rom, "--start-frames", 3, "--buttons", "right,right+down", "--goal", "10==9",
                               "--avoid", "10.w>=2", "--max-depth", 5)
        self.assertEqual((code, "none of any length\n" in text, "itself" in text), (1, True, False))

    def test_start_wins(self):
        code, text, _ = search(self.rom, "--start-frames", 3, "--buttons", "-", "--goal", "10==1", "--max-depth", 5)
        self.assertEqual((code, "found depth 0" in text), (0, True))

    def test_limit(self):
        words = [*self.WORDS, "--avoid", "12!=0", "--max-depth", 6]
        code, text, layers = search(self.rom, *words, "--max-states", 30)
        self.assertEqual(code, 2)
        self.assertRegex(text, rf"(?m)^gave up at 30 states, none within depth {len(layers) - 1}$")

    def test_threads(self):
        """How many play must not show, wherever in a batch the search ends."""
        for more in ([], ["--avoid", "12!=0"], ["--max-states", 7], ["--beam", 5, "--score", "10"],
                     ["--beam", 5, "--score", "10", "--max-states", 9]):
            with self.subTest(more=more):
                words = [*self.WORDS, "--max-depth", 4, *more]
                one = search(self.rom, *words, "--threads", 1)
                self.assertGreater(len(one[2]), 0)
                for n in (2, 3, 7):
                    self.assertEqual(search(self.rom, *words, "--threads", n), one)

    def test_beam_claims_little(self):
        words = [*self.WORDS, "--max-depth", 9, "--beam", 2, "--score", "10"]
        code, text, _ = search(self.rom, *words)
        self.assertEqual((code, "(upper bound only)" in text, "shorter" in text), (0, True, False))
        code, text, _ = search(self.rom, *words, "--score-min", "--avoid", "10==0")
        self.assertEqual((code, "found" in text), (2, False))

    def test_bad_words(self):
        good = ["--start-frames", 3, "--buttons", "-", "--goal", "10==1", "--max-depth", 5]
        for bad in (["--goal", "10=1"], ["--goal", "10==100"], ["--goal", "20000==1"], ["--buttons", "jump"],
                    ["--beam", 3], ["--score", "10"], ["--score-min"], ["--max-depth", 0]):
            self.assertEqual(search(self.rom, *good, *bad)[0], 3, bad)


class Mario(unittest.TestCase):
    MOVES = os.environ.get("MARIO_MOVES", "-,right").split(",")

    def test_first_pixel(self):
        """The fewest frames in which Mario, standing, gets one pixel to the right."""
        if not MARIO:
            self.skipTest("no ROM given")
        # Taps of B lead from the title to a level; game mode $14 is play.
        taps = ([0] * 400 + ([0x8000] * 4 + [0] * 12) * 85)[:1760]
        start = os.path.join(FOLDER, "level.state")
        subprocess.run([BINARY, "run", MARIO, "--movie", movie("taps.mov", taps), "--frames", "1760",
                        "--save-state", start], check=True, timeout=60)
        (mode, x), _ = play(MARIO, start, [], [], [0x100, 0x94])
        self.assertEqual(mode, 0x14)
        code, text, layers = search(MARIO, "--load-state", start, "--buttons", ",".join(self.MOVES),
                                    "--goal", f"94=={x + 1:X}", "--max-depth", 6)
        self.assertEqual(code, 0, text)
        path = tuple(re.search(r"^found depth \d+ moves (.*)$", text, re.M)[1].split(","))
        # Every shorter input, and the one found.
        brute = Brute(MARIO, start, [], self.MOVES, [0x94], lambda m: m[0] == x + 1, lambda m: False,
                      len(path) - 1)
        self.assertFalse(brute.winners)
        self.assertEqual(play(MARIO, start, [], path, [0x94])[0], (x + 1,))
        self.assertEqual(layers[:-1], [brute.new[d] for d in range(1, len(path))])
        print(f"mario: {','.join(path)}; {brute.tried} shorter inputs tried one by one, "
              f"new states {dict(brute.new)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    BINARY = os.path.abspath(sys.argv[1])
    MARIO = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else ""
    with tempfile.TemporaryDirectory() as FOLDER:
        unittest.main(argv=sys.argv[:1], verbosity=2)
