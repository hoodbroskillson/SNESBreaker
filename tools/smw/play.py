"""Plays Super Mario World (USA) from power on to the end of Yoshi's Island 2, by search.

    python3 -I tools/smw/play.py BINARY ROM MOVIE [--beam N] [--pictures FOLDER]

It writes a movie of button presses, for `snesbreaker run ROM --movie MOVIE`. The search is a beam
search: from each state kept, every choice is held for some frames, and of the states that come of
it the ones furthest to the right are kept. It is quick, and says nothing about the best time.
docs/smw.md has the addresses.
"""
import argparse
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import B, RIGHT, Y, Console

MODE, TRIGGER, X_SPEED, Y_SPEED, PLACE = 0x100, 0x71, 0x7B, 0x7D, (0x94, 4)
IN_AIR, POWER, END_TIMER, MAP_STATE = 0x72, 0x19, 0x1493, 0x13D9
STANDING, WALKING = 3, 4
OVERWORLD, LEVEL = 0x0E, 0x14
WATCHED = (MODE, TRIGGER, X_SPEED, Y_SPEED, PLACE, IN_AIR, POWER, END_TIMER)
DYING = 9

HOLD = 8          # frames for which one choice is held
WORKERS = 2
KEPT = 1000       # slots from here on hold the states being searched from
LAYERS = 700


class Mario:
    """What the watched bytes say."""

    def __init__(self, seen):
        self.mode, self.trigger = seen[0][0], seen[1][0]
        self.x_speed = int.from_bytes(seen[2], "little", signed=True)
        self.y_speed = int.from_bytes(seen[3], "little", signed=True)
        self.x = int.from_bytes(seen[4][:2], "little", signed=True)
        self.y = int.from_bytes(seen[4][2:], "little", signed=True)
        self.in_air, self.power, self.ended = seen[5][0], seen[6][0], seen[7][0]

    def lost(self):
        return self.mode != LEVEL or self.trigger == DYING

    def cell(self):
        """States in one cell are nearly alike, so only one of them is kept."""
        return self.x // 8, self.y // 16, self.x_speed // 8, self.y_speed // 24, self.power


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


def choices(mario, last):
    """The pads to hold for each choice from here."""
    run, jump = RIGHT | Y, RIGHT | Y | B
    if mario.in_air:
        return [[run] * HOLD, [jump] * HOLD, [Y] * HOLD]
    # B only counts when it goes down, so it is let go for a frame if it was held.
    first = run if last & B else jump
    return [[run] * HOLD, [first] + [jump] * (HOLD - 1), [first] + [jump] * 2 + [run] * (HOLD - 3),
            [0] * HOLD]


class Kept:
    def __init__(self, worker, slot, mario, pads):
        self.worker, self.slot, self.mario, self.pads = worker, slot, mario, pads


def expand(console, worker, kept, first_slot):
    """Every choice from each of these states. Returns the living ones, saved."""
    made = []
    for state in kept:
        for pads in choices(state.mario, state.pads[-1] if state.pads else 0):
            console.load(state.slot)
            mario = Mario(console.play(pads))
            if mario.lost():
                continue
            slot = first_slot + len(made)
            console.save(slot)
            made.append(Kept(worker, slot, mario, state.pads + pads))
    return made


def move(consoles, state, worker, slot, folder):
    """Hands a state to another worker's console, through a file."""
    path = os.path.join(folder, "state")
    consoles[state.worker].load(state.slot)
    consoles[state.worker].save_file(path)
    consoles[worker].load_file(path)
    consoles[worker].save(slot)
    state.worker, state.slot = worker, slot


def search(consoles, start, beam, folder):
    """Returns the pads that end the level."""
    here = [Kept(0, start, Mario(consoles[0].load(start)), [])]
    span = beam * 8
    with ThreadPoolExecutor(WORKERS) as pool:
        for layer in range(LAYERS):
            base = KEPT + span * (layer % 2)
            tasks = [pool.submit(expand, consoles[w], w, [s for s in here if s.worker == w], base)
                     for w in range(WORKERS)]
            made = [state for task in tasks for state in task.result()]
            if not made:
                raise SystemExit("every state was lost")
            made.sort(key=lambda s: -s.mario.x)
            if any(s.mario.ended for s in made):
                return next(s for s in made if s.mario.ended).pads
            here, cells = [], set()
            for state in made:
                if len(here) < beam and state.mario.cell() not in cells:
                    cells.add(state.mario.cell())
                    here.append(state)
            for w in range(WORKERS):
                other = 1 - w
                while (sum(s.worker == w for s in here) > beam // 2 + 1 and len(here) == beam):
                    state = next(s for s in reversed(here) if s.worker == w)
                    move(consoles, state, other, base + span - 1 - here.index(state), folder)
            if layer % 20 == 0:
                best = here[0].mario
                print(f"{(layer + 1) * HOLD} frames: x {best.x:#x} y {best.y:#x}, "
                      f"{len(here)} states", flush=True)
    raise SystemExit("the level was not finished")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--beam", type=int, default=10)
    parser.add_argument("--pictures", help="a folder for pictures, outside the repository")
    options = parser.parse_args()
    began = time.time()
    consoles = [Console(options.binary, options.rom) for _ in range(WORKERS)]
    for each in consoles:
        each.watch(*WATCHED)
    console = consoles[0]
    print(menus(console))
    console.save(1)
    level = console.frames
    with tempfile.TemporaryDirectory() as folder:
        pads = search(consoles, 1, options.beam, folder)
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
