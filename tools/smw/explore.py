"""Finds a way through a level of Super Mario World (USA) in which running right is not enough.

    python3 -I tools/smw/explore.py BINARY ROM MOVIE [--after MOVIE] [--seconds N] [--seed N]

It keeps one state for each place of the level that Mario has reached, a place being one block on the
ground, or four in the air. Again and again it goes back to one of them, sooner to those that were tried
less often, are further from where he came into the room (as long as that leads on), or seldom end in his death, and
presses buttons at random for a while. Rooms take turns, newer ones oftener, and a door back to a known room
leads to known places. This is the idea of Go-Explore (Ecoffet and others, 2019,
https://arxiv.org/abs/1901.10995). It begins with the search of play.py, which is better where he must be fast.
The movie it writes finishes the level, slowly: `play.py --along MOVIE` makes it faster.
"""
import argparse
import os
import random
import sys
import tempfile
import threading
import time
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, DOWN, LEFT, RIGHT, UP, Y, Console
from play import WATCHED, Mario, Stuck, after, choose_goal, finish, hold, menus, search, survives

STEP = 6          # frames between two looks at where he is
SOON = 10         # looks: who dies within this many was as good as dead
WORN = 8          # tries from one state
BEAM, HOLD, PATIENCE = 30, 8, 25    # for the rush at the start
SPAN = 20         # looks before going back to another state
PADS = [(RIGHT | Y, 6), (RIGHT | Y | B, 6), (LEFT | Y, 2), (LEFT | Y | B, 2), (0, 2), (B, 1), (RIGHT, 1),
        (DOWN, 0.3), (UP, 1.5), (RIGHT | Y | A, 0.5), (LEFT | Y | A, 0.3), (A, 0.3), (RIGHT | UP | B, 1),
        # A door opens only within a few pixels and when UP goes down, so these tap it on the way.
        ((RIGHT | UP, RIGHT), 1), ((LEFT | UP, LEFT), 1)]
ON_VINE = [(UP, 6), (LEFT, 1), (RIGHT, 1), (DOWN, 1), (LEFT | Y | B, 2), (RIGHT | Y | B, 2)]


class Place:
    def __init__(self, path, pads, far, ridden=0):
        """`far` is how far this is from where he came into the room, and `ridden` how many blocks a snake crawled."""
        self.path, self.pads, self.far, self.tries, self.deaths, self.ridden = path, pads, far, 0, 0, ridden

    def weight(self, furthest):
        """More for a place on the ground, tried less often, further on, and where he does not nearly always
        die soon, as he does when he is already falling into a pit."""
        alive = (1 + self.tries - self.deaths) / (1 + self.tries)
        return self.worth * (1 + self.tries) ** -1.2 * alive ** 2 * 0.5 ** (max(0, furthest - self.far) / 160)


def where(mario):
    """What makes two places differ. In front of a boss, where the boss is counts too, and how often he was hit,
    and so do moving walls, a raft, a snake of blocks, ghosts, a P switch that runs and the things that lie about: a springboard helps
    only where it is wanted. A key in his hands and being big open ways, so they count as another room."""
    room = mario.room, mario.switched, mario.items, mario.hits, mario.has_key, mario.power != 0
    # In the air a place is four blocks. There are many such places, and fewer tries from them lead on.
    size = 32 if mario.in_air and not mario.climbs else 16
    return room, mario.at // size, mario.y // size, size, mario.boss(), mario.walls, mario.lying, mario.raft, mario.snake, mario.ghost


class Explorer:
    def __init__(self, consoles, folder, seconds, seed, door=None, aim=None):
        self.consoles, self.folder, self.seed = consoles, folder, seed
        self.began = time.time()
        self.until = self.began + seconds
        self.lock = threading.Lock()
        self.places = {}
        self.rooms = {}      # for each room, in the order found, how often it was picked
        self.doors = {}      # where he first came into each room
        self.reached = {}    # how far from there he came, and when
        self.names = 0
        self.aim = aim       # x and y of a place to come near to in the first room, if someone gave one
        self.door = door     # where he came into the first room, if that was not here
        self.dropped = deque()    # states not needed any more, but another thread may be about to load one
        self.found = None

    def pick(self, dice):
        """A place to go on from."""
        odds = [2 ** i / (1 + tries / 50) for i, tries in enumerate(self.rooms.values())]
        room = dice.choices(list(self.rooms), odds)[0]
        self.rooms[room] += 1
        places = [place for key, place in self.places.items() if key[0] == room]
        # Where 40 tries led to nothing better, he is stuck, and that no longer counts as the furthest.
        furthest = max([0] + [p.far for p in places if p.tries < 40 and p.deaths * 2 <= p.tries + 1])
        # The way out may be near the way in. So the longer it is since he came further in this room, the
        # more picks do not care how far a place is, up to a quarter of them.
        _, since = self.reached[room]
        if dice.random() < min(0.25, (time.time() - since) / 240):
            furthest = 0
        weights = [p.weight(furthest) for p in places]
        place = dice.choices(places, weights)[0]
        place.tries += 1
        return place

    def place(self, room, path, pads, mario, ridden=0):
        """A new place, and what it says of its room. A snake goes back and forth, so a block
        of its way counts for more than he can lose by going back with it."""
        self.rooms.setdefault(room, 0)
        x, y = self.doors.setdefault(mario.room, (mario.at, mario.y))
        far = max(abs(mario.at - x), abs(mario.y - y)) + 48 * ridden
        if self.aim and mario.room == next(iter(self.doors)):
            far = max(0, 4000 - abs(mario.at - self.aim[0]) - 2 * abs(mario.y - self.aim[1]))
        # If it went on without him, he is lost, however safe it is there.
        behind = ridden > 0 and mario.snake and not mario.rides
        if behind:
            far = 0
        if far > self.reached.get(room, (-16, 0))[0] + 15:
            self.reached[room] = far, time.time()
        place = Place(path, pads, far, ridden)
        place.worth = 0.1 if behind else 3 if mario.climbs or not mario.in_air else 1
        return place

    def note(self, console, mario, pads, ridden=0):
        """Keeps the state if the place is new, or if he came there sooner, or if many tries from the
        one kept led nowhere. """
        key = where(mario)
        with self.lock:
            old = self.places.get(key)
            if old and len(old.pads) <= len(pads) and (old.tries < WORN or old.tries % WORN):
                return
            self.names += 1
            path = os.path.join(self.folder, str(self.names))
        console.save_file(path)
        with self.lock:
            place = self.place(key[0], path, pads, mario, ridden)
            if old:
                # A shorter way there gives it new worth. Another state for a worn place does not.
                share = 2 if len(pads) < len(old.pads) else 1
                place.tries, place.deaths = old.tries // share, old.deaths // share
            replaced = self.places.get(key)    # another thread may have been here since
            self.places[key] = place
            if replaced:
                self.dropped.append(replaced.path)
                if len(self.dropped) > 100:
                    os.remove(self.dropped.popleft())

    def work(self, number):
        console, dice = self.consoles[number], random.Random(self.seed * 1000 + number)
        while not self.found and time.time() < self.until:
            with self.lock:
                place = self.pick(dice)
                path, pads, tries = place.path, place.pads, place.tries
            mario, ridden = Mario(console.load_file(path)), place.ridden
            # The first things to try on a new piece of ground are whether there is a door, or a pipe to go down.
            pad, left = ({1: UP, 2: DOWN}.get(tries, 0), 1) if tries <= 2 and not mario.in_air else (0, 0)
            # And where walls move, it can be worth it to stand and wait.
            if not left and mario.walls and not mario.in_air and dice.random() < 0.2:
                left = SPAN
            for look in range(SPAN):
                if left == 0:
                    choices, odds = zip(*(ON_VINE if mario.climbs else PADS))
                    pad, left = dice.choices(choices, odds)[0], dice.choice((1, 1, 2, 3, 5, 8))
                left -= 1
                before = mario
                mario, played = hold(console, list(pad) * (STEP // 2) if isinstance(pad, tuple) else [pad] * STEP)
                pads = pads + played
                if mario.ended and not mario.lost() and survives(console, mario):
                    self.found = pads
                if mario.lost() and look < SOON:
                    place.deaths += 1
                if mario.lost() or mario.ended:
                    break
                if mario.room != before.room:
                    ridden = 0
                elif mario.rides and before.snake and mario.snake != before.snake:
                    ridden += 1
                self.note(console, mario, pads, ridden)

    def rush(self):
        """Runs right, and then left, with the search of play.py for as long as that leads on. It is good where he
        must be fast, such as on ground that sinks, and bad at walls, so its ways give places to explore from.
        Returns the pads if they already end the level."""
        console = self.consoles[0]
        start = os.path.join(self.folder, "rush")
        console.save_file(start)
        for toward in (1, -1):
            console.load_file(start)
            with tempfile.TemporaryDirectory() as folder:
                try:
                    return search(self.consoles, BEAM, HOLD, folder, None, PATIENCE, toward)
                except Stuck as stuck:
                    way = stuck.pads
            console.load_file(start)
            for first in range(0, len(way), STEP):
                mario = Mario(console.play(way[first:first + STEP]))
                if mario.lost() or mario.ended:
                    break
                if not mario.between():
                    self.note(console, mario, way[:first + STEP])
        return None

    def run(self):
        """Returns the pads that end the level, or None."""
        console = self.consoles[0]
        start = os.path.join(self.folder, "0")
        console.save_file(start)
        mario = Mario(console.step(0, 0))
        if self.door:
            self.doors[mario.room] = self.door
        self.places[where(mario)] = self.place(where(mario)[0], start, [], mario)
        console.load_file(start)
        self.found = self.rush()
        self.until += time.time() - self.began
        threads = [threading.Thread(target=self.work, args=(n,)) for n in range(len(self.consoles))]
        for thread in threads:
            thread.start()
        began = time.time()
        while any(thread.is_alive() for thread in threads):
            time.sleep(0.5)
            if time.time() - began > 15:
                began = time.time()
                with self.lock:
                    print(f"{len(self.places)} places; how far he came in each room:",
                          *(far for far, _ in self.reached.values()), flush=True)
        return self.found

    def lives(self, place):
        """Whether he can live on from here: in two of eight tries at random he does for five seconds. Ground can
        look safe and sink into lava."""
        console, dice, lived = self.consoles[0], random.Random(self.seed), 0
        for _ in range(8):
            mario = Mario(console.load_file(place.path))
            for _ in range(300 // (3 * STEP)):
                pad = dice.choices(*zip(*(ON_VINE if mario.climbs else PADS)))[0]
                mario, _ = hold(console, list(pad) * (3 * STEP // 2) if isinstance(pad, tuple) else [pad] * 3 * STEP)
                if mario.lost():
                    break
            lived += not mario.lost()
            if lived == 2:
                return True
        return False

    def furthest(self):
        """The way to the furthest place on the ground of the room that was found last, from which he can live on.
        If that room has none, this looks in the room before it."""
        for room in reversed(self.doors):
            likely = [p for key, p in self.places.items() if key[0][0] == room
                      and p.worth > 1 and p.deaths * 2 <= p.tries]
            # Where 40 tries led to nothing better may be a dead end, so those come last.
            for worn in (False, True):
                nearer = float("inf")
                for place in sorted((p for p in likely if (p.tries >= 40) == worn), key=lambda p: -p.far):
                    if place.far < nearer:
                        if self.lives(place):
                            return place.pads
                        nearer = place.far - 8    # those right beside it would most likely fail too
        return []


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", help="a movie to go on from, ending on the map or in a level")
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--aim", type=int, nargs=2, metavar=("X", "Y"),
                        help="in the room where it begins, a place nearer to this one counts as further on")
    options = choose_goal(parser)
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    for each in consoles:
        each.watch(*WATCHED)
    marks = after(consoles[0], options.after, options.level) if options.after else menus(consoles[0])
    print(marks, flush=True)
    # A state in a slot, unlike one in a file, knows the way there, which `movie` needs.
    consoles[0].save(1)
    with tempfile.TemporaryDirectory() as folder:
        explorer = Explorer(consoles, folder, options.seconds, options.seed, marks.get("door"), options.aim)
        pads = explorer.run()
        way = [] if pads else explorer.furthest()
    if pads is None:
        consoles[0].load(1)
        for pad in way:
            consoles[0].step(pad)
        consoles[0].movie(options.movie)
        raise SystemExit("no way was found; the movie ends at the furthest place, and --after can go on from it")
    print(f"the goal is {len(pads)} frames into the level", flush=True)
    consoles[0].load(1)
    finish(consoles[0], pads, options.movie)
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
