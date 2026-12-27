"""Runs test programs and compares their screens with reference pictures.

usage: python3 -I tests/screens.py BINARY ROMS [NAME...]

ROMS is a checkout of https://github.com/PeterLemon/SNES. It is not in this repository. Every ROM
that has a picture of the same name beside it is run, and its screen is compared with the picture
at several moments, since a moving picture was taken at an unknown one. Colours are compared as the
console has them, five bits a channel. A line of the report gives the share of pixels that differ at
the best moment. Many of the pictures were taken with an emulator that alters colours to look like
a television's; so a second share counts only pixels that break a one-to-one renaming of colours,
which such a filter cannot explain.
"""
import collections
import concurrent.futures
import os
import subprocess
import sys
import tempfile

from PIL import Image

MOMENTS = [10, 30, 60, 61, 200, 400]
# Programs whose picture was taken at another moment, or after buttons were held from frame 30 on.
AT = {
    "WaveHDMA": [186], "StarWars": [263], "MosaicMode3": [152], "WindowMultiHDMA": [300],
    "InterlaceScroll": [44, 45], "SPC700ADC": [2000], "SPC700AND": [2000], "SPC700DEC": [2000],
    "SPC700EOR": [2000], "SPC700INC": [2000], "SPC700ORA": [2000], "SPC700SBC": [2000],
}
HELD = {"MosaicMode3": 0x0010, "MosaicMode5": 0x0010, "WindowMultiHDMA": 0x0500,
        "InterlaceScroll": 0x0400}
# Differences that were looked into and stand. They are still counted as differences.
KNOWN = {
    "CPUMSC": "the picture was taken after pressing RESET, as its last test asks",
    "InterlaceFont": "not a picture of this ROM: its rows of text stand in other distances than in the "
                     "ROM's tiles, so no scroll could give it",
    "MosaicMode5": "the picture has mosaic blocks half as wide in hi-res; two documents say that ours "
                   "are right (docs/picture.md)",
    "InterlaceMoogle": "not a screenshot: the file is the artwork, GFX/BG.png, with 2404 colours. Our "
                       "screen is in every pixel what the ROM's tiles, map and palette say",
    "LZ77WRAMGFX": "not a screenshot: the same artwork as InterlaceMoogle's",
    "RotZoom": "probably taken after button presses that are not recorded",
}


def pairs(root):
    found = []
    for folder, _, names in os.walk(root):
        pictures = {n[:-4].lower(): n for n in names if n.endswith(".png")}
        for name in names:
            if name.endswith(".sfc") and name[:-4].lower() in pictures:
                found.append((os.path.join(folder, name),
                              os.path.join(folder, pictures[name[:-4].lower()])))
    return sorted(found)


def shrink(picture):
    return picture.point(lambda v: v >> 3)


def difference(ours, theirs):
    """The share of pixels that differ, for a reference of any of the usual sizes."""
    width, height = theirs.size
    if height == 225:
        theirs, height = theirs.crop((0, 1, width, 225)), 224
    if height > 300:
        # Both fields, or every line twice: take the better half.
        halves = [theirs.crop((0, i, width, height - 1 + i)).resize(
            (width, height // 2), Image.NEAREST) for i in (0, 1)]
        return min(difference(ours, half) for half in halves)
    ours = ours.crop((0, 0, 512, height))
    if width == 256:
        ours = ours.resize((256, height), Image.NEAREST)
    a, b = shrink(ours).tobytes(), shrink(theirs).tobytes()
    size = len(a) // 3
    seen = collections.Counter((a[i:i + 3], b[i:i + 3]) for i in range(0, len(a), 3))
    wrong = sum(n for (x, y), n in seen.items() if x != y)
    # Each of our colours stands for the one it meets most often.
    kept = {}
    for (x, _), n in seen.items():
        kept[x] = max(kept.get(x, 0), n)
    return (size - sum(kept.values())) / size, wrong / size


def check(binary, rom, picture):
    theirs = Image.open(picture).convert("RGB")
    best = ((2.0, 2.0), 0)
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "out")
        name = os.path.basename(rom)[:-4]
        moments = AT.get(name, MOMENTS)
        held = os.path.join(folder, "held")
        with open(held, "w") as movie:
            movie.write("snesbreaker movie 1\n" + "0000 0000\n" * 30
                        + f"{HELD.get(name, 0):04X} 0000\n" * 400)
        shots = ["--movie", held] + [word for n in moments for word in ("--shot", str(n))]
        run = subprocess.run([binary, "run", rom, "--frames", str(moments[-1]), "--png", out] + shots,
                             capture_output=True, text=True, timeout=300)
        if run.returncode != 0:
            return f"ERROR {run.stderr.strip()}", (2.0, 2.0)
        for frames in moments:
            shot = Image.open(f"{out}.{frames}.png").convert("RGB")
            best = min(best, (difference(shot, theirs), frames))
            if best[0][1] == 0:
                break
    return f"{best[0][1]:8.3%} {best[0][0]:8.3%} renamed, at frame {best[1]}", best[0]


def main():
    binary, root, wanted = sys.argv[1], sys.argv[2], sys.argv[3:]
    work = [p for p in pairs(root) if not wanted or any(w in p[0] for w in wanted)]
    exact = renamed = 0
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        results = pool.map(lambda p: check(binary, *p), work)
        for (rom, _), (text, share) in zip(work, results):
            exact += share[1] == 0
            renamed += share[0] == 0 and share[1] != 0
            why = KNOWN.get(os.path.basename(rom)[:-4], "") if share[0] else ""
            print(f"{text}  {os.path.relpath(rom, root)}  {why}", flush=True)
    print(f"{exact} of {len(work)} screens are the same in every pixel, and "
          f"{renamed} more but for the reference's colours")
    return 0 if exact + renamed == len(work) else 1


if __name__ == "__main__":
    sys.exit(main())
