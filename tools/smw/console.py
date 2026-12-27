"""A console driven through `snesbreaker pipe`. docs/pipe.md has the protocol.

The buttons are bits of a pad's word, as $4218 shows them.
"""
import subprocess

B, Y, SELECT, START = 0x8000, 0x4000, 0x2000, 0x1000
UP, DOWN, LEFT, RIGHT = 0x0800, 0x0400, 0x0200, 0x0100
A, X, L, R = 0x0080, 0x0040, 0x0020, 0x0010


class Refused(Exception):
    pass


class Console:
    def __init__(self, binary, rom, *options):
        self.process = subprocess.Popen([binary, "pipe", rom, *options],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.frames = 0
        self.watched = []
        if self._answer() != ["snesbreaker-pipe", "1"]:
            raise Refused("this is not version 1 of the pipe")

    def _answer(self):
        words = self.process.stdout.readline().decode().split()
        if not words or words[0] != "ok":
            raise Refused(" ".join(words) or "the console went away")
        return words[1:]

    def ask(self, text):
        self.process.stdin.write(text.encode() + b"\n")
        self.process.stdin.flush()
        return self._answer()

    def _moved(self, words):
        """The count of frames, and the watched places' bytes."""
        self.frames = int(words[0])
        self.watched = [bytes.fromhex(word) for word in words[1:]]
        return self.watched

    def step(self, pad=0, count=1, second=0):
        return self._moved(self.ask(f"step {pad:04X} {second:04X} {count}"))

    def play(self, pads):
        """One frame for each word of the first controller."""
        return self._moved(self.ask("play " + " ".join(f"{p:04X}" for p in pads)))

    def watch(self, *places):
        """Each place is an address in WRAM, or an address and a count of bytes."""
        return self._moved(self.ask("watch " + self._places(places)))

    def peek(self, *places):
        return [bytes.fromhex(word) for word in self.ask("peek " + self._places(places))]

    @staticmethod
    def _places(places):
        pairs = [p if isinstance(p, tuple) else (p, 1) for p in places]
        return " ".join(f"{at:05X}:{count}" for at, count in pairs)

    def save(self, slot):
        self.ask(f"save {slot}")

    def load(self, slot):
        return self._moved(self.ask(f"load {slot}"))

    def drop(self, slot):
        self.ask(f"drop {slot}")

    def movie(self, path):
        self.ask(f"movie {path}")

    def save_file(self, path):
        self.ask(f"save-file {path}")

    def load_file(self, path):
        return self._moved(self.ask(f"load-file {path}"))

    def hash(self):
        return self.ask("hash")[0]

    def picture(self, path, pad=0):
        """Steps one frame with this pad, drawn, and writes it as a PNG."""
        self.ask("picture on")
        watched = self.step(pad)
        self.ask("picture off")
        self.ask(f"png {path}")
        return watched

    def close(self):
        self.ask("quit")
        self.process.wait()
