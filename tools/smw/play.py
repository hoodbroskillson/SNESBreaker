"""Plays a level of Super Mario World (USA) by search: from power on, Yoshi's Island 2.

    python3 -I tools/smw/play.py BINARY ROM MOVIE [--after MOVIE] [--along MOVIE] [--beam N] [--pictures FOLDER]

With --after it plays that movie, which should end on the map, and goes on with the nearest
level that is not finished. It finds the way there on the map by trying the directions and B at each stop.

With --along it does not look for the ones furthest to the right but for the ones furthest along the
way of that movie, one that explore.py found. It has to be a movie that begins as this one does.
That movie's own state is always among those kept as long as he lives, so what comes out is no slower.
In a fight it does not know what helps, so for a castle --to-last-room stops at the boss's door, and explore.py goes
on from there with --after, with several seeds, as each finds another fight.

It writes a movie of button presses, for `snesbreaker run ROM --movie MOVIE`. The search is a beam
search: from each state kept, every choice is held for some frames, and of the states that come of
it the ones furthest to the right and fastest are kept, and some that stand safely.
It is quick, and says nothing about the best time.
docs/smw.md has the addresses.
"""
import argparse
import copy
import os
import queue
import shutil
import sys
import tempfile
import time
from bisect import bisect
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from console import A, B, DOWN, LEFT, RIGHT, UP, Y, Console

MODE, TRIGGER, X_SPEED, Y_SPEED, PLACE = 0x100, 0x71, 0x7B, 0x7D, (0x94, 4)
IN_AIR, POWER, END_TIMER, MAP_STATE, METER, AREA, WATER = 0x72, 0x19, 0x1493, 0x13D9, 0x13E4, 0x141A, 0x75
SPRITES, SPRITE_X = (0x9E, 12), (0xE4, 12)     # what each of the twelve sprites is, and its x
# Where the room's list of sprites and its background are in the ROM, which tells rooms apart. $65, for
# the layout, does not do: the game writes other things there while Mario plays.
ROOM, BACKGROUND, SWITCH = (0xCE, 3), (0x68, 3), 0x14AD    # and the P switch's time
SPRITE_IS = 0x14C8, 12    # 0 for a free place among the twelve
ITEMS = 0x2F, 0x3E, 0x79, 0x80    # springboard, P switch, vine, key
GHOSTS = 0xAF, 0xB0    # a block that follows him while he looks away, and a line of ghosts to spin on
OPENED = frozenset((0x3E, 0x79))    # what comes out of a block when he hits it from below, and is needed then
RAFT = 0x61    # one of the skulls of a raft on lava
CLIMBING, SCREEN, SECOND = 0x74, 0x5B, (0x1E, 4)    # SECOND is where the second layer is,
DRIFT = 0x144A, 4                                   # and this is how fast it moves
SOLID = 0x80    # of SCREEN: Mario can stand on the second layer, and it can crush him
SCREENS = 0x14E0, 12    # the high bytes of the sprites' x
SNAKE, SPRITE_Y = 0xB1, (0xD8, 12)    # the head and the tail of a row of blocks that crawls over lava
KOOPA_KID, HITS = 0x29, (0x1626, 12)    # HITS is how often each sprite was hit, if it counts that
# Lemmy and Wendy (the first of these is 5 or 6) come out of pipes with two decoys, whose look is 8. They
# count their hits elsewhere, and rise, stay and sink in phases.
WHICH_KID, LOOK, PIPE_HITS, PHASE, DECOY = (0xC2, 12), (0x1528, 12), (0x1534, 12), (0x151C, 12), 8
KEY, CARRIED, KEYHOLE = 0x80, 11, 0x1434    # the last counts while a keyhole takes him
STANDING, WALKING, ASKING = 3, 4, 5    # on the map, and the last is the question whether to save
WHICH_LEVEL, LEVELS, FINISHED = 0x13BF, (0x1EA2, 96), 0x80
WITHOUT_GOAL = 0x28,    # Yoshi's house
MAP_PLACE = (0x1F11, 1), (0x1F17, 4)    # which map, and where on it
OVERWORLD, LEVEL = 0x0E, 0x14
COINS, POINTS, SPINS = 0x0DBF, (0x0F34, 3), 0x140D    # the last is not 0 in a spin jump, which breaks blocks
WATCHED = (MODE, TRIGGER, X_SPEED, Y_SPEED, PLACE, IN_AIR, POWER, END_TIMER, METER, AREA,
           SPRITES, SPRITE_X, WATER, ROOM, SWITCH, SPRITE_IS, BACKGROUND, CLIMBING, SCREEN, SECOND, DRIFT, HITS,
           WHICH_KID, LOOK, PIPE_HITS, PHASE, KEYHOLE, SPRITE_Y, SCREENS, COINS, POINTS, SPINS)
PIPES = 5, 6    # what 7E0071 holds while he goes into a pipe or comes out of it
DYING = 9

TIRED = 6    # what a block loses of its score each time, where a frame along the way is worth 4
TRICK = 48    # for so many frames he does what the movie did, when nothing else helps
LOOSE = 50    # after so many choices without progress, and for as many, no switch or vine is asked for
LAYERS = 1200
LEAP = 120    # so many frames of the way can count at once if no detour is to be skipped
STRAGGLE = 1000    # if all are so many frames of the way behind the furthest, they do not count
PAST = 450    # so far beyond a loop he has to come for it to count as not needed. 200 was too little: in a tower a later part of
              # the way can be close by, on the other side of a floor
LOOP = 90    # a way that comes back to a place so many frames later may do without what is between
SAVE = 20    # after so many choices the states are saved, to go back to


class Mario:
    """What the watched bytes say. If `secret` is set, only a keyhole is a goal, and the gate is as bad as death."""
    secret = False

    def __init__(self, seen):
        self.mode, self.trigger = seen[0][0], seen[1][0]
        self.x_speed = int.from_bytes(seen[2], "little", signed=True)
        self.y_speed = int.from_bytes(seen[3], "little", signed=True)
        # Behind a pipe or a door x begins again, so each area counts as further right than the last.
        self.at = int.from_bytes(seen[4][:2], "little", signed=True)
        self.x = self.at + 0x4000 * seen[9][0]
        self.y = int.from_bytes(seen[4][2:], "little", signed=True)
        self.in_air, self.power, self.ended, self.meter = (seen[i][0] for i in (5, 6, 7, 8))
        self.gate, self.keyhole = self.ended, seen[26][0]
        self.ended = self.keyhole or (0 if self.secret else self.gate)
        self.has_key = any(there == CARRIED and kind == KEY for kind, there in zip(seen[10], seen[15]))
        self.sprites, self.swims = (seen[10], seen[11]), seen[12][0] != 0
        self.coins, self.points, self.spins = seen[-3][0], seen[-2], seen[-1][0] != 0
        self.room, self.switched = seen[13] + seen[16], seen[14][0] != 0
        self.climbs = seen[17][0] != 0
        self.hits, self.kid = 0, None    # the kid is the block he is on, and his phase
        for n in range(12):
            if seen[15][n] and seen[10][n] == KOOPA_KID:
                pipes = seen[22][n] in (5, 6)
                if not (pipes and seen[23][n] == DECOY):
                    self.hits = seen[24 if pipes else 21][n]
                    self.kid = seen[11][n] // 16, seen[25][n] if pipes else 0
        # Where the moving walls are, in steps of 32 pixels, and which way they go, if this room has any.
        # Without the way, a wall that comes would pass for one that leaves, and waiting would lead nowhere.
        self.walls = None
        if seen[18][0] & SOLID:
            self.walls = seen[19][0] // 32, seen[19][2] // 32, seen[20][1] >> 7, seen[20][3] >> 7
        lying = [(kind, x // 32) for kind, there, x in zip(seen[10], seen[15], seen[11]) if there and kind in ITEMS]
        # Where the raft is, seen from Mario, in steps of 32 pixels; it goes on without him.
        self.raft = min(((x - self.at + 128) % 256 // 32 for kind, there, x in zip(seen[10], seen[15], seen[11])
                         if there and kind == RAFT), default=None)
        # Where the nearest ghost to step on is, seen from Mario, in steps of 32 pixels.
        self.ghost = min(((abs(x + 256 * high - self.at) + abs((y - self.y + 128) % 256 - 128),
                           (x + 256 * high - self.at) // 32, ((y - self.y + 128) % 256 - 128) // 32)
                          for kind, there, x, high, y in zip(seen[10], seen[15], seen[11], seen[28], seen[27])
                          if there and kind in GHOSTS and abs(x + 256 * high - self.at) < 96), default=(0,))[1:]
        # The block where the head of the snake is, and whether he is near it. Its phase is 0, the tail's is not.
        self.snake = next(((seen[11][n] // 16 + 16 * seen[28][n], seen[27][n] // 16) for n in range(12)
                           if seen[15][n] and seen[10][n] == SNAKE and seen[25][n] == 0), None)
        self.rides = self.snake is not None and abs(self.snake[0] * 16 - self.at) <= 112
        self.items, self.lying = frozenset(kind for kind, _ in lying), frozenset(lying)

    @property
    def part(self):
        """Which part of the level this is. A fight takes him over the same ground again, so each hit begins a new one,
        and so does each block of a snake's way, which winds about, and a vine that has grown or a P switch that
        has come out of its block: where it is to be, he can stand without it too. And small or not: what comes after the level may depend on his size.
        And whether a P switch runs, as there may be a door only then.
        And whether he goes through a pipe: right beside one he is not in it.
        And whether he carries a key."""
        return self.room, self.hits, self.snake, self.power != 0, self.trigger in PIPES, OPENED.intersection(self.items), self.switched, self.has_key

    def boss(self):
        """Which block the boss of the castle is on, and his phase, if there is one."""
        return self.kid

    def lost(self):
        return self.trigger == DYING or self.mode == OVERWORLD or self.secret and self.gate and not self.keyhole

    def between(self):
        """He went through a pipe or a door, and the next area is being loaded."""
        return self.mode != LEVEL and not self.lost()

    def ahead(self, toward):
        """How far he is to the right, or with -1 to the left, where a later area counts as further."""
        return self.x if toward > 0 else self.x - 2 * self.at

    def score(self, toward):
        """How far he is, and a guess at what his speed and a full run meter are worth later."""
        return self.ahead(toward) + 2 * toward * self.x_speed + self.meter // 4

    def block(self):
        return self.part, self.coins, self.points, self.spins, self.x // 16, self.y // 16

    def cell(self):
        """States in one cell are nearly alike, so only one of them is kept."""
        return (self.x // 4, self.y // 16, self.x_speed // 4, self.y_speed // 24, self.power, self.spins,
                self.meter // 32, bool(self.in_air))


def survives(console, mario):
    """The end of the level can be set in the frames in which Mario falls into the lava, and then it does
    not count. So this lets go of all buttons and says whether he leaves the level alive."""
    last = console.frames + 3000
    while mario.mode == LEVEL and not mario.lost() and console.frames < last:
        mario = Mario(console.step(0))
    return mario.mode != LEVEL and not mario.lost()


def tap(console, mode):
    """Taps B until the game is in this mode."""
    last = console.frames + 3000
    seen = Mario(console.step())
    while seen.mode != mode:
        if console.frames > last:
            raise SystemExit("the menus did not lead to the level")
        seen = Mario(console.step(B if console.frames % 8 < 2 else 0))
    return console.frames


def settle(console, pad):
    """Presses this pad on the map until Mario sets off, and waits until he stands there again or is in a level,
    with the question whether to save answered. For about 30 frames after he comes to stand the game does not
    listen, so this goes on for 48. Returns the pads, or None if that does not come."""
    pads, waits = [], pad != 0
    for number in range(900):
        (mode,), (state,) = console.peek(MODE, MAP_STATE)
        stands = mode == OVERWORLD and state == STANDING
        waits = waits and stands and number < 48
        if mode == LEVEL or number > 3 and stands and not waits:
            return pads
        tapped = console.frames % 8 < 2
        if waits:
            pads.append(pad if tapped or pad != B else 0)
        else:
            pads.append(B if mode == OVERWORLD and state == ASKING and tapped else 0)
        console.step(pads[-1])
    return None


def travel(console, wanted=None):
    """From the map into the nearest level that is not finished yet, or into the one that is wanted, by the
    fewest moves. A move is a direction, or B, which enters a level or a pipe."""
    console.save(2)
    way = settle(console, 0)
    if way is None:
        raise SystemExit("Mario does not come to stand on the map")
    seen = {tuple(console.peek(*MAP_PLACE))}
    with tempfile.TemporaryDirectory() as folder:
        def keep(way):
            path = os.path.join(folder, str(len(seen)))
            console.save_file(path)
            return path, way
        places = deque([keep(way)])
        while places:
            path, way = places.popleft()
            for pad in (B, UP, DOWN, LEFT, RIGHT):
                console.load_file(path)
                levels, = console.peek(LEVELS)
                pads = settle(console, pad)
                if pads is None:
                    continue
                (mode,), (level,) = console.peek(MODE, WHICH_LEVEL)
                here = tuple(console.peek(*MAP_PLACE))
                new = not levels[level] & FINISHED and level not in WITHOUT_GOAL
                if mode == LEVEL and (new if wanted is None else level == wanted):
                    console.load(2)
                    console.drop(2)
                    for pad in way + pads:
                        console.step(pad)
                    return console.frames
                if mode != LEVEL and here not in seen:
                    seen.add(here)
                    places.append(keep(way + pads))
    raise SystemExit("no such level can be reached on the map")


def after(console, path, wanted=None):
    """Plays a movie, and then, if Mario is on the map, enters the wanted level, or
    the nearest that is not finished. In a level it also returns where he came into the room."""
    console.watch(*WATCHED)
    room = door = None
    for first, second in read(path):
        mario = Mario(console.step(first, 1, second))
        if mario.mode != LEVEL:
            room = None
        elif mario.room != room:
            room, door = mario.room, (mario.at, mario.y)
    if mario.mode == LEVEL:
        return {"level": console.frames, "door": door}
    if mario.mode != OVERWORLD:
        raise SystemExit("that movie does not end on the map")
    return {"level": travel(console, wanted)}


def menus(console):
    """From power on to the first frame of Yoshi's Island 2. The first level is only a message."""
    marks = {}
    console.watch(*WATCHED)

    def until(state, pad):
        while console.peek(MAP_STATE)[0][0] != state:
            if console.frames > 6000:
                raise SystemExit("Mario did not walk on the map")
            console.step(pad)

    marks["message"] = tap(console, LEVEL)
    marks["overworld"] = tap(console, OVERWORLD)
    # He stands, walks while right is held, and stands on the next level's place.
    until(STANDING, 0)
    until(WALKING, RIGHT)
    until(STANDING, 0)
    marks["level"] = tap(console, LEVEL)
    return marks


def choices(mario, last, hold, follows=False):
    """The pads to hold for each choice from here. If he follows a movie, that may have gone down a pipe,
    or broken blocks with a spin jump."""
    run, jump = RIGHT | Y, RIGHT | Y | B
    if mario.climbs:
        return [[UP] * hold, [0] + [jump] * (hold - 1), [0] + [LEFT | Y | B] * (hold - 1), [0] * hold]
    if mario.swims and follows:    # each stroke is a new press
        return [[run] * hold, [run] + [jump] * (hold - 1), [run] + [jump | UP] * (hold - 1), [RIGHT | DOWN | Y] * hold, [0] * hold]
    if mario.in_air:
        up = [[UP | B] * hold, [RIGHT | UP | B] * hold] if follows else []    # into a pipe that hangs down
        return up + [[run] * hold, [jump] * hold, [Y] * hold]
    # B only counts when it goes down, so it is let go for a frame if it was held.
    first = run if last & B else jump
    late = hold // 2
    more = [[0] + [DOWN] * (hold - 1), [0] + [A] * (hold - 1)] if follows else []
    if follows and mario.x_speed == 0:    # a pipe beside a wall: a few pixels back, and down
        more += [[LEFT] * 12 + [DOWN] * 4, [RIGHT] * 12 + [DOWN] * 4]
    return more + [[run] * hold, [first] + [jump] * (hold - 1), [first] + [jump] * 2 + [run] * (hold - 3),
            [run] * late + [jump] * (hold - late), [0] * hold, [LEFT | Y] * hold,
            [0] + [UP] * (hold - 1)]    # into a door, or onto a vine


def hold(console, pads):
    """Plays these pads, and if they lead through a pipe, waits for what is behind it. Returns
    what is seen then, and all the pads."""
    mario, pads = Mario(console.play(pads)), list(pads)
    for _ in range(100):
        if not mario.between():
            break
        mario = Mario(console.play([0] * 6))
        pads += [0] * 6
    return mario, pads


class Stuck(Exception):
    """The search came no further. `pads` lead to where he was furthest."""

    def __init__(self, pads):
        super().__init__("the search came no further")
        self.pads = pads


class Kept:
    """A state in a file, so that any console can go on from it."""

    def __init__(self, path, mario, pads, along=0, toward=1, heading=1, off=0, follows=False):
        """`toward` is 1 if the way is to the right, and -1 if it is to the left. If he
        `follows` a way, only how far along it he is counts, also when he has gone so far from it that this is nothing."""
        self.path, self.mario, self.pads, self.along = path, mario, pads, along
        self.ahead = mario.ahead(toward)
        self.score = mario.score(toward) if along == 0 and not follows else along * 4 + heading * mario.x_speed - off

    @property
    def sprint(self):
        """The score with the run meter. Without a full one he is a quarter slower, and it takes over a hundred frames
        to fill, so it is worth some 28 frames of the way: else he gives it up for the least lead and trots to the goal."""
        return self.score + (self.mario.meter if self.along else 0)


class Route:
    """The way through the level that a movie takes."""
    NEAR = 16

    def __init__(self, places, pads):
        self.pads = pads
        self.places = places
        self.last, self.anyhow = {}, {}
        # If set, no more than so many frames of the way can be skipped at once. A detour may have been for something that
        # nothing here shows, as coins taken from around a door before a switch turns them to blocks.
        self.leap = None
        self.visits = {}
        self.loose = False    # whether to count places also where the movie had a switch or vine and he has not
        self.last_room = places[-1][0][0] if places[-1][0][0] != places[0][0][0] else None
        for i, (part, x, y) in enumerate(places):
            self.last[part, x // self.NEAR, y // self.NEAR] = i + 1
            self.anyhow[self.bare(part), x // self.NEAR, y // self.NEAR] = i + 1
            self.visits.setdefault((part, x // self.NEAR, y // self.NEAR), []).append(i + 1)

    def loops(self, least=LOOP):
        """Where he comes back to a place he had been at before, as (from, to), the longest first, no two sharing a frame.
        What he went for may be needed, as a switch, or not."""
        been = {}
        for i, (part, x, y) in enumerate(self.places):
            been.setdefault((self.bare(part), x // self.NEAR, y // self.NEAR), []).append(i + 1)
        spans = sorted(((times[0], times[-1]) for times in been.values() if times[-1] - times[0] >= least),
                       key=lambda span: span[0] - span[1])
        found = []
        for start, end in spans:
            if all(end <= other[0] or start >= other[1] for other in found):
                found.append((start, end))
        return found

    def without(self, start, end):
        """The same way with this loop left out, but for its last frames: with them he may have opened a door."""
        end = max(start, end - 16)
        return Route(self.places[:start] + self.places[end:], self.pads[:start] + self.pads[end:])

    @staticmethod
    def bare(part):
        *rest, opened, switched, key = part
        return *rest, key

    def heading(self, along):
        """1 where that movie goes right, -1 where it goes back to the left: speed is only good that way."""
        (part, x, _), (later, there, _) = (self.places[min(max(at, 0), len(self.places) - 1)] for at in (along, along + 16))
        return -1 if part[0] == later[0] and there < x else 1

    def off(self, mario, along):
        """How many pixels he is beside the place where that movie was then. A door is only a few wide."""
        part, x, _ = self.places[min(max(along - 1, 0), len(self.places) - 1)]
        return min(abs(mario.x - x), 2 * self.NEAR) if part[0] == mario.room else 0

    def there(self, along, hold):
        """What the movie did at this place, and just before it came there: a door, a pipe or a block may want just that."""
        found = [self.pads[max(0, at):max(0, at) + hold] for at in (along, along - hold)]
        if any(pad & LEFT for pad in self.pads[max(0, along - 2 * hold):along + 3 * hold]):    # the way goes back here
            found += [[LEFT | Y | B] * hold, [LEFT | Y] * hold]
        if any(pad & UP for pad in self.pads[max(0, along - 2 * hold):along + 6 * hold]):    # maybe a door
            # It opens only within a few pixels and when UP goes down, and at a run he is past it in no time.
            found += [[way | UP, way] * (hold // 2) for way in (0, LEFT, RIGHT)]
        return [pads for n, pads in enumerate(found) if len(pads) == hold and pads not in found[:n]]

    def onward(self, mario):
        """What the movie did for a while from the place where he is, to take over a trick of it as a whole."""
        speed, near = mario.x_speed / 16, []
        for at in range(len(self.places) - 1):
            part, x, y = self.places[at]
            if part == mario.part and abs(x - mario.x) <= 6 and abs(y - mario.y) <= 6:
                near.append((abs(self.places[at + 1][1] - x - speed) + abs(x - mario.x), -at))
        return [self.pads[1 - min(near)[1]:][:TRICK]] if near else []

    def along(self, mario, before):
        """How many frames that movie takes to come as far as this. Away from it, less and less."""
        x = mario.x // self.NEAR
        # On top of a pipe is not in it, and right under a ledge is not on it, but he may fly over the way.
        heights = {(mario.y + j) // self.NEAR for j in (-6, 0, self.NEAR if mario.in_air else 6)}
        # A vine or switch that is out of sight is not seen, so where one is the movie may have been here without it.
        # Its switch may also have run out sooner.
        *rest, opened, switched, key = mario.part
        parts = {(*rest, o, s, k) for o in (opened, frozenset()) for s in (switched, False) for k in (key, False)}
        spots = [(part, x + i, y) for part in parts for i in (-1, 0, 1) for y in heights]
        if self.leap:
            found = [self.visits[spot] for spot in spots if spot in self.visits]
            here = max((times[n - 1] for times in found if (n := bisect(times, before + self.leap))), default=0)
        else:
            here = max(self.last.get(spot, 0) for spot in spots)
        if self.loose and not self.leap:
            here = max(here, max(self.anyhow.get((self.bare(mario.part), x + i, y), 0) for i in (-1, 0, 1) for y in heights))
        # He may have flown past a ledge and fallen back: standing on the way again, he soon loses the credit for it.
        return max(here, before - (20 if mario.in_air or not here else 100))


def read(path):
    with open(path) as file:
        return [[int(word, 16) for word in line.split()] for line in file.read().splitlines()[1:]]


def route(console, path):
    """Follows a movie from the frame at which the console stands to the end of the level."""
    places, pads = [], []
    for first, second in read(path)[console.frames:]:
        mario = Mario(console.step(first, 1, second))
        pads.append(first)
        if mario.lost() or mario.ended:
            break
        places.append((mario.part, mario.x, mario.y))
    if mario.lost() or not mario.ended:
        raise SystemExit(f"the movie to follow does not end this level; from here it goes on for {len(pads)} frames")
    return Route(places, pads)


def expand(free, state, pads, path, way, toward, known=False):
    """One choice from one state. Returns the state it leads to, unless he is lost."""
    console = free.get()
    try:
        console.load_file(state.path)
        if known:
            mario = Mario(console.play(pads))
        else:
            mario, pads = hold(console, pads)
        if mario.lost():
            return None
        console.save_file(path)
        along = way.along(mario, state.along) if way else 0
        return Kept(path, mario, state.pads + pads, along, toward,
                    way.heading(along) if way else 1, way.off(mario, along) if way else 0, way is not None)
    finally:
        free.put(console)


def choose(made, beam, few=3):
    """The best states, no two alike, and not too many in one part of the screen. A third of the places
    are for states on the ground, at most one for each block: the furthest ones may all be falling into
    the same pit."""
    here, cells, parts = [], set(), Counter()
    # Half of the others are those that would be best with their sprint counted, and half without: over some ledges he
    # only comes if he gives it up.
    most = beam - beam // 3
    ranks = [(most // 2, lambda s: -s.sprint), (most, lambda s: -s.score)]
    for state, limit in ((s, limit) for limit, rank in ranks for s in sorted(made, key=rank)):
        part = state.mario.x // 64, state.mario.y // 64
        if len(here) < limit and state.mario.cell() not in cells and parts[part] < beam // 5 + 1:
            cells.add(state.mario.cell())
            parts[part] += 1
            here.append(state)
    blocks = set()
    for state in sorted(made, key=lambda s: -(s.score if s.along else s.ahead)):
        block = state.mario.x // 16, state.mario.y // 16
        if len(here) < beam and not state.mario.in_air and block not in blocks and state not in here:
            blocks.add(block)
            here.append(state)
    # A coin may have come out of a hidden block, which he can then stand on, though it threw him back. So a few are
    # kept for some other counts of coins. If he comes no further, points count too: he gets some for a broken block.
    def marks(mario):
        return (mario.coins, mario.points) if few > 3 else mario.coins

    counts = Counter({marks(here[0].mario): few} if here and here[0].along else {})
    for state in sorted(made, key=lambda s: -s.score) if counts else []:
        coins, cell = marks(state.mario), (marks(state.mario), state.mario.cell())
        if state not in here and cell not in cells and (coins in counts or len(counts) < 4) and counts[coins] < few:
            counts[coins] += 1
            cells.add(cell)
            here.append(state)
    return here


def mirror(pads):
    """The same with left and right changed over."""
    return [pad & ~(LEFT | RIGHT) | (LEFT if pad & RIGHT else 0) | (RIGHT if pad & LEFT else 0) for pad in pads]


def copies(states, folder, name):
    """The same states in files of their own."""
    made = []
    for n, state in enumerate(states):
        made.append(copy.copy(state))
        made[-1].path = shutil.copy(state.path, os.path.join(folder, f"{name}-{n}"))
    return made


def search(consoles, beam, hold_for, folder, way, patience=LAYERS, toward=1, into=None, until=None):
    """Returns the pads that end the level, or that lead into the room `into` if that is given, from the first
    console as it stands. When he came no further for `patience` choices, or every state is lost, this raises
    Stuck. `toward` is 1 to run right, and -1 to run left. With `until` it is enough to come so many frames along
    the way."""
    start = os.path.join(folder, "start")
    consoles[0].save_file(start)
    here = [Kept(start, Mario(consoles[0].step(0, 0)), [], 0, toward, follows=way is not None)]
    guide = furthest = here[0]
    been = Counter()    # for how many choices the best states have hung about each block
    since, reached = 0, {}    # how far he came in each room, as a door may lead back to one
    free = queue.SimpleQueue()
    for console in consoles:
        free.put(console)
    with ThreadPoolExecutor(len(consoles)) as pool:
        loose = 0
        waiting = []    # states that took longer than one choice, as through a door, until the others have come to that frame
        layer, wide, saved, lost = -1, beam, [], 0    # `saved` is for when every state is lost, last at layer `lost`
        while (layer := layer + 1) < LAYERS:
            if way and here and layer % SAVE == 0 and (not saved or saved[-1][0] < layer):
                saved.append((layer, copies(here + waiting, folder, f"saved-{layer}"), copies([guide] if guide else [], folder, f"guide-{layer}")))
                if layer > lost + SAVE:
                    wide = beam
            jobs = [(state, pads) for state in here
                    for pads in choices(state.mario, state.pads[-1] if state.pads else 0, hold_for, bool(way))
                    + (way.there(state.along, hold_for) if way else [])]
            if way and way.loose != (layer - since >= LOOSE or layer < loose):
                way.loose = not way.loose
                loose = layer + LOOSE if way.loose else 0
                print(f"{layer * hold_for} frames: {'any' if way.loose else 'only the same'} switches and vines count", flush=True)
            if way and layer - since >= 10 and layer % 3 == 0:
                jobs += [(state, pads) for state in here for pads in way.onward(state.mario)]
            if toward < 0:
                jobs = [(state, mirror(pads)) for state, pads in jobs]
            tasks = [pool.submit(expand, free, state, pads, os.path.join(folder, f"{layer}-{i}"), way, toward)
                     for i, (state, pads) in enumerate(jobs)]
            known = None
            if way and guide:
                step = way.pads[layer * hold_for:(layer + 1) * hold_for]
                known = pool.submit(expand, free, guide, step, os.path.join(folder, f"{layer}-guide"), way, toward, True)
            made = [state for task in tasks if (state := task.result())]
            for state in here:
                os.remove(state.path)
            if known:
                guide = known.result()
                if guide:
                    made.append(guide)
                else:    # begun at another moment than the movie was, it can end in his death; the places still show the way
                    print(f"{(layer + 1) * hold_for} frames: the movie dies here, the search goes on without it", flush=True)
            # Without this a door would cost no time: he took every one he could, and came to the goal 600 frames later.
            frame = (layer + 1) * hold_for
            crowd = Counter((state.mario.block(), len(state.pads) // 32) for state in waiting)
            for state in sorted(made, key=lambda s: len(s.pads)):
                if len(state.pads) > frame:
                    spot = state.mario.block(), len(state.pads) // 32
                    if crowd[spot] < 3:
                        crowd[spot] += 1
                        waiting.append(state)
                    else:
                        os.remove(state.path)
            made = [state for state in made + waiting if len(state.pads) <= frame]
            waiting = [state for state in waiting if len(state.pads) > frame]
            # Stragglers must not hide that all who came far are lost. The others may be on a detour of their own.
            if way and made and max(state.along for state in made + waiting) < furthest.along - STRAGGLE:
                print(f"{frame} frames: only stragglers are left", flush=True)
                for state in made:
                    os.remove(state.path)
                made, guide = [], None
            if not made and waiting:
                here = []
                continue
            if not made and len(saved) > 1 and wide < 5 * beam:    # back a little, and wider
                lost, wide = max(lost, layer), wide + beam
                saved = saved[:-1] if saved[-1][0] > layer - SAVE // 2 or wide > 2 * beam else saved
                layer, here, guide = saved[-1]
                here = copies(here, folder, f"again-{layer}-{wide}")
                guide = next(iter(copies(guide, folder, f"again-guide-{layer}-{wide}")), None)
                waiting = [state for state in here if len(state.pads) > layer * hold_for]
                here = [state for state in here if len(state.pads) <= layer * hold_for]
                if guide:
                    here.append(guide)
                print(f"all were lost, so back to {layer * hold_for} frames with {wide} states", flush=True)
                layer -= 1
                continue
            if not made:
                raise Stuck(furthest.pads)
            there = [s for s in made if s.mario.room == into]
            if there:
                return min(there, key=lambda s: len(s.pads)).pads
            # Whichever counts down furthest got there first.
            for state in sorted((s for s in made if s.mario.ended), key=lambda s: s.mario.ended):
                if survives(consoles[0], Mario(consoles[0].load_file(state.path))):
                    return state.pads
            if way:    # what stays in one place too long may have to go back for a run-up
                for state in made:
                    state.score -= TIRED * been[state.mario.block()]
            there = [s for s in made if until and s.along >= until]
            if there:
                return min(there, key=lambda s: len(s.pads)).pads
            here = choose(made, wide, 3 if layer - since < 10 else 10)    # more if he comes no further
            been.update({state.mario.block() for state in here})
            if way:    # it may go up a shaft, or back
                ahead = max(here, key=lambda s: s.along)
                room, far = None, ahead.along
            else:
                ahead = max(here, key=lambda s: s.ahead)
                room, far = ahead.mario.room, toward * ahead.mario.at
            if room not in reached or far > reached[room]:
                reached[room] = far
                furthest, since = ahead, layer
            elif layer - since >= patience:
                raise Stuck(furthest.pads)
            if way and guide and guide not in here:
                here.append(guide)
            for state in made:
                if state not in here:
                    os.remove(state.path)
            if layer % 20 == 0:
                best = here[0].mario
                print(f"{(layer + 1) * hold_for} frames: x {best.x:#x} y {best.y:#x}, "
                      f"{len(here)} states" + (f", {here[0].along} along" if way else "")
                      + (f", the movie {guide.along}" if way and guide else ""), flush=True)
    raise Stuck(furthest.pads)


def without_loops(consoles, way, into=None):
    """The way without those of its loops that he gets on without. For each it plays the movie up to there, from the
    console as it stands, and searches on along the rest. That he comes some way along it does not show that nothing
    of the loop is needed later, so the way that is left has to be searched to its end."""
    console, left = consoles[0], way
    with tempfile.TemporaryDirectory() as folder:
        start = os.path.join(folder, "level")
        console.save_file(start)
        for first, last in sorted(way.loops(), reverse=True):    # from the end, so that the frames before keep their numbers
            short, back = way.without(first, last), max(0, first - 24)
            rest = Route(short.places[back:], short.pads[back:])
            rest.leap = LEAP
            until = min(first - back + PAST, len(rest.places) - 2)
            console.load_file(start)
            if back:
                console.play(way.pads[:back])
            try:
                took = len(search(consoles, 16, 8, folder, rest, patience=28, into=into, until=until))
                saved = len(way.places) - len(short.places) + until - took
            except Stuck:
                saved = 0
            print(f"without the loop of {last - first} frames at {first}: {f'{saved} saved' if saved else 'he is stuck'}", flush=True)
            if saved > 24:
                left = left.without(first, last)
        console.load_file(start)
    return left


def finish(console, pads, movie, pictures=None):
    """Plays these pads from the level's start, goes on until the game is back on the map, and writes
    everything since power on as a movie."""
    level = console.frames
    for i, pad in enumerate(pads):
        if pictures and i % 200 == 0:
            console.picture(os.path.join(pictures, f"play{level + i}.png"), pad)
        else:
            console.step(pad)
    if pictures:
        console.picture(os.path.join(pictures, "goal.png"))
    mode = LEVEL
    while mode != OVERWORLD:
        # After a castle there is a story to click away.
        tapped = mode != LEVEL and console.frames % 8 < 2
        mode = Mario(console.step(B if tapped else 0)).mode
        if console.frames > level + len(pads) + 6000:
            raise SystemExit("the game did not go back to the map")
    console.step(0, 240)
    if pictures:
        console.picture(os.path.join(pictures, "map.png"))
    else:
        console.step()
    console.movie(movie)
    print(f"{console.frames} frames in {movie}")


def choose_goal(parser):
    """The options that both tools have for where to go. They are read here, so that all of Mario knows."""
    parser.add_argument("--level", type=lambda text: int(text, 16), help="the level's number (7E13BF), in hex")
    parser.add_argument("--secret", action="store_true", help="only a keyhole counts as the goal")
    options = parser.parse_args()
    Mario.secret = options.secret
    return options


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("binary")
    parser.add_argument("rom")
    parser.add_argument("movie")
    parser.add_argument("--after", help="a movie to go on from")
    parser.add_argument("--along", help="a movie whose way through the level to follow")
    parser.add_argument("--to-last-room", action="store_true", help="with --along: stop where its last room begins")
    parser.add_argument("--every-detour", action="store_true", help="with --along: skip no part of its way")
    parser.add_argument("--without-loops", action="store_true", help="with --along: first see which of its loops he can do without")
    parser.add_argument("--beam", type=int, default=10, help="how many states to keep")
    parser.add_argument("--hold", type=int, default=8, help="frames for which one choice is held")
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--pictures", help="a folder for pictures, outside the repository")
    options = choose_goal(parser)
    began = time.time()
    consoles = [Console(options.binary, options.rom) for _ in range(options.workers)]
    for each in consoles:
        each.watch(*WATCHED)
    console = consoles[0]
    print(after(console, options.after, options.level) if options.after else menus(console), flush=True)
    console.save(1)
    way = route(console, options.along) if options.along else None
    console.load(1)
    if way and options.without_loops:
        way = without_loops(consoles, way, way.last_room if options.to_last_room else None)
        console.load(1)
    if way and options.every_detour:
        way.leap = LEAP
    with tempfile.TemporaryDirectory() as folder:
        try:
            into = way.last_room if way and options.to_last_room else None
            pads = search(consoles, options.beam, options.hold, folder, way, into=into)
        except Stuck as stuck:
            raise SystemExit(f"{stuck}; the furthest place was {len(stuck.pads)} frames into the level")
    print(f"the {'last room' if into else 'goal'} is {len(pads)} frames into the level; {time.time() - began:.0f} s", flush=True)
    console.load(1)
    if into:
        console.play(pads)
        while Mario(console.step(0)).between():
            pass
        console.movie(options.movie)
    else:
        finish(console, pads, options.movie, options.pictures)
    for each in consoles:
        each.close()


if __name__ == "__main__":
    main()
