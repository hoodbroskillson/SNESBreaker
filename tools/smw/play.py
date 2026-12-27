"""Plays Super Mario World (USA) from power on to the end of Yoshi's Island 2, by search.

    python3 -I tools/smw/play.py BINARY ROM MOVIE [--beam N] [--pictures FOLDER]

It writes a movie of button presses, for `snesbreaker run ROM --movie MOVIE`. The search is a beam
search: from each state kept, every choice is held for some frames, and of the states that come of
it the ones furthest to the right and fastest are kept. It is quick, and says nothing about the best time.
docs/smw.md has the addresses.
"""
import argparse
import os
import queue
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import B, RIGHT, Y, Console

MODE, TRIGGER, X_SPEED, Y_SPEED, PLACE = 0x100, 0x71, 0x7B, 0x7D, (0x94, 4)
IN_AIR, POWER, END_TIMER, MAP_STATE, METER = 0x72, 0x19, 0x1493, 0x13D9, 0x13E4
STANDING, WALKING = 3, 4
OVERWORLD, LEVEL = 0x0E, 0x14
WATCHED = (MODE, TRIGGER, X_SPEED, Y_SPEED, PLACE, IN_AIR, POWER, END_TIMER, METER)
DYING = 9

LAYERS = 1200


class Mario:
    """What the watched bytes say."""

    def __init__(self, seen):
        self.mode, self.trigger = seen[0][0], seen[1][0]
        self.x_speed = int.from_bytes(seen[2], "little", signed=True)
        self.y_speed = int.from_bytes(seen[3], "little", signed=True)
        self.x = int.from_bytes(seen[4][:2], "little", signed=True)
        self.y = int.from_bytes(seen[4][2:], "little", signed=True)
        self.in_air, self.power, self.ended, self.meter = (seen[i][0] for i in (5, 6, 7, 8))

    def lost(self):
        return self.mode != LEVEL or self.trigger == DYING

    def score(self):
        """How far he is, and a guess at what his speed and a full run meter are worth later."""
        return self.x + 2 * self.x_speed + self.meter // 4

    def cell(self):
        """States in one cell are nearly alike, so only one of them is kept."""
        return (self.x // 4, self.y // 16, self.x_speed // 4, self.y_speed // 24, self.power,
                self.meter // 32, bool(self.in_air))


def menus(console):
    """From power on to the first frame of Yoshi's Island 2. The first level is only a message."""
    marks = {}
    console.watch(*WATCHED)

    def tap(mode, name):
        seen = Mario(console.step())
        while seen.mode != mode:
            if console.frames > 6000:
                raise SystemExit("the menus did not lead to the level")
            seen = Mario(console.step(B if console.frames % 8 < 2 else 0))
        marks[name] = console.frames

    def until(state, pad):
        while console.peek(MAP_STATE)[0][0] != state:
            if console.frames > 6000:
                raise SystemExit("Mario did not walk on the map")
            console.step(pad)

    tap(LEVEL, "message")
    tap(OVERWORLD, "overworld")
    # He stands, walks while right is held, and stands on the next level's place.
    until(STANDING, 0)
    until(WALKING, RIGHT)
    until(STANDING, 0)
    tap(LEVEL, "level")
    return marks


def choices(mario, last, hold):
    """The pads to hold for each choice from here."""
    run, jump = RIGHT | Y, RIGHT | Y | B
    if mario.in_air:
        return [[run] * hold, [jump] * hold, [Y] * hold]
    # B only counts when it goes down, so it is let go for a frame if it was held.
    first = run if last & B else jump
    late = hold // 2
    return [[run] * hold, [first] + [jump] * (hold - 1), [first] + [jump] * 2 + [run] * (hold - 3),
            [run] * late + [jump] * (hold - late), [0] * hold]


class Kept:
    """A state in a file, so that any console can go on from it."""

    def __init__(self, path, mario, pads):
        self.path, self.mario, self.pads = path, mario, pads


def expand(free, state, pads, path):
    """One choice from one state. Returns the state it leads to, unless he is lost."""
    console = free.get()
    try:
        console.load_file(state.path)
        mario = Mario(console.play(pads))
        if mario.lost():
            return None
        console.save_file(path)
        return Kept(path, mario, state.pads + pads)
    finally:
        free.put(console)


def search(consoles, beam, hold, folder):
    """Returns the pads that end the level, from the first console as it stands."""
    start = os.path.join(folder, "start")
    consoles[0].save_file(start)
    here = [Kept(start, Mario(consoles[0].step(0, 0)), [])]
    free = queue.SimpleQueue()
    for console in consoles:
        free.put(console)
    with ThreadPoolExecutor(len(consoles)) as pool:
        for layer in range(LAYERS):
            jobs = [(state, pads) for state in here
                    for pads in choices(state.mario, state.pads[-1] if state.pads else 0, hold)]
            tasks = [pool.submit(expand, free, state, pads, os.path.join(folder, f"{layer}-{i}"))
                     for i, (state, pads) in enumerate(jobs)]
            made = [state for task in tasks if (state := task.result())]
            for state in here:
                os.remove(state.path)
            if not made:
                raise SystemExit("every state was lost")
            won = [state for state in made if state.mario.ended]
            if won:
                # Whichever counts down furthest got there first.
                return min(won, key=lambda s: s.mario.ended).pads
            made.sort(key=lambda s: -s.mario.score())
            here, cells = [], set()
            for state in made:
                if len(here) < beam and state.mario.cell() not in cells:
                    cells.add(state.mario.cell())
                    here.append(state)
                else:
                    os.remove(state.path)
            if layer % 20 == 0:
                best = here[0].mario
                print(f"{(layer + 1) * hold} frames: x {best.x:#x} y {best.y:#x}, "
                      f"{len(here)} states", flush=True)
    raise SystemExit("the level was not finished")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--beam", type=int, default=10, help="how many states to keep")
    parser.add_argument("--hold", type=int, default=8, help="frames for which one choice is held")
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--pictures", help="a folder for pictures, outside the repository")
    options = parser.parse_args()
    began = time.time()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    for each in consoles:
        each.watch(*WATCHED)
    console = consoles[0]
    print(menus(console))
    console.save(1)
    level = console.frames
    with tempfile.TemporaryDirectory() as folder:
        pads = search(consoles, options.beam, options.hold, folder)
    print(f"the goal is {len(pads)} frames into the level; {time.time() - began:.0f} s", flush=True)

    # Play it once more, and go on until the game is back on the map.
    console.load(1)
    for i, pad in enumerate(pads):
        if options.pictures and i % 200 == 0:
            console.picture(os.path.join(options.pictures, f"play{level + i}.png"), pad)
        else:
            console.step(pad)
    if options.pictures:
        console.picture(os.path.join(options.pictures, "goal.png"))
    while Mario(console.step()).mode != OVERWORLD:
        if console.frames > level + len(pads) + 3000:
            raise SystemExit("the game did not go back to the map")
    console.step(0, 240)
    if options.pictures:
        console.picture(os.path.join(options.pictures, "map.png"))
    else:
        console.step()
    console.movie(options.movie)
    print(f"{console.frames} frames in {options.movie}")
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
