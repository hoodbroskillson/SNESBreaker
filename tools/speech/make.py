"""Builds the podcast: payload.bin, which runs at $7F0000, and a cartridge that does nothing but start it.

usage: python3 tools/speech/make.py OUTPUT_FOLDER [--marks FILE]

Needs ca65 and ld65 (cc65) and the Python package cmudict. No sound is made here: the output holds the
script as numbers of speech sounds with lengths and pitches, and the program that speaks them.
"""
import argparse
import json
import os
import re
import subprocess
import textwrap

import voice

HERE = os.path.dirname(os.path.abspath(__file__))
SPEAKERS = {"M": voice.MARIO, "L": voice.LUIGI}
MOODS = {"happy": (1.04, 1.08, 1.25), "calm": (1.08, 1.0, 1.0), "flat": (1.12, 0.95, 0.7)}  # pace, height, width
SILENCE = voice.NAMES.index("SIL")

# five columns a letter, the lowest bit on top, from the space to ~
FONT = """0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649552250 0005030000 001C224100
0041221C00 14083E0814 08083E0808 0050300000 0808080808 0060600000 2010080402 3E5149453E 00427F4000
4261514946 2141454B31 1814127F10 2745454539 3C4A494930 0171090503 3649494936 064949291E 0036360000
0056360000 0814224100 1414141414 0041221408 0201510906 324979413E 7E1111117E 7F49494936 3E41414122
7F4141221C 7F49494941 7F09090901 3E4149497A 7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040
7F020C027F 7F0408107F 3E4141413E 7F09090906 3E4151215E 7F09192946 4649494931 01017F0101 3F4040403F
1F2040201F 3F4038403F 6314081463 0708700807 6151494543 007F414100 0204081020 0041417F00 0402010204
4040404040 0001020400 2054545478 7F48444438 3844444420 384444487F 3854545418 087E090102 0C5252523E
7F08040478 00447D4000 2040443D00 7F10284400 00417F4000 7C04180478 7C08040478 3844444438 7C14141408
081414187C 7C08040408 4854545420 043F444020 3C4040207C 1C2040201C 3C4030403C 4428102844 0C5050503C
4464544C44 0008364100 00007F0000 0041360800 1008081008""".split()

FACES = {
    "mario": """................ .....HHHHHH..... ...HHHWWWWHHH... ..HHHHWHHWHHHH.. ..hhhhhhhhhhhh.. .hhhhhhhhhhhhhh.
                ..DSSSSSSSSSSD.. ..DSWBSSSSBWSD.. .SSSWBSNNSBWSSS. .SSSSSNNNNSSSSS. ..SDDDNNNNDDDS.. ..DDDDDDDDDDDD..
                ..SDDSUUUUSDDS.. ...SSSLLLLSSS... ....HHOHHOHH....""",
    "luigi": """.....GGGGGG..... ....GGWWWWGG.... ...GGGWGGWGGG... ...gggggggggg... ..gggggggggggg.. ...DSSSSSSSSD...
                ...DSWBSSBWSD... ...SSWBSSBWSS... ...SSSSNNSSSS... ...SSDDNNDDSS... ...SDDDDDDDDS... ....SSSSSSSS....
                ....SSUUUUSS.... .....SLLLLS..... ....GGOGGOGG....""",
}
CELLS = {".": 0, "H": 1, "h": 2, "S": 3, "N": 5, "D": 6, "W": 7, "B": 9, "O": 10, "G": 13, "g": 14, "U": 0x20, "L": 0x21}
SKY = (24, 32, 72)
PAINT = [(216, 40, 32), (152, 16, 24), (248, 192, 144), (232, 152, 104), (72, 40, 24), (248, 248, 248),
         (40, 96, 216), (40, 64, 192), (96, 8, 24), (48, 176, 64), (16, 112, 40), SKY]


def colour(rgb):
    return sum(c >> 3 << 5 * i for i, c in enumerate(rgb))


def colours():
    table = [0] * 64
    for i, ink in enumerate([(248, 248, 248), (255, 176, 160), (168, 240, 168), (248, 216, 88)]):
        table[i * 4 + 1] = colour(ink)
    table[0] = colour(SKY)
    for i, rgb in enumerate(PAINT):
        dark = [(c * 2 + s * 3) // 5 for c, s in zip(rgb, SKY)]
        table[32 + i // 3 * 4 + 1 + i % 3] = colour(rgb)
        table[48 + i // 3 * 4 + 1 + i % 3] = colour(dark)
    return b"".join(c.to_bytes(2, "little") for c in table)


def font():
    out = bytearray()
    for letter in FONT:
        columns = bytes.fromhex(letter)
        out += bytes(sum((columns[x] >> y & 1) << 6 - x for x in range(5)) for y in range(8))
    return bytes(out + bytes(8))


def sentences(text):
    return re.findall(r"\S.*?[.?!](?=\s+[A-Z0-9]|\s*$)", text)


def tune(notes, speaker):
    """Sung, without words: (sound, Hz, ms)."""
    out = bytearray()
    for sound, hertz, ms in notes:
        period = max(40, min(255, round(16000 / hertz)))
        d = voice.NAMES.index("DC")
        out += bytes([d, 10, period, voice.NAMES.index(sound), max(1, round(ms / 4) - 10), period])
    return bytes(out)


C, D, E, F, G, A, B, C2 = 131, 147, 165, 175, 196, 220, 247, 262
OPENING = [("M", [("AA0", E, 190), ("AA0", G, 190), ("AA0", C2, 380), ("AA0", A, 190), ("AA0", G, 380)]),
           ("L", [("AO0", F, 190), ("AO0", A, 190), ("AO0", D * 2, 380), ("AO0", B, 190), ("AO0", G, 380)]),
           ("M", [("AA0", C2, 190), ("AA0", B, 190), ("AA0", A, 190), ("AA0", F, 190), ("AA0", D, 190), ("AA0", G, 190)]),
           ("L", [("UW0", C2, 760)])]
BREAK = [("M", [("AA0", G, 150), ("AA0", A, 150)]), ("L", [("AO0", C2, 300)])]


def script():
    """The stream, the captions, and for each caption its speaker, its words and its first and last second."""
    stream, captions, marks, steps = bytearray(), [], [], 0

    def put(data):
        nonlocal steps
        stream.extend(data)
        steps += sum(data[1::3])

    def sing(parts):
        for who, notes in parts:
            stream.append(0x80 + (who == "L"))
            put(tune(notes, SPEAKERS[who]))
        put(bytes([SILENCE, 110, 130]))

    captions.append("The merits of\nSuper Mario Bros.")
    put(bytes([SILENCE, 100, 130]))
    sing(OPENING)
    for line in open(os.path.join(HERE, "podcast.txt")):
        line = line.strip()
        if not line or line[0] == "#":
            continue
        if line == "-":
            put(bytes([SILENCE, 80, 130]))
            sing(BREAK)
            continue
        parts = [p.strip() for p in line.split("|")]
        who, mood = parts[0].split()
        shown, spoken = sentences(parts[1]), sentences(parts[-1])
        assert len(shown) == len(spoken), (shown, spoken)
        stream.append(0x80 + (who == "L"))
        for show, say in zip(shown, spoken):
            stream.append(0xFE)
            rows = textwrap.wrap(show, 30)
            assert len(rows) <= 5, show
            captions.append("\n".join(rows))
            start = steps
            put(voice.speak(say, SPEAKERS[who], *MOODS[mood]))
            marks.append((who, say, start * 0.004, steps * 0.004))
        put(bytes([SILENCE, 45, 130]))
    captions.append("Every voice was made live by\nthe SNES sound chip.\nAn unofficial fan parody.")
    stream.append(0xFE)
    put(bytes([SILENCE, 250, 130]))
    assert len(captions) < 255
    return bytes(stream), captions, marks, steps * 0.004


def data(stream, captions):
    text, places = bytearray(), []
    for c in captions:
        places.append(len(text))
        text += c.encode("ascii") + b"\0"
    sheet = lambda b: "\n".join("        .byte " + ",".join(map(str, b[i:i + 32])) for i in range(0, len(b), 32))
    face = lambda name: bytes(CELLS[c] for c in "".join(FACES[name].split()))
    out = [f"LINES = {len(captions)}", "colours:", sheet(colours()), "coloursend:", "font:", sheet(font()), "fontend:",
           "title:", sheet(b"       TWO LIVES LEFT\0"), "mario:", sheet(face("mario")), "luigi:",
           sheet(face("luigi")), "places:", "\n".join(f"        .word .loword(words + {p})" for p in places),
           "words:", sheet(text), "sound:", sheet(voice.image(stream)), "soundend:", ""]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--marks", help="write who says what, and when, as JSON")
    args = parser.parse_args()
    folder = os.path.abspath(args.folder)
    os.makedirs(folder, exist_ok=True)
    stream, captions, marks, seconds = script()
    with open(os.path.join(folder, "data.inc"), "w") as f:
        f.write(data(stream, captions))
    run = lambda *a: subprocess.run(a, check=True, cwd=folder)
    for name, config, output in (("player", "flat", "payload.bin"), ("cart", "cart", "podcast.sfc")):
        run("ca65", "-I", folder, "--bin-include-dir", folder, "-o", name + ".o", os.path.join(HERE, name + ".s"))
        run("ld65", "-C", os.path.join(HERE, config + ".cfg"), "-o", output, name + ".o")
    if args.marks:
        with open(args.marks, "w") as f:
            json.dump(marks, f)
    size = os.path.getsize(os.path.join(folder, "payload.bin"))
    print(f"{size} bytes of payload, {len(stream)} of them the script's sounds; {len(captions)} captions; {seconds:.0f} s")


if __name__ == "__main__":
    main()
