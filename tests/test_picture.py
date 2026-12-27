"""Checks the picture against a second renderer, written after the documentation.

usage: SNESBREAKER=path/to/snesbreaker python3 -m unittest tests/test_picture.py
       SNESBREAKER=... SCENES=200 python3 tests/test_picture.py TestScenes   more random scenes

tests/picture/scene.s shows a scene: memories, registers, and changes of registers between lines by
HDMA. The same scene is drawn by tests/picture/reference.py, which was written from the documents
that it names, not from the emulator. Every pixel of the frame must agree. tests/picture/ports.s
checks what a program can read back. Both need ca65 and ld65 (https://cc65.github.io) and Pillow.
"""
import concurrent.futures
import os
import random
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.join(HERE, "picture")
sys.path.insert(0, SOURCES)
import reference  # noqa: E402
from reference import Scene  # noqa: E402

BINARY = os.path.abspath(os.environ.get("SNESBREAKER", os.path.join(HERE, "..", "build", "snesbreaker")))
FRAMES = 12


def assemble(folder, name):
    base = os.path.join(folder, name)
    subprocess.run(["ca65", os.path.join(SOURCES, name + ".s"), "-I", SOURCES,
                    "--bin-include-dir", folder, "-o", base + ".o"], check=True, cwd=folder)
    subprocess.run(["ld65", "-C", os.path.join(SOURCES, "scene.cfg"), base + ".o", "-o", base + ".sfc"],
                   check=True, cwd=folder)
    return base + ".sfc"


# --- A scene as register writes ---------------------------------------------------------------

def port(scene, name):
    """The register for a name of `Scene.set`, and whether it takes two writes."""
    if isinstance(name, int):
        return name, False
    kind, which = name
    if kind == "m7":
        return dict(a=0x211B, b=0x211C, c=0x211D, d=0x211E, x=0x211F, y=0x2120, h=0x210D, v=0x210E)[which], True
    return 0x210D + 2 * which + (kind == "vofs"), True


def data(value, twice):
    return bytes([value & 255, value >> 8 & 255]) if twice else bytes([value])


def writes(scene):
    out = []
    late = (0x2100, 0x2102, 0x2103)
    skip = set(range(0x210D, 0x2115)) | set(range(0x2115, 0x2123)) - {0x211A} | {0x2104, 0x2132}
    for at, value in scene.regs.items():
        if at not in skip and at not in late:
            out.append((at, value))
    names = [("hofs", i) for i in range(4)] + [("vofs", i) for i in range(4)]
    if scene.regs[0x2105] & 7 == 7:
        names = names[1:4] + names[5:]
        names += [("m7", k) for k in "abcdxyhv"]
    for name in names:
        value = scene.m7[name[1]] if name[0] == "m7" else getattr(scene, name[0])[name[1]]
        out += [(port(scene, name)[0], b) for b in data(value, True)]
    out += [(0x2132, 0x20 << i | level) for i, level in enumerate(scene.fixed)]
    out += [(at, scene.regs[at]) for at in late[1:]]
    return b"".join(bytes([at & 255, value]) for at, value in out) + b"\xFF"


def hdma(scene):
    """The channels' registers and their tables. A transfer at the end of line n changes n + 1."""
    names = []
    for line in sorted(scene.changes):
        names += [n for n in scene.changes[line] if n not in names]
    assert len(names) <= 8
    channels, tables = bytearray(128), bytearray()
    for i, name in enumerate(names):
        at, twice = port(scene, name)
        start = scene.regs[name] if isinstance(name, int) else (
            scene.m7[name[1]] if name[0] == "m7" else getattr(scene, name[0])[name[1]])
        steps = [(0, start)]
        for line in sorted(scene.changes):
            if name in scene.changes[line]:
                if line == 1:
                    steps = []
                steps.append((line - 1, scene.changes[line][name]))
        where = 0x8000 + len(tables)
        for (line, value), (end, _) in zip(steps, steps[1:] + [(224, 0)]):
            while line < end:
                count = min(end - line, 127)
                tables += bytes([count]) + data(value, twice)
                line += count
        tables += b"\0"
        channels[i * 16:i * 16 + 5] = bytes([2 if twice else 0, at & 255, where & 255, where >> 8, 3])
    return bytes(channels), bytes(tables), (1 << len(names)) - 1


def words(values):
    return b"".join(v.to_bytes(2, "little") for v in values)


def show(scene, folder):
    """Runs the scene, and returns two pictures: of a frame and of the next, the other field."""
    channels, tables, enable = hdma(scene)
    files = dict(vram=words(scene.vram), cgram=words(scene.cgram), oam=bytes(scene.oam),
                 writes=writes(scene), channels=channels, tables=tables.ljust(0x4000, b"\0"),
                 enable=bytes([enable]), display=bytes([scene.regs[0x2100]]))
    for name, content in files.items():
        with open(os.path.join(folder, name + ".bin"), "wb") as file:
            file.write(content)
    rom = assemble(folder, "scene")
    out = os.path.join(folder, "out")
    subprocess.run([BINARY, "run", rom, "--frames", str(FRAMES + 1), "--png", out,
                    "--shot", str(FRAMES), "--shot", str(FRAMES + 1)], check=True, timeout=60)
    pictures = []
    for n in (FRAMES, FRAMES + 1):
        with Image.open(f"{out}.{n}.png") as shot:
            pictures.append(shot.convert("RGB").tobytes())
    return pictures


def brightness(scene):
    """The display register on each line."""
    now, out = scene.regs[0x2100], {}
    for y in range(1, 225):
        now = scene.changes.get(y, {}).get(0x2100, now)
        out[y] = now & 15
    return out


def level(value, light):
    """fullsnes, 2100h: N is N + 1 sixteenths."""
    return value * 65535 // 31 * (light + 1) // 16 >> 8


def compare(scene, folder=None, lines=range(1, 225)):
    """None if the emulator and the reference agree in every pixel, or the first difference."""
    with tempfile.TemporaryDirectory() as made:
        shots = show(scene, folder or made)
    light = brightness(scene)
    fields = [None, None]
    split = scene.regs[0x2133] & 3
    drawn = [reference.render(scene, field, lines)[0] for field in ((0, 1) if split else (0,))]
    if not split:
        drawn *= 2
    trouble = []
    for turn in ((0, 1), (1, 0)):
        wrong = []
        for shot, field in zip(shots, turn):
            for y in lines:
                row = shot[(y - 1) * 1536:y * 1536]
                want = bytes(level(v, light[y]) for dot in drawn[field][y] if dot for v in dot)
                have = b"".join(row[i * 3:i * 3 + 3] for i, dot in enumerate(drawn[field][y]) if dot)
                if want != have:
                    dots = [i for i, dot in enumerate(drawn[field][y])
                            if dot and bytes(level(v, light[y]) for v in dot) != row[i * 3:i * 3 + 3]]
                    wrong.append((field, y, dots))
        if not wrong:
            return None
        trouble.append(wrong)
    wrong = min(trouble, key=lambda w: sum(len(d) for _, _, d in w))
    field, y, dots = wrong[0]
    return (f"{sum(len(d) for _, _, d in wrong)} dots on {len(wrong)} lines differ; first field {field}, "
            f"line {y}, dots {dots[:8]}")


# --- Scenes -----------------------------------------------------------------------------------

def noise(scene, rng):
    """Fills the memories: a third of the tiles' rows empty, so that there is much to see through."""
    for at in range(0x8000):
        scene.vram[at] = rng.getrandbits(16)
    for row in range(0, 0x8000, 8):
        if rng.random() < 0.35:
            scene.vram[row:row + 8] = [0] * 8
        elif rng.random() < 0.3:
            mask = rng.choice([0x0F0F, 0xFF00, 0x00FF, 0xF0F0])
            scene.vram[row:row + 8] = [w & mask for w in scene.vram[row:row + 8]]
    scene.cgram = [rng.getrandbits(15) for _ in range(256)]
    scene.oam = [rng.getrandbits(8) for _ in range(544)]


def random_scene(seed, mode, changing):
    rng = random.Random(seed)
    s = Scene()
    noise(s, rng)
    r = s.regs
    r[0x2101] = rng.getrandbits(8)
    r[0x2102], r[0x2103] = rng.getrandbits(8), rng.choice([0, 0x80])
    r[0x2105] = mode | rng.getrandbits(5) << 3
    if rng.random() < 0.4:
        r[0x2106] = rng.getrandbits(8)
    for at in (0x2107, 0x2108, 0x2109, 0x210A, 0x210B, 0x210C):
        r[at] = rng.getrandbits(8)
    r[0x211A] = rng.getrandbits(2) | rng.getrandbits(2) << 6
    for at in range(0x2123, 0x212C):
        r[at] = rng.getrandbits(8)
    r[0x212C], r[0x212D] = rng.getrandbits(5), rng.getrandbits(5)
    r[0x212C] |= 1 << rng.randrange(5)
    r[0x212E], r[0x212F] = rng.getrandbits(5), rng.getrandbits(5)
    r[0x2130] = rng.getrandbits(8) & rng.choice([0xF3, 0x03, 0x33])
    r[0x2131] = rng.getrandbits(8)
    s.fixed = tuple(rng.randrange(32) for _ in range(3))
    r[0x2133] = rng.choice([0, 0, 0, 1, 2, 3, 8]) | (0x40 if mode == 7 and rng.random() < 0.6 else 0)
    s.hofs = [rng.getrandbits(10) for _ in range(4)]
    s.vofs = [rng.getrandbits(10) for _ in range(4)]
    for key in "abcd":
        s.m7[key] = rng.randrange(-700, 700) & 0xFFFF
    for key in "xyhv":
        s.m7[key] = rng.getrandbits(13)
    if changing:
        names = [0x2101, 0x2105, 0x2107, 0x210B, 0x2126, 0x2127, 0x2128, 0x212C, 0x212D, 0x2130, 0x2131,
                 0x2123, 0x2100]
        if mode != 7:
            names += [("hofs", 1), ("vofs", 0), ("vofs", 2)]
        else:
            names += [("m7", k) for k in "abcdxy"]
        for name in rng.sample(names, 5):
            for line in rng.sample(range(1, 225), rng.choice([1, 3, 20])):
                value = rng.getrandbits(8)
                if name == 0x2105:
                    value = value & 0xF8 | mode
                elif name == 0x2100:
                    value = rng.randrange(1, 16)    # sources disagree on how dark 0 is
                elif not isinstance(name, int):
                    value = rng.getrandbits(10)
                s.changes.setdefault(line, {})[name] = value
    return s


def random_case(case):
    seed, mode, changing = case
    return case, compare(random_scene(seed, mode, changing))


class TestScenes(unittest.TestCase):
    """Whole frames of random registers over random memories, two for each mode at least."""

    def test_random(self):
        count = max(int(os.environ.get("SCENES", "16")), 1)
        cases = [(1000 + i, i % 8, i % 16 >= 8) for i in range(count)]
        with concurrent.futures.ProcessPoolExecutor(min(2, os.cpu_count() or 1)) as pool:
            for case, trouble in pool.map(random_case, cases):
                with self.subTest(seed=case[0], mode=case[1], changing=case[2]):
                    self.assertIsNone(trouble)

    def test_sprite_sizes(self):
        """All eight choices, with and without interlace, turned over and across the top edge."""
        for choice in range(8):
            for interlace in (0, 2):
                with self.subTest(choice=choice, interlace=interlace):
                    s = plain(choice)
                    s.regs[0x2101] = choice << 5 | 0x08
                    s.regs[0x2133] = interlace
                    for n in range(16):
                        put_sprite(s, n, n % 4 * 70 - 20, [240, 40, 110, 180][n // 4], 37 * n,
                                   0xC0 & n * 0x45 | n & 1 | (n & 7) << 1, n & 1)
                    self.check(s, range(1, 225, 3))

    def test_sprite_limits(self):
        """33 sprites, 35 tiles, and those at -256 that only count. The last found are kept."""
        for name, count, large, hidden in (("33 sprites", 33, 0, 0), ("35 tiles", 18, 1, 0),
                                           ("32 at -256", 40, 0, 32), ("tiles at -256", 12, 1, 6)):
            for first in (0, 0x80):
                with self.subTest(name=name, first=first):
                    s = plain(5)
                    s.regs[0x2101] = 0xA0 if name == "tiles at -256" else 0x00
                    s.regs[0x2102], s.regs[0x2103] = 20, first
                    for n in range(count):
                        away = n < hidden if hidden == 32 else n >= hidden and hidden
                        put_sprite(s, (n + 3) % 128, -256 if away else n * 7, 60, n * 2, (n & 7) << 1, large)
                    self.check(s, range(55, 130))

    def test_offset_per_tile(self):
        """Modes 2, 4 and 6 with background 3's tiles of either size."""
        for mode in (2, 4, 6):
            for big in (0, 0x40):
                with self.subTest(mode=mode, big=big):
                    s = plain(mode * 16 + big)
                    s.regs.update({0x2105: mode | big, 0x2107: 0x40, 0x2108: 0x44, 0x2109: 0x4B,
                                   0x212C: 3, 0x212D: 3})
                    s.hofs, s.vofs = [5, 250, 0x1FD, 0], [9, 77, 0x0F9, 0]
                    s.changes = {80: {("vofs", 2): 0x1F8}, 160: {("vofs", 2): 8, ("hofs", 0): 3}}
                    self.check(s, range(1, 225, 5))

    def test_mode_7(self):
        """Both backgrounds, every way past the edge, flips, mosaic by either switch, direct colour."""
        for over in range(4):
            for mosaic in range(4):
                with self.subTest(over=over, mosaic=mosaic):
                    s = plain(over)
                    s.regs.update({0x2105: 7, 0x2133: 0x40, 0x211A: over << 6 | mosaic,
                                   0x2106: 0x60 | mosaic, 0x212C: 3, 0x2130: over & 1})
                    s.m7.update(a=0x0512, b=-0x230 & 0xFFFF, c=0x01F3, d=0x0480, x=0x1FF0, y=700,
                                h=0x0C00 + 77 * mosaic, v=0x1C05)
                    self.check(s, range(1, 225, 7))

    def test_mosaic_from_line_to_line(self):
        """A new size waits for the end of the row of blocks. (Switching the mosaic on in the middle
        of a picture is left out: the documents differ on it.)"""
        for mode, interlace in ((1, 0), (5, 0), (5, 1)):
            with self.subTest(mode=mode, interlace=interlace):
                s = plain(3)
                s.regs.update({0x2105: mode, 0x2106: 0x43, 0x212C: 3, 0x212D: 3, 0x2133: interlace,
                               0x2107: 0x40, 0x2108: 0x44})
                s.changes = {8: {0x2106: 0xF3}, 40: {0x2106: 0x13}, 100: {0x2106: 0x72}, 101: {0x2106: 0x03}}
                self.check(s, range(1, 225))

    def check(self, scene, lines):
        self.assertIsNone(compare(scene, lines=lines))


def plain(seed):
    """Random memories, sprites out of sight, only sprites shown, no windows and no math."""
    s = Scene()
    noise(s, random.Random(seed))
    s.oam = [0, 240, 0, 0] * 128 + [0] * 32
    s.regs[0x212C] = 16
    return s


def put_sprite(scene, n, x, y, tile, flags, large):
    scene.oam[4 * n:4 * n + 4] = [x & 255, y & 255, tile & 255, flags & 255]
    at, shift = 512 + n // 4, n % 4 * 2
    scene.oam[at] = scene.oam[at] & ~(3 << shift) | ((x >> 8 & 1) | large << 1) << shift


# What ports.s keeps, in order. Sources: https://snes.nesdev.org/wiki/PPU_registers unless named.
PORTS = [
    ("OAM takes words", [0x12, 0x34, 0, 0]),
    ("OAM's second table takes bytes and repeats", [0x9A]),
    ("$2104 reads as PPU1's bus", [0x9A]),
    ("CGRAM takes words of 15 bits, and bit 7 is PPU2's bus", [0x78, 0x56, 0, 0, 0x80, 0x81]),
    ("the VRAM latch lags by one word", [0x11, 0x11, 0x11, 0x11, 0x22, 0x22]),
    ("bit 15 of the VRAM address", [0x22]),
    ("the low byte steps", [0x11, 0x11, 0x11]),
    ("steps of 32 and 128", [0x55, 0x66]),
    ("the VRAM address turned", [0x77, 0x88, 0x99]),
    ("the product: -32767 * 127", [0x7F, 0x80, 0xC0]),
    ("the product: -32767 * -1", [0xFF, 0x7F, 0x00]),
    ("$213E: version, and bit 4 from PPU1's bus", [0x11, 0x01]),
    ("the line counter: low, high with PPU2's bus, low", [60, 60, 60]),
    ("$213F: latched, then not", [0x43, 0x03]),
    # https://problemkaputt.de/fullsnes.htm, 213Eh
    ("no flags the line before the sprites", [0x01]),
    ("range as they are looked at", [0x41]),
    ("time on the next line", [0xC1]),
    ("flags last through vertical blank", [0xC1]),
    ("flags end with it", [0x01]),
    ("the OAM address is loaded again", [0x00]),
    ("but not in forced blank", [0xF0]),
    ("nor are the flags cleared", [0xD1]),
    ("VRAM is closed while the picture is drawn", [0x11]),
    ("$2137 reads as the CPU's bus", [0x21]),
]


class TestPorts(unittest.TestCase):
    def test_ports(self):
        want = [byte for _, values in PORTS for byte in values]
        with tempfile.TemporaryDirectory() as folder:
            rom = assemble(folder, "ports")
            asked = [word for i in range(len(want)) for word in ("--peek", f"{0x100 + i:X}")]
            run = subprocess.run([BINARY, "run", rom, "--frames", "30", *asked, "--peek", "FFF"],
                                 check=True, capture_output=True, text=True, timeout=60)
        have = [int(line.split("=")[1], 16) for line in run.stdout.split()]
        self.assertEqual(have.pop(), 1, "the program did not come to its end")
        for name, values in PORTS:
            with self.subTest(name):
                self.assertEqual([f"{b:02X}" for b in have[:len(values)]], [f"{b:02X}" for b in values])
            del have[:len(values)]


if __name__ == "__main__":
    unittest.main()
