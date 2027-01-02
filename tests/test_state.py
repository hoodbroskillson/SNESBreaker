#!/usr/bin/env python3
"""Checks savestates in three ways.

    python3 -I tests/test_state.py [STATECHECK [ROM...]]

1. Every field of every struct that makes up the console is named in the state.rt that saves it, or
   listed below with the reason why it need not be. A search takes two states with equal bytes for
   one, so a forgotten field could make it claim something false.
2. The files that tools/gen/state.py writes are up to date.
3. With STATECHECK (`make statecheck`), consoles that load a state go on as the one it was saved
   from: with tests/asm/state.s, if ca65 is there to assemble it, and with each ROM given.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Struct, where it is, and the files that have to name its fields.
STRUCTS = [
    ("Snes", "crates/snes/src/lib.rt", "crates/snes/src/state.rt"),
    ("Channel", "crates/snes/src/dma.rt", "crates/snes/src/state.rt"),
    ("Cpu", "crates/cpu/src/lib.rt", "crates/cpu/src/state.rt"),
    ("Apu", "crates/apu/src/lib.rt", "crates/apu/src/state.rt"),
    ("Timer", "crates/apu/src/lib.rt", "crates/apu/src/state.rt"),
    ("Dsp", "crates/apu/src/dsp.rt", "crates/apu/src/state.rt"),
    ("Voice", "crates/apu/src/voice.rt", "crates/apu/src/state.rt"),
    ("Spc", "crates/spc/src/lib.rt", "crates/spc/src/state.rt"),
    ("Ppu", "crates/ppu/src/lib.rt", "crates/ppu/src/state.rt"),
    ("Layer", "crates/ppu/src/lib.rt", "crates/ppu/src/state.rt"),
    ("Matrix", "crates/ppu/src/lib.rt", "crates/ppu/src/state.rt"),
    ("Cart", "crates/cart/src/lib.rt", "crates/snes/src/state.rt"),
]
CONSOLE = "crates/snes/src/state.rt saves it"
LEFT_OUT = {
    ("Snes", "pads"): "each step begins by setting it",
    ("Snes", "taps"): "each step begins by setting it",
    ("Apu", "ram"): CONSOLE,
    ("Apu", "ipl"): "an input of the model, which never changes",
    ("Ppu", "vram"): CONSOLE,
    ("Ppu", "pal"): CONSOLE,
    ("Cart", "rom"): "an input of the model, which never changes",
    ("Cart", "board"): "comes with the ROM and never changes",
}
# Structs in these crates that are no part of the console's state.
NOT_STATE = {
    "Bytes", "Reader",  # crates/codec: memories save themselves whole
    "PowerOn", "Input", "Output", "Moment", "Header", "Pins", "Lines", "Sample", "Setup", "Video", "Front", "Dot", "Sprite",
    "Run",  # a cache inside Video, which holds the picture and is output
    "Leaper", "Reading", "Turn",  # crates/snes/src/leap.rt: whether to try a leap, and what it reads on the way
    "Sizes",  # worked out from the registers while a line is drawn
}


def without_comments(text):
    return re.sub(r"//.*", "", text)


def structs(path):
    text = without_comments((ROOT / path).read_text())
    for found in re.finditer(r"\bstruct (\w+)(?:<[^>]*>)?\s*\{(.*?)\n\}", text, re.S):
        body = re.sub(r"ghost \w+:.*", "", found[2])
        yield found[1], re.findall(r"^\s*(?:pub(?:\(\w+\))? )?(\w+):", body, re.M)


def functions(text, start):
    """The bodies of the functions whose names begin with `start`."""
    parts = re.split(r"\n(?=(?:pub )?fn )", text)
    return "\n".join(p for p in parts if re.match(rf"\s*(?:pub )?fn (?:{start})", p))


def check_fields():
    wrong = []
    known = {name for name, _, _ in STRUCTS}
    for path in sorted((ROOT / "crates").glob("*/src/*.rt")):
        for name, _ in structs(path.relative_to(ROOT)):
            if name not in known and name not in NOT_STATE and not {"search", "bound"} & set(path.parts):
                wrong.append(f"{path.relative_to(ROOT)}: is struct {name} part of the state? Say so in {Path(__file__).name}")
    used = set()
    for name, where, by in STRUCTS:
        fields = dict(structs(where)).get(name)
        if not fields:
            wrong.append(f"{where}: no struct {name}")
            continue
        text = without_comments((ROOT / by).read_text())
        for field in fields:
            if (name, field) in LEFT_OUT:
                used.add((name, field))
                continue
            for kind, start in ("saved", "save|write"), ("loaded", "load"):
                if not re.search(rf"\b{field}\b", functions(text, start)):
                    wrong.append(f"{name}.{field} ({where}) is not {kind} in {by}")
    wrong += [f"LEFT_OUT names {s}.{f}, which is gone" for s, f in LEFT_OUT if (s, f) not in used]
    return wrong


def run(binary, rom, *numbers):
    done = subprocess.run([binary, str(rom), *map(str, numbers)], capture_output=True, text=True)
    print(f"{Path(rom).name} {' '.join(map(str, numbers))}: {done.stdout.strip()}")
    return [] if done.returncode == 0 else [f"statecheck failed on {rom}"]


def main():
    wrong = check_fields()
    made = subprocess.run([sys.executable, str(ROOT / "tools/gen/state.py"), "--check"], capture_output=True, text=True)
    wrong += made.stdout.split("\n")[:-1]
    if (ROOT / "src/boot.rt").read_bytes() != (ROOT / "tools/statecheck/src/boot.rt").read_bytes():
        wrong.append("tools/statecheck/src/boot.rt is not a copy of src/boot.rt")
    if len(sys.argv) > 1:
        binary = sys.argv[1]
        if shutil.which("ca65"):
            with tempfile.TemporaryDirectory() as folder:
                source = ROOT / "tests/asm"
                subprocess.run(["ca65", source / "state.s", "-o", f"{folder}/state.o"], check=True)
                subprocess.run(["ld65", "-C", source / "state.cfg", "-o", f"{folder}/state.sfc", f"{folder}/state.o"], check=True)
                rom = f"{folder}/state.sfc"
                wrong += run(binary, rom, 40, 13, 200, 9000)
                wrong += run(binary, rom, 20, 17, 200, 6000, 1)
        else:
            print("no ca65: tests/asm/state.s was not run")
        for rom in sys.argv[2:]:
            wrong += run(binary, rom, 60, 101, 500, 2000)
    for line in wrong:
        print(line)
    print("FAILED" if wrong else "ok")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
