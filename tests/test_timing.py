#!/usr/bin/env python3
"""Runs our own small programs and checks where in the frame things happen.

    SNESBREAKER=path/to/snesbreaker python3 tests/test_timing.py

The programs are in tests/timing and need ca65 and ld65. What is expected comes from the documents
that docs/timing.md lists, never from what the model did. Most checks read the trace, which has the
beam's place in master clocks at every opcode fetch; a few read what the program itself found.
"""
import functools
import os
import re
import subprocess
import tempfile
import unittest

BINARY = os.environ.get("SNESBREAKER", "build/snesbreaker")
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing")
ROW = re.compile(r"00:(\w+) a=(\w+) x=(\w+) y=(\w+) .* p=(\w+) e=\d v=(\d+) h=(\d+)")
NOP, WAI, LDA = 0xEA, 0xCB, 0xAD


class Row:
    """One instruction, as it is about to be fetched. `t` counts clocks from line 0 of frame 0."""

    def __init__(self, found, rom):
        self.pc, self.a, self.x, self.y, self.p = (int(n, 16) for n in found[:5])
        self.v, self.h = int(found[5]), int(found[6])
        code = rom[self.pc - 0x8000:self.pc - 0x7FFD]
        self.op, self.at = code[0], code[1] | code[2] << 8


class Beam:
    """Lines and their lengths, from https://snes.nesdev.org/wiki/Timing."""

    def __init__(self, pal=False, interlace=False):
        self.pal, self.interlace = pal, interlace
        self.starts = [(0, 0, 0)]

    def length(self, field, v):
        if not self.pal and not self.interlace and field and v == 240:
            return 1360
        return 1368 if self.pal and self.interlace and field and v == 311 else 1364

    def lines(self, field):
        return (312 if self.pal else 262) + (1 if self.interlace and not field else 0)

    def line(self, n):
        """Line n since power on: its first clock, its field and its number."""
        while len(self.starts) <= n:
            t, field, v = self.starts[-1]
            t += self.length(field, v)
            self.starts.append((t, field, v + 1) if v + 1 < self.lines(field) else (t, 1 - field, 0))
        return self.starts[n]

    def place(self, t):
        n = max(0, t // 1364 - 2)
        while self.line(n + 1)[0] <= t:
            n += 1
        start, field, v = self.line(n)
        return n, field, v, t - start


@functools.lru_cache(None)
def assembled(name, defines=()):
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, name)
        words = [w for d in defines for w in ("-D", d)]
        subprocess.run(["ca65", *words, os.path.join(HERE, name + ".s"), "-o", out + ".o"], check=True)
        subprocess.run(["ld65", "-C", os.path.join(HERE, "rom.cfg"), out + ".o", "-o", out], check=True)
        with open(out, "rb") as file:
            return file.read()


def run(name, frames, defines=(), trace=0, peeks=0, pads=(0, 0), region="ntsc", resets=()):
    """Runs a program. Returns its trace, and the first `peeks` bytes of WRAM. `pads` may name four,
    and None for the third or fourth where the port has no multitap."""
    rom = assembled(name, defines)
    with tempfile.TemporaryDirectory() as folder:
        path, movie = os.path.join(folder, "rom.sfc"), os.path.join(folder, "movie")
        with open(path, "wb") as file:
            file.write(rom)
        with open(movie, "w") as file:
            file.write("snesbreaker movie 1\n")
            for i in range(frames):
                held = " ".join("----" if pad is None else f"{pad:04X}" for pad in pads)
                file.write(f"{held}{' reset' if i in resets else ''}\n")
        words = [w for i in range(peeks) for w in ("--peek", f"{i:X}")]
        text = subprocess.run([BINARY, "run", path, "--frames", str(frames), "--trace", str(trace),
                               "--region", region, "--movie", movie, *words],
                              capture_output=True, text=True, check=True, timeout=120).stdout
    rows = [Row(found, rom) for found in ROW.findall(text)]
    # An opcode fetch that a pause holds up is in the trace once more after each step of the pause.
    rows = [a for a, b in zip(rows, rows[1:]) if a.pc != b.pc or a.p != b.p]
    return rows, bytes(int(n, 16) for n in re.findall(r"^\w{5}=(\w\w)$", text, re.M))


def number(rows, beam):
    """Gives every row its clock since line 0 of frame 0. No instruction here lasts two frames."""
    n, last = 0, -1
    for row in rows:
        while beam.line(n)[2] != row.v or beam.line(n)[0] + row.h <= last:
            n += 1
        row.t = last = beam.line(n)[0] + row.h
    return rows


def pause(start, cost, following):
    """What DMA takes from the CPU: up to the 8-clock grid, never 0; the work; and up to a multiple
    of the CPU's next cycle, again never 0. https://wiki.superfamicom.org/timing"""
    spent = 8 - start % 8 + cost
    return spent + following - spent % following


class Beams(unittest.TestCase):
    def lengths(self, region, setini, frames):
        beam = Beam(region == "pal", setini == 1)
        rows, _ = run("idle", frames, (f"SETINI={setini}",), 30000 * frames, region=region)
        found, seen, field = {}, 0, 0
        for a, b in zip(rows, rows[1:]):
            if b.v != a.v and a.op == NOP:
                found[(field, a.v)] = a.h + 14 - b.h
                seen += 1
            if b.v < a.v:
                self.assertEqual(a.v + 1, beam.lines(field), "lines in a frame")
                field = 1 - field
        self.assertGreater(seen, 250 * frames - 200)
        for (field, v), length in found.items():
            self.assertEqual(length, beam.length(field, v), f"field {field} line {v}")
        return found

    def test_short_line(self):
        found = self.lengths("ntsc", 0, 4)
        self.assertEqual((found[(1, 240)], found[(0, 240)]), (1360, 1364))

    def test_interlace(self):
        self.assertIn((0, 262), self.lengths("ntsc", 1, 4))

    def test_pal(self):
        self.lengths("pal", 0, 3)

    def test_long_line(self):
        self.assertEqual(self.lengths("pal", 1, 4)[(1, 311)], 1368)

    def test_refresh(self):
        """40 clocks: at 538 on the first line, then as many eights later as come nearest to 536."""
        rows, _ = run("idle", 3, ("SETINI=0",), 80000)
        beam = Beam()
        number(rows, beam)
        places, at = {}, 538
        n = 0
        while n < 3 * 262:
            places[n] = at
            at += 8 * round((beam.line(n)[0] + 1364 + 536 - (beam.line(n)[0] + at)) / 8)
            n += 1
            at -= beam.line(n)[0] - beam.line(n - 1)[0]
        self.assertEqual(set(places.values()), {534, 538})
        seen = set()
        others = {534: 0, 538: 0}
        for a, b in zip(rows, rows[1:]):
            if a.op != NOP or b.t - a.t == 14:
                continue
            self.assertEqual(b.t - a.t, 54)
            n = beam.place(a.t)[0]
            seen.add(n)
            self.assertTrue(a.h < places[n] <= a.h + 14, f"line {n}: {a.h}, not {places[n]}")
            for at in others:
                others[at] += not a.h < at <= a.h + 14
        self.assertGreater(len(seen), 700)
        # A fixed place does not fit.
        self.assertTrue(all(others.values()))

    def test_latches(self):
        """$4201 latches a dot later than $2137; dots 323 and 327 are six clocks long."""
        rows, _ = run("latch", 1, trace=3000)
        beam = Beam()
        number(rows, beam)

        def dot(h):
            return h // 4 if h < 1294 else (h - 2) // 4 if h < 1312 else (h - 4) // 4

        ports = {(LDA, 0x2137): 26, (0x9C, 0x4201): 30}
        seen, when = 0, None
        for a, b in zip(rows, rows[1:]):
            if (a.op, a.at) in ports:
                when = a.t + ports[(a.op, a.at)] if b.t - a.t == 30 else None
            elif a.op == NOP and when is not None:
                self.assertEqual(a.a & 0x1FF, dot(beam.place(when)[3]), f"at {beam.place(when)}")
                seen += 1
        self.assertGreater(seen, 60)


class Interrupts(unittest.TestCase):
    TABLE = [(0x10, 0, 0), (0x10, 1, 0), (0x10, 50, 0), (0x10, 153, 0), (0x10, 322, 0),
             (0x10, 337, 0), (0x10, 338, 0), (0x10, 339, 0), (0x20, 77, 90), (0x30, 0, 95),
             (0x30, 200, 97), (0x30, 339, 99)]

    @staticmethod
    def hits(beam, mode, across, down, last):
        """The timer's hits: 14 + 4H clocks after a line's start, or for H = 0, and for V alone,
        1374 after the start of the line before. https://wiki.superfamicom.org/timing"""
        found, zero = [], not mode & 0x10 or across == 0
        for n in range(1, last):
            start, _, v = beam.line(n)
            if not mode & 0x20 or v == down:
                found.append(beam.line(n - 1)[0] + 1374 if zero else start + 14 + 4 * across)
        return found

    def test_timer_and_wai(self):
        """WAI ends 12 clocks after the flag, counted from the end of the cycle that saw it."""
        rows, _ = run("wait", 16, trace=9000)
        beam = Beam()
        number(rows, beam)
        waits, taken, kept = {}, [], None
        for a, b in zip(rows, rows[1:]):
            if a.op != WAI:
                continue
            masked = a.p & 4
            row = self.TABLE[a.y // 5] if masked else (0x10, 100, 0)
            late = [b.t - t for t in self.hits(beam, *row, beam.place(b.t)[0] + 1) if a.t + 8 < t <= b.t]
            if masked and late:
                waits.setdefault(a.y // 5, []).extend(late)
            elif late:
                self.assertNotEqual(b.pc, a.pc + 1)
                taken += late
        self.assertEqual(sorted(waits), list(range(len(self.TABLE))))
        every = sum(waits.values(), [])
        self.assertEqual((min(every), max(every)), (12, 16), waits)
        # The interrupt's own cycles: the opcode's fetch again, 6, four pushes, two of the vector.
        # The first is the program's 8 clocks and not an internal cycle's 6.
        self.assertGreater(len(taken), 2)
        for late in taken:
            self.assertIn(late - 62, (12, 14, 16))

    def test_dead_dots(self):
        _, ram = run("dead", 30, peeks=8)
        self.assertEqual(ram[7], 1, "the program did not end")
        self.assertEqual(ram[:6], bytes([0x80, 0, 0, 0x80, 0x80, 0]))
        self.assertEqual(ram[6], 2, "dot 153 of line 240, in four frames")

    def test_flags(self):
        rows, _ = run("flags", 8, trace=60000)
        beam = Beam()
        number(rows, beam)
        reads = {0x4210: [], 0x4211: [], 0x4212: []}
        for a, b in zip(rows, rows[1:]):
            if a.op == LDA and a.at in reads:
                # The byte is taken 4 clocks before the end. A pause blurs that.
                reads[a.at].append((b.t - 4, b.t - a.t == 30, b.a & 0xFF))
        self.timer_flag(beam, reads[0x4211])
        blank_edges = set()
        for t, sharp, value in reads[0x4212]:
            _, _, v, h = beam.place(t)
            if sharp:
                side = 0x40 if h < 4 or h >= 1096 else 0
                self.assertEqual(value, 2 | side | (0x80 if v >= 225 else 0), f"line {v} at {h}")
                if v in (0, 225) and h < 40:
                    blank_edges.add(v)
        self.assertEqual(blank_edges, {0, 225})
        ups = 0
        for (before, _, _), (t, _, value) in zip(reads[0x4210], reads[0x4210][1:]):
            n, _, v, _ = beam.place(t)
            set_at = beam.line(n - v + 225)[0] + 2
            self.assertEqual(value, 0xC2 if before < set_at <= t else 0x42)
            ups += value == 0xC2
        self.assertGreater(ups, 2)

    def timer_flag(self, beam, reads):
        """A read in the first four clocks sees the flag and does not clear it. fullsnes, 4211h"""
        hits = set(self.hits(beam, 0x10, 100, 0, 600))
        up, held, seen = None, 0, 0
        last = reads[0][0]
        for t, sharp, value in reads[1:]:
            fresh = [h for h in range(last + 1, t + 1) if h in hits]
            now = bool(up or fresh)
            if up is not None:
                self.assertEqual(value, 0xC2 if now else 0x42, beam.place(t))
                seen += now
            up = bool(fresh) and t - fresh[-1] < 4
            held += up
            last = t
        self.assertGreater(seen, 40)
        self.assertGreater(held, 0)

    def test_nmi_and_masks(self):
        rows, ram = run("nmi", 14, trace=60000, peeks=5)
        self.assertEqual(ram[0], 1, "turned on while the flag is up")
        self.assertEqual(ram[1], 0, "turned on after the flag was read")
        self.assertEqual(ram[2], 0, "the flag falls on line 0")
        self.assertEqual(ram[3], 1, "NMI came and went during a DMA")
        self.assertEqual(ram[4], 1, "one instruction runs after CLI")


class Dma(unittest.TestCase):
    def test_cost(self):
        rows, _ = run("dma", 1, trace=600)
        number(rows, Beam())
        seen = {}
        for before, a, b in zip(rows, rows[1:], rows[2:]):
            if (before.op, before.at) != (0x8D, 0x420B):
                continue
            # The CPU gets one more cycle after the write, the fetch of the next opcode.
            start, following = a.t + 8, 6 if a.op == NOP else 8
            took = b.t - start - following
            channels = 2 if before.a & 0xFF == 3 else 1
            due = pause(start, 8 + 32 * channels, following)
            # WRAM's refreshing may fall into the DMA, or into the cycles around it.
            self.assertIn(took, (due, due + 40, pause(start, 48 + 32 * channels, following)))
            if took == due:
                seen[(following, channels, start % 8)] = took
        # The example in anomie's document: 48 clocks from three places, 54 from the fourth.
        self.assertEqual([seen[(6, 1, n)] for n in (0, 2, 4, 6)], [54, 48, 48, 48])
        self.assertEqual([seen[(8, 1, n)] for n in (0, 2, 4, 6)], [56, 48, 48, 48])

    def hdma(self, kind):
        """The clocks that each line's HDMA took, less its alignment, by line; and the registers."""
        rows, _ = run("hdma", 3, (f"KIND={kind}",), trace=30000)
        beam = Beam()
        number(rows, beam)
        first = next(row.t for row in rows if row.y == 25 and row.op == NOP)
        found, visited = {}, set()
        for a, b in zip(rows, rows[1:]):
            if a.op != NOP or a.t < first:
                continue
            n, _, v, _ = beam.place(a.t)
            line = beam.line(n)[0]
            for name, ask in (("init", 20), ("run", 1104)):
                ask += line
                if name == "init" and v != 0 or not a.t < ask <= a.t + 14:
                    continue
                start, following = (a.t + 8, 6) if ask <= a.t + 8 else (a.t + 14, 8)
                key = name if name == "init" else v
                took = b.t - a.t - 14
                fits = [c for c in range(0, 400, 8) if pause(start, 8 + c, following) == took]
                visited.add(key)
                if took:
                    found.setdefault(key, set()).update(fits)
        ends = [b.x for a, b in zip(rows, rows[1:]) if a.op == 0xAE and a.at in (0x4335, 0x4338)]
        return found, visited, ends

    def fits(self, kind, costs, idle=None):
        found, visited, ends = self.hdma(kind)
        self.assertGreater(len(visited), 25)
        for key in visited:
            cost = costs.get(key, idle if key == "init" or key < 225 else None)
            if cost is None:
                self.assertNotIn(key, found, f"line {key} should be free")
            else:
                self.assertIn(cost, found.get(key, ()), f"line {key}")
        for key in costs:
            self.assertIn(key, visited)
        return ends

    def test_hdma_direct(self):
        """8 a channel and 8 a byte; nothing once the table has ended."""
        self.fits(0, {"init": 8, 0: 24, 1: 8, 2: 8, 3: 24, 4: 24})

    def test_hdma_indirect(self):
        """16 more for an address, but 8 if the table ends on the last channel, which then has 0 as
        its low byte. https://wiki.superfamicom.org/dma-and-hdma"""
        ends = self.fits(1, {"init": 24, 0: 40, 1: 24, 2: 48})
        end = b"\x00\x5A\xA5"
        self.assertEqual(ends, [0x5A00, 0x8002 + assembled("hdma", ("KIND=1",)).index(end)])
        ends = self.fits(2, {"init": 32, 0: 56, 1: 32, 2: 64}, 8)
        self.assertEqual(ends, [0xA55A, 0x8003 + assembled("hdma", ("KIND=2",)).index(end)])

    def test_clash(self):
        """HDMA ends a DMA on its own channel and only holds up one on another."""
        _, ram = run("clash", 4, peeks=4)
        left = ram[0] | ram[1] << 8
        self.assertTrue(0 < left < 0x800, hex(left))
        self.assertEqual(ram[2:4], b"\0\0")


class Registers(unittest.TestCase):
    def test_pads(self):
        """The reading begins on a grid of 256 clocks, on dot 74.5 in the first frame, and takes
        4224 clocks. https://wiki.superfamicom.org/timing"""
        rows, ram = run("pads", 9, trace=120000, peeks=1, pads=(0x8351, 0x1230))
        beam = Beam()
        number(rows, beam)
        reads = [(b.t - 4, b.a & 0xFF) for a, b in zip(rows, rows[1:]) if (a.op, a.at) == (LDA, 0x4212)]
        # LSR moves the bit away, but the trace shows A before that.
        edges = [(t0, t1, on) for (t0, was), (t1, on) in zip(reads, reads[1:]) if (was ^ on) & 1]
        origin = beam.line(225)[0] + 298
        self.assertEqual(len(edges), 12)
        for i, (t0, t1, _) in enumerate(edges):
            frame, begins = i // 2, i % 2 == 0
            line = beam.line(262 * frame + 225)[0]
            start = next(t for t in range(line + 130, line + 386) if (t - origin) % 256 == 0)
            due = start if begins else start + 4224
            self.assertTrue(t0 < due <= t1, f"frame {frame}: {t0 - line} {due - line} {t1 - line}")
        joys = [b.x for a, b in zip(rows, rows[1:]) if a.op == 0xAE]
        self.assertEqual(joys, [0x8351, 0x1230, 0, 0] * 6)
        self.assertEqual(ram[0], 0x41)

    def test_multitaps(self):
        """A second controller answers on a port's second data line, which is 1 while the strobe is
        up; without a multitap that line reads 0."""
        words = (0x8351, 0x1230, 0xA5C7, 0x0FF1)
        for taps in ((True, True), (True, False), (False, True), (False, False)):
            pads = words[:2] + tuple(w if tap else None for w, tap in zip(words[2:], taps))
            _, ram = run("taps", 2, peeks=0x32, pads=pads if any(taps) else words[:2])
            for port in 0, 1:
                self.assertEqual(ram[port] >> 1 & 1, taps[port])
                read = ram[2 + 20 * port:][:20]
                for line, word in (0, words[port]), (1, words[2 + port] if taps[port] else None):
                    sent = [word >> (15 - i) & 1 for i in range(16)] + [1] * 4 if word is not None else [0] * 20
                    self.assertEqual([byte >> line & 1 for byte in read], sent, (taps, port, line))
            joys = [ram[i] | ram[i + 1] << 8 for i in range(0x2A, 0x32, 2)]
            self.assertEqual(joys, [*words[:2], *(w if tap else 0 for w, tap in zip(words[2:], taps))])

    def test_math(self):
        _, ram = run("math", 1, peeks=10)
        words = [ram[i] | ram[i + 1] << 8 for i in range(0, 10, 2)]
        self.assertEqual(words[:3], [0xC7 * 0xB3, 0xFEDC // 0x3B, 0xFEDC % 0x3B])
        self.assertEqual(words[3:], [0xFFFF, 0xFEDC])

    def test_open_bus(self):
        _, ram = run("open", 1, peeks=18)
        self.assertEqual(ram[:12].hex(), bytes(
            [0x40, 0x42, 0x42, 0x42, ram[4], 0x40, 0x5C, 0x43, 0xFF, 0x50, ram[10], 0x21]).hex())
        self.assertEqual(ram[4] & 0x3F, 0x02)
        self.assertEqual(ram[12], 0x77, "WRAM on both ends")
        self.assertNotEqual(ram[13], 0x33, "a register through the A bus")
        self.assertEqual((ram[14], ram[15]), (0, 0))

    def test_reset(self):
        places = []
        for frame in (3, 4):
            rows, ram = run("reset", 8, trace=100000, peeks=3, resets=(frame,))
            self.assertEqual(ram[:3], bytes([0xA5, 0x3C, 0x78]))
            starts = [(row.v, row.h) for row in rows if row.pc == rows[0].pc]
            self.assertEqual(len(starts), 2)
            places.append(starts[1])
            self.assertEqual(starts[0], starts[1])
        self.assertEqual(places[0], places[1])


if __name__ == "__main__":
    unittest.main()
