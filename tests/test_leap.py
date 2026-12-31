#!/usr/bin/env python3
"""Checks that a console that leaps over waiting loops comes to the very states of one that does not.

    python3 -I tests/test_leap.py SNESBREAKER [ROM MOVIE [EVERY]]

`step` of `snesbreaker pipe` leaps (crates/snes/src/leap.rt), and `trace` runs every cycle. After each frame of
tests/timing/leap.s, in many forms, the hash of the whole state has to be the same. With a ROM and a movie it
compares every EVERY-th frame of that instead, 50 if not given.
"""
import itertools
import os
import subprocess
import sys
import tempfile

TIMING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing")
FRAMES = 6
PADS = "0000", "8000", "C120", "FFF0"


class Pipe:
    def __init__(self, binary, rom):
        self.process = subprocess.Popen([binary, "pipe", rom], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.answer("greeting")

    def ask(self, line):
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        return self.answer(line)

    def answer(self, line):
        answer = self.process.stdout.readline().split()
        if not answer or answer[0] != "ok":
            raise SystemExit(f"{line}: {' '.join(answer)}")
        return answer[1:]

    def close(self):
        self.process.stdin.close()
        self.process.stdout.read()
        self.process.wait()


def assembled(folder, defines):
    out = os.path.join(folder, "leap")
    words = [word for name, value in defines.items() for word in ("-D", f"{name}={value}")]
    subprocess.run(["ca65", *words, os.path.join(TIMING, "leap.s"), "-o", out + ".o"], check=True)
    subprocess.run(["ld65", "-C", os.path.join(TIMING, "rom.cfg"), out + ".o", "-o", out + ".sfc"], check=True)
    return out + ".sfc"


def forms():
    names = "LOOP", "HDMA", "ENABLE", "MASKED", "ACK", "SETINI"
    for loop, hdma, enable in itertools.product(range(7), (0, 1), (0x01, 0x80, 0x81, 0x91, 0xA1, 0xB1, 0x31)):
        yield dict(zip(names, (loop, hdma, enable, 0, 1, 0)))
    for loop, enable, masked, ack, setini in itertools.product((0, 1), (0x81, 0xB1), (0, 1), (0, 1), (0, 1, 5)):
        yield dict(zip(names, (loop, 1, enable, masked, ack, setini)))


def own_programs(binary):
    wrong = count = 0
    with tempfile.TemporaryDirectory() as folder:
        for defines in forms():
            rom, trace = assembled(folder, defines), os.path.join(folder, "trace")
            leaping, plain = Pipe(binary, rom), Pipe(binary, rom)
            for frame in range(FRAMES):
                pads = f"{PADS[frame % 4]} {PADS[frame // 2 % 4]}"
                leaping.ask(f"step {pads}")
                plain.ask(f"trace {pads} {trace}")
                if leaping.ask("hash") != plain.ask("hash"):
                    print("differs after frame", frame, defines)
                    wrong += 1
                    break
            leaping.close()
            plain.close()
            count += 1
    print(f"{count} programs, {wrong} of them wrong")
    return wrong == 0


def one_movie(binary, rom, movie, every):
    with open(movie) as file:
        pads = [line.split()[:2] for line in file.read().splitlines()[1:]]
    leaping, plain = Pipe(binary, rom), Pipe(binary, rom)
    with tempfile.TemporaryDirectory() as folder:
        for frame, pair in enumerate(pads):
            leaping.ask("step " + " ".join(pair))
            plain.ask("trace " + " ".join(pair) + " " + os.path.join(folder, "trace"))
            if (frame + 1) % every == 0 or frame + 1 == len(pads):
                if leaping.ask("hash") != plain.ask("hash"):
                    print("differs at or before frame", frame)
                    return False
    print(f"{len(pads)} frames alike")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 3:
        good = own_programs(sys.argv[1])
    else:
        good = one_movie(*sys.argv[1:4], int(sys.argv[4]) if len(sys.argv) > 4 else 50)
    sys.exit(0 if good else 1)
