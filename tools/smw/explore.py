"""Finds a way through a level of Super Mario World (USA) in which running right is not enough.

    python3 -I tools/smw/explore.py BINARY ROM MOVIE [--after MOVIE] [--seconds N] [--seed N]

It keeps one state for each place of the level that Mario has reached, a place being one block, on the
ground or in the air. Again and again it goes back to one of them, sooner to those that were tried
less often, are further right, or seldom end in his death, and presses buttons at random for a while. This is the idea
of Go-Explore (Ecoffet and others, 2019, https://arxiv.org/abs/1901.10995). The movie it writes
finishes the level, slowly: `play.py --along MOVIE` makes it faster.
"""
import argparse
import os
import random
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, DOWN, LEFT, RIGHT, UP, Y, Console
from play import WATCHED, Mario, after, finish, hold, menus, survives

STEP = 6          # frames between two looks at where he is
SOON = 10         # looks: who dies within this many was as good as dead
WORN = 8          # tries from one state
SPAN = 20         # looks before going back to another state
PADS = [(RIGHT | Y, 6), (RIGHT | Y | B, 6), (LEFT | Y, 2), (LEFT | Y | B, 2), (0, 2), (B, 1), (RIGHT, 1),
        (DOWN, 0.3), (UP, 1.5), (RIGHT | Y | A, 0.5), (RIGHT | UP | B, 1)]


class Place:
    def __init__(self, path, pads, x):
        self.path, self.pads, self.x, self.tries, self.deaths = path, pads, x, 0, 0

    def weight(self, furthest):
        """More for a place tried less often, further on, and where he does not nearly always die soon,
        as he does when he is already falling into a pit."""
        alive = (1 + self.tries - self.deaths) / (1 + self.tries)
        return (1 + self.tries) ** -1.2 * alive ** 2 * 0.5 ** (max(0, furthest - self.x) / 160)


class Explorer:
    def __init__(self, consoles, folder, seconds, seed):
        self.consoles, self.folder, self.seed = consoles, folder, seed
        self.until = time.time() + seconds
        self.lock = threading.Lock()
        self.places = {}
        self.names = 0
        self.found = None

    def pick(self, dice):
        """A place to go on from."""
        places = list(self.places.values())
        # Where 40 tries led to nothing better, he is stuck, and that no longer counts as the furthest.
        furthest = max([0] + [p.x for p in places if p.tries < 40 and p.deaths * 2 <= p.tries + 1])
        weights = [p.weight(furthest) for p in places]
        place = dice.choices(places, weights)[0]
        place.tries += 1
        return place

    def note(self, console, mario, pads):
        """Keeps the state if the place is new, or if he came there sooner, or if many tries from the
        one kept led nowhere. In front of a boss, places differ by where the boss is as well."""
        key = mario.x // 16, mario.y // 16, bool(mario.in_air), mario.boss()
        with self.lock:
            old = self.places.get(key)
            if old and len(old.pads) <= len(pads) and (old.tries < WORN or old.tries % WORN):
                return
            self.names += 1
            path = os.path.join(self.folder, str(self.names))
        console.save_file(path)
        with self.lock:
            place = Place(path, pads, mario.x)
            if old:
                # A shorter way there gives it new worth. Another state for a worn place does not.
                share = 2 if len(pads) < len(old.pads) else 1
                place.tries, place.deaths = old.tries // share, old.deaths // share
            self.places[key] = place

    def work(self, number):
        console, dice = self.consoles[number], random.Random(self.seed * 1000 + number)
        choices, odds = zip(*PADS)
        while not self.found and time.time() < self.until:
            with self.lock:
                place = self.pick(dice)
                path, pads = place.path, place.pads
            mario = Mario(console.load_file(path))
            pad, left = 0, 0
            for look in range(SPAN):
                if left == 0:
                    pad, left = dice.choices(choices, odds)[0], dice.choice((1, 1, 2, 3, 5, 8))
                left -= 1
                mario, played = hold(console, [pad] * STEP)
                pads = pads + played
                if mario.ended and not mario.lost() and survives(console, mario):
                    self.found = pads
                if mario.lost() and look < SOON:
                    place.deaths += 1
                if mario.lost() or mario.ended:
                    break
                self.note(console, mario, pads)

    def run(self):
        """Returns the pads that end the level, or None."""
        console = self.consoles[0]
        start = os.path.join(self.folder, "0")
        console.save_file(start)
        mario = Mario(console.step(0, 0))
        self.places[(mario.x // 16, mario.y // 16, False, None)] = Place(start, [], mario.x)
        threads = [threading.Thread(target=self.work, args=(n,)) for n in range(len(self.consoles))]
        for thread in threads:
            thread.start()
        began = time.time()
        while any(thread.is_alive() for thread in threads):
            time.sleep(0.5)
            if time.time() - began > 15:
                began = time.time()
                with self.lock:
                    print(f"{len(self.places)} places, the furthest at x {max(p.x for p in self.places.values()):#x}",
                          flush=True)
        return self.found


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", help="a movie to go on from")
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    options = parser.parse_args()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    for each in consoles:
        each.watch(*WATCHED)
    print(after(consoles[0], options.after) if options.after else menus(consoles[0]), flush=True)
    # A state in a slot, unlike one in a file, knows the way there, which `movie` needs.
    consoles[0].save(1)
    with tempfile.TemporaryDirectory() as folder:
        pads = Explorer(consoles, folder, options.seconds, options.seed).run()
    if pads is None:
        raise SystemExit("no way was found")
    print(f"the goal is {len(pads)} frames into the level", flush=True)
    consoles[0].load(1)
    finish(consoles[0], pads, options.movie)
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
