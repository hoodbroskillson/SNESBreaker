"""Runs test programs and compares their screens with reference pictures.

usage: python3 -I tests/screens.py BINARY ROMS [NAME...]

ROMS is a checkout of https://github.com/PeterLemon/SNES. It is not in this repository. Every ROM
that has a picture of the same name beside it is run, and its screen is compared with the picture
at several moments, since a moving picture was taken at an unknown one. Colours are compared as the
console has them, five bits a channel. A line of the report gives the share of pixels that differ at
the best moment.
"""
import concurrent.futures
import os
import subprocess
import sys
import tempfile

from PIL import Image

MOMENTS = [10, 30, 60, 61, 120, 200, 400, 1000]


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
    if height > 300:
        # Both fields, or every line twice: take the better half.
        halves = [theirs.crop((0, i, width, height - 1 + i)).resize(
            (width, height // 2), Image.NEAREST) for i in (0, 1)]
        return min(difference(ours, half) for half in halves)
    ours = ours.crop((0, 0, 512, height))
    if width == 256:
        ours = ours.resize((256, height), Image.NEAREST)
    a, b = shrink(ours).tobytes(), shrink(theirs).tobytes()
    wrong = sum(a[i:i + 3] != b[i:i + 3] for i in range(0, len(a), 3))
    return wrong * 3 / len(a)


def check(binary, rom, picture):
    theirs = Image.open(picture).convert("RGB")
    best = (2.0, 0)
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "out.png")
        for frames in MOMENTS:
            run = subprocess.run([binary, "run", rom, "--frames", str(frames), "--png", out],
                                 capture_output=True, text=True, timeout=300)
            if run.returncode != 0:
                return f"ERROR {run.stderr.strip()}", 2.0
            best = min(best, (difference(Image.open(out).convert("RGB"), theirs), frames))
            if best[0] == 0:
                break
    return f"{best[0]:8.3%} at frame {best[1]}", best[0]


def main():
    binary, root, wanted = sys.argv[1], sys.argv[2], sys.argv[3:]
    work = [p for p in pairs(root) if not wanted or any(w in p[0] for w in wanted)]
    exact = 0
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        results = pool.map(lambda p: check(binary, *p), work)
        for (rom, _), (text, share) in zip(work, results):
            exact += share == 0
            print(f"{text}  {os.path.relpath(rom, root)}", flush=True)
    print(f"{exact} of {len(work)} screens are the same in every pixel")
    return 0 if exact == len(work) else 1


if __name__ == "__main__":
    sys.exit(main())
