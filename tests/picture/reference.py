"""A second picture unit, written only to check the first: plain, slow, and after the documentation.

It draws a `Scene`: what VRAM, CGRAM and OAM hold and what the registers mean, line by line. It knows
nothing of write ports, latches or the beam. Each rule names its source:

    wiki      https://snes.nesdev.org/wiki/... (the page is named)
    anomie    anomie's regs.txt, revision 1157; the text is also at https://wiki.superfamicom.org
    fullsnes  https://problemkaputt.de/fullsnes.htm
"""
import copy

CLEAR = (0, 0, 0)


class Scene:
    """`regs` holds the plain registers by address; the others have fields for what they mean."""

    def __init__(self):
        self.vram = [0] * 0x8000
        self.cgram = [0] * 256
        self.oam = [0] * 544
        self.regs = {at: 0 for at in range(0x2100, 0x2134)}
        self.regs[0x2100] = 15
        self.hofs = [0] * 4
        self.vofs = [0] * 4
        self.m7 = dict(a=256, b=0, c=0, d=256, x=0, y=0, h=0, v=0)
        self.fixed = (0, 0, 0)
        # Changes from a line on: {line: {name: value}}, where a name is a register's address,
        # ("hofs", layer), ("vofs", layer) or ("m7", key).
        self.changes = {}

    def set(self, name, value):
        if isinstance(name, int):
            self.regs[name] = value
        elif name[0] == "m7":
            self.m7[name[1]] = value
        else:
            getattr(self, name[0])[name[1]] = value


def wide(value, bits):
    """A number of so many bits, signed."""
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


# --- Backgrounds ------------------------------------------------------------------------------

DEPTHS = {0: [2, 2, 2, 2], 1: [4, 4, 2], 2: [4, 4], 3: [8, 4], 4: [8, 2], 5: [4, 2], 6: [4]}


def map_entry(s, layer, column, row):
    """anomie, $2107: maps of 32x32 entries, side by side, then below."""
    sc = s.regs[0x2107 + layer]
    screen = 0
    if sc & 1 and column & 32:
        screen += 1
    if sc & 2 and row & 32:
        screen += 2 if sc & 1 else 1
    return s.vram[((sc >> 2) * 0x400 + screen * 0x400 + (row & 31) * 32 + (column & 31)) & 0x7FFF]


def background_dot(s, layer, x, y, hires):
    """The dot at x, y of a background's own plane: (number, palette, priority)."""
    mode = s.regs[0x2105] & 7
    bits = DEPTHS[mode][layer]
    big = s.regs[0x2105] >> (4 + layer) & 1
    width = 16 if big or hires else 8
    height = 16 if big else 8
    entry = map_entry(s, layer, x // width, y // height)
    dx, dy = x % width, y % height
    if entry & 0x4000:
        dx = width - 1 - dx
    if entry & 0x8000:
        dy = height - 1 - dy
    number = (entry & 0x3FF) + dx // 8 + 16 * (dy // 8)
    nba = s.regs[0x210B + layer // 2] >> (4 * (layer & 1)) & 15
    at = nba * 0x1000 + (number & 0x3FF) * bits * 4 + dy % 8
    value = 0
    for plane in range(bits):
        word = s.vram[(at + plane // 2 * 8) & 0x7FFF]
        value |= (word >> (7 - dx % 8 + 8 * (plane & 1)) & 1) << plane
    return value, entry >> 10 & 7, entry >> 13 & 1


def offsets(s, layer, x):
    """The scroll at pixel x of the line. wiki, Offset-per-tile."""
    mode = s.regs[0x2105] & 7
    h, v = s.hofs[layer], s.vofs[layer]
    if mode not in (2, 4, 6):
        return h, v
    tile = (x + h % 8) // 8
    if tile == 0:
        return h, v
    big = s.regs[0x2105] >> 6 & 1
    width = 16 if big and mode != 6 else 8
    height = 16 if big else 8
    place = (tile - 1) * 8 + s.hofs[2] // 8 * 8
    first = map_entry(s, 2, place // width, s.vofs[2] // height)
    valid = 0x4000 if layer else 0x2000
    if mode == 4:
        if first & valid:
            if first & 0x8000:
                v = first & 0x3FF
            else:
                h = first & 0x3F8 | h & 7
        return h, v
    second = map_entry(s, 2, place // width, (s.vofs[2] + 8) // height)
    if first & valid:
        h = first & 0x3F8 | h & 7
    if second & valid:
        v = second & 0x3FF
    return h, v


def background_line(s, layer, y, block, field):
    """512 dots: (number, palette, priority). `block` is the first line of the mosaic's row."""
    mode = s.regs[0x2105] & 7
    if mode == 7:
        return mode7_line(s, layer, y, block)
    if layer >= len(DEPTHS[mode]):
        return [CLEAR] * 512
    hires = mode in (5, 6)
    interlace = s.regs[0x2133] & 1
    mosaic = s.regs[0x2106] >> layer & 1
    size = (s.regs[0x2106] >> 4) + 1 if mosaic else 1
    out = []
    for x in range(256):
        if x % size:
            out += out[-2:]
            continue
        h, v = offsets(s, layer, x)
        row = block if mosaic else y
        if hires:
            # anomie, $2105 and $2106: mosaic blocks are 2X dots by X lines, or 2X half lines.
            down = 2 * row + (field if not mosaic else 0) + v if interlace else row + v
            pair = [background_dot(s, layer, 2 * (x + h) + i, down, True) for i in (0, 1)]
            out += [pair[0]] * 2 if mosaic else pair
        else:
            out += [background_dot(s, layer, x + h, row + v, False)] * 2
    return out


def mode7_line(s, layer, y, block):
    """anomie, "Mode 7"."""
    extbg = s.regs[0x2133] >> 6 & 1
    if layer > extbg:
        return [CLEAR] * 512
    mosaic = s.regs[0x2106]
    # anomie, $2106: background 2 goes down by bit 0 and across by bit 1.
    size = (mosaic >> 4) + 1 if mosaic >> layer & 1 else 1
    row = block if mosaic & 1 else y
    select = s.regs[0x211A]
    if select & 2:
        row = 255 - row & 255
    a, b, c, d = (wide(s.m7[k], 16) for k in "abcd")
    cx, cy = wide(s.m7["x"], 13), wide(s.m7["y"], 13)

    def clip(v):
        return v | ~0x3FF if v & 0x2000 else v & 0x3FF

    h = clip(wide(s.m7["h"], 13) - cx)
    v = clip(wide(s.m7["v"], 13) - cy)
    left = (a * h & ~63) + (b * row & ~63) + (b * v & ~63) + (cx << 8)
    top = (c * h & ~63) + (d * row & ~63) + (d * v & ~63) + (cy << 8)
    out = []
    for x in range(256):
        if x % size:
            out += out[-2:]
            continue
        sx = 255 - x if select & 1 else x
        px, py = (left + a * sx) >> 8, (top + c * sx) >> 8
        outside = not (0 <= px < 1024 and 0 <= py < 1024)
        if outside and select >> 6 == 2:
            value = 0
        else:
            name = 0 if outside and select >> 6 == 3 else s.vram[py // 8 % 128 * 128 + px // 8 % 128] & 255
            value = s.vram[name * 64 + py % 8 * 8 + px % 8] >> 8
        out += [(value & 127, 0, value >> 7) if layer else (value, 0, 0)] * 2
    return out


# --- Sprites ----------------------------------------------------------------------------------

SIZES = [((8, 8), (16, 16)), ((8, 8), (32, 32)), ((8, 8), (64, 64)), ((16, 16), (32, 32)),
         ((16, 16), (64, 64)), ((32, 32), (64, 64)), ((16, 32), (32, 64)), ((16, 32), (32, 32))]


def sprite_line(s, y, field):
    """256 of None or (colour index, priority), and the two overflow flags. wiki, Sprites."""
    interlace = s.regs[0x2133] >> 1 & 1
    choice = s.regs[0x2101] >> 5
    start = 0
    if s.regs[0x2103] & 0x80:
        start = (s.regs[0x2102] & 0xFE) >> 1
    seen = []
    for i in range(128):
        n = (start + i) % 128
        x, top, tile, flags = s.oam[n * 4:n * 4 + 4]
        high = s.oam[512 + n // 4] >> (n % 4 * 2) & 3
        x = wide(x | (high & 1) << 8, 9)
        width, height = SIZES[choice][high >> 1]
        if interlace and (width, height) == (16, 32):
            height = 16                             # wiki, Errata
        shown = height // 2 if interlace else height
        row = (y - 1 - top) % 256
        if row < shown and (-width < x or x == -256):
            seen.append((n, x, row, tile, flags, width, height))
    kept = seen[:32]
    slivers = []
    for n, x, row, tile, flags, width, height in reversed(kept):
        if interlace:
            row = 2 * row + field
        if flags & 0x80:
            # wiki, Errata: the halves of a tall sprite turn over separately.
            row = row // width * width + width - 1 - row % width
        for i in range(width // 8):
            left = x + 8 * i
            if -8 < left < 256 or x == -256:
                column = width // 8 - 1 - i if flags & 0x40 else i
                name = (tile & 0xF0) + row // 8 * 16 & 0xF0 | (tile + column) & 15
                slivers.append((left, name, row % 8, flags))
    line = [None] * 256
    base = (s.regs[0x2101] & 7) * 0x2000
    gap = ((s.regs[0x2101] >> 3 & 3) + 1) * 0x1000
    for left, name, row, flags in slivers[:34]:
        at = base + (gap if flags & 1 else 0) + name * 16 + row
        words = s.vram[at & 0x7FFF], s.vram[at + 8 & 0x7FFF]
        for i in range(8):
            bit = i if flags & 0x40 else 7 - i
            value = sum((words[p // 2] >> (bit + 8 * (p & 1)) & 1) << p for p in range(4))
            if value and 0 <= left + i < 256:
                line[left + i] = (128 + (flags >> 1 & 7) * 16 + value, flags >> 4 & 3)
    return line, (len(seen) > 32, len(slivers) > 34)


# --- Windows, priorities and colour math ------------------------------------------------------

def window_line(s, layer):
    """256 of whether the pixel is inside the window of background 0-3, sprites 4 or math 5."""
    select = s.regs[0x2123 + layer // 2] >> (4 * (layer & 1)) & 15
    logic = s.regs[0x212A] >> 2 * layer & 3 if layer < 4 else s.regs[0x212B] >> 2 * (layer - 4) & 3
    out = []
    for x in range(256):
        values = []
        for i in (0, 1):
            if select >> (2 * i + 1) & 1:
                # anomie, $2126: a left edge beyond the right one leaves the window empty.
                within = s.regs[0x2126 + 2 * i] <= x <= s.regs[0x2127 + 2 * i]
                values.append(within ^ bool(select >> 2 * i & 1))
        if len(values) == 2:
            a, b = values
            out.append([a or b, a and b, a != b, a == b][logic])
        else:
            out.append(bool(values and values[0]))
    return out


# Front to back: a background and its priority bit, or S and a sprite's priority.
# anomie, "Backgrounds"; the same at https://wiki.superfamicom.org/backgrounds
ORDER = {
    0: "S3 11 21 S2 10 20 S1 31 41 S0 30 40", 1: "S3 11 21 S2 10 20 S1 31 S0 30",
    "1+": "31 S3 11 21 S2 10 20 S1 S0 30", 7: "S3 S2 S1 10 S0", "7x": "S3 S2 21 S1 10 S0 20",
    6: "S3 11 S2 S1 10 S0",
}
for _mode in (2, 3, 4, 5):
    ORDER[_mode] = "S3 11 S2 21 S1 10 S0 20"


def order(s):
    mode = s.regs[0x2105] & 7
    if mode == 1 and s.regs[0x2105] & 8:
        mode = "1+"
    if mode == 7 and s.regs[0x2133] & 0x40:
        mode = "7x"
    return ORDER[mode].split()


def colour_of(s, layer, dot):
    number, palette, _ = dot
    mode = s.regs[0x2105] & 7
    bits = 8 if mode == 7 else DEPTHS[mode][layer]
    if s.regs[0x2130] & 1 and bits == 8 and layer == 0:
        # anomie, "Direct Color Mode": BBGGGRRR, with the palette bits below.
        return ((number & 7) * 4 + (palette & 1) * 2, (number >> 3 & 7) * 4 + (palette >> 1 & 1) * 2,
                (number >> 6) * 8 + (palette >> 2) * 4)
    first = 0
    if bits < 8:
        first = palette << bits
    if mode == 0:
        first += 32 * layer
    return split(s.cgram[(first + number) & 255])


def split(word):
    return word & 31, word >> 5 & 31, word >> 10 & 31


def screen_line(s, which, layers, windows, sprites, half):
    """The front of the main (0) or sub (1) screen: 256 of (kind, colour). The kind is a bit of
    CGADSUB, or None for sprites that take no part in math."""
    shown, masked = s.regs[0x212C + which], s.regs[0x212E + which]
    ranks = order(s)
    out = []
    for x in range(256):
        for name in ranks:
            level = int(name[1])
            if name[0] == "S":
                if (shown & 16 and sprites[x] and sprites[x][1] == level
                        and not (masked & 16 and windows[4][x])):
                    index = sprites[x][0]
                    out.append((4 if index >= 192 else None, split(s.cgram[index])))
                    break
            else:
                layer = int(name[0]) - 1
                if shown >> layer & 1 and not (masked >> layer & 1 and windows[layer][x]):
                    dot = layers[layer][2 * x + half]
                    if dot[0] and (dot[2] == level or s.regs[0x2105] & 7 == 7 and layer == 0):
                        out.append((layer, colour_of(s, layer, dot)))
                        break
        else:
            out.append((5, split(s.cgram[0])))
    return out


def in_region(choice, inside):
    return [False, not inside, inside, True][choice]


def maths(s, kind, colour, other, other_empty, inside):
    """anomie, "Color Math"; wiki, PPU registers, CGWSEL and CGADSUB."""
    black = in_region(s.regs[0x2130] >> 6, inside)
    if black:
        colour = (0, 0, 0)
    if kind is None or not s.regs[0x2131] >> kind & 1 or in_region(s.regs[0x2130] >> 4 & 3, inside):
        return colour
    out = []
    for a, b in zip(colour, other):
        v = max(a - b, 0) if s.regs[0x2131] & 0x80 else a + b
        if s.regs[0x2131] & 0x40 and not black and not other_empty:
            v //= 2
        out.append(min(v, 31))
    return tuple(out)


def render(scene, field=0, lines=range(1, 225)):
    """The picture as {line: 512 colours of three times 0-31}, and the frame's overflow flags."""
    s = copy.deepcopy(scene)
    picture = {}
    over = [False, False]
    block, left = 1, 0
    for y in range(1, 225):
        for name, value in s.changes.get(y, {}).items():
            s.set(name, value)
        # fullsnes, 2106h: a row of blocks is finished in its old size.
        if left == 0:
            block, left = y, (s.regs[0x2106] >> 4) + 1
        left -= 1
        if s.regs[0x2100] & 0x80:
            picture[y] = [(0, 0, 0)] * 512
            continue
        sprites, flags = sprite_line(s, y, field)
        over = [a or b for a, b in zip(over, flags)]
        if y in lines:
            picture[y] = draw_line(s, y, block, field, sprites)
    return picture, over


def draw_line(s, y, block, field, sprites):
    layers = [background_line(s, i, y, block, field) for i in range(4)]
    windows = [window_line(s, i) for i in range(6)]
    main = screen_line(s, 0, layers, windows, sprites, 1)
    sub = screen_line(s, 1, layers, windows, sprites, 0)
    split_dots = s.regs[0x2105] & 7 in (5, 6) or s.regs[0x2133] & 8
    use_sub = s.regs[0x2130] & 2
    out = []
    for x in range(256):
        kind, colour = main[x]
        empty = bool(use_sub) and sub[x][0] == 5
        other = sub[x][1] if use_sub and not empty else s.fixed
        right = maths(s, kind, colour, other, empty, windows[5][x])
        if not split_dots:
            out += [right, right]
            continue
        # anomie, "Hires math": a dot of the sub screen goes by what happened to the pixel of the
        # main screen before it. What the first one does is not in the documentation.
        if x == 0:
            dot = None
        else:
            was_empty = bool(use_sub) and sub[x - 1][0] == 5
            other = main[x - 1][1] if use_sub and not was_empty else s.fixed
            dot = maths(s, main[x - 1][0], sub[x][1], other, was_empty, windows[5][x - 1])
        out += [dot, right]
    return out
