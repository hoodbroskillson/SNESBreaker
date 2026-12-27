#!/usr/bin/env python3
"""A movie that loads a program into Super Mario World through the controllers and starts it.

    python3 -I tools/smw/ace.py PROGRAM MOVIE [--idle FRAMES]

PROGRAM is copied to $7F0000 and entered there in native mode, with 8-bit A, X and Y, interrupts off
and the data bank 0. MOVIE is written, for `snesbreaker run --movie`; --idle adds frames without
buttons at its end. docs/ace.md says how the controllers' words come to be run.
"""
import argparse
import os

GLITCH = 3923  # so many frames of credits.sbm: up to the first one whose words are run
LOADER = 0x0B00  # work RAM that the game does not touch in the meantime
SYNC = bytes.fromhex("6410 CB 80F8")  # stz $10; wai; bra $4218


def loader(length):
    """Four words a frame. It asks for no interrupts, only for the automatic reading."""
    code = bytes.fromhex(
        "78"          # sei
        "A901 8D0042" # lda #$01; sta $4200
        "C210"        # rep #$10
        "A20000"      # ldx #0
        "E220"        # frame: sep #$20
        "AD1242 4A 90FA"  # wait until the reading begins
        "AD1242 4A B0FA"  # and until it ends
        "C220")       # rep #$20
    frame = code.index(bytes.fromhex("E220AD"))
    for word in range(4):
        code += bytes([0xAD, 0x18 + 2 * word, 0x42]) + bytes.fromhex("9F00007F E8E8")  # lda; sta $7F0000,x; inx x2
    code += b"\xE0" + length.to_bytes(2, "little")  # cpx #length
    code += bytes([0x90, (frame - len(code) - 2) & 0xFF])  # bcc frame
    return code + bytes.fromhex("E230 5C00007F")  # sep #$30; jml $7F0000


def line(eight):
    return " ".join(f"{eight[i] | eight[i + 1] << 8:04X}" for i in range(0, 8, 2))


def frames(program):
    """The words of every frame after the glitch."""
    steps = [bytes.fromhex("D80BAB")]  # cld; phd; plb
    code = loader(-(-len(program) // 8) * 8)
    held = None
    for i, byte in enumerate(code):
        if byte != held:
            steps.append(bytes([0xA9, byte, 0xEA]))  # lda #byte; nop
            held = byte
        steps.append(b"\x8D" + (LOADER + i).to_bytes(2, "little"))  # sta LOADER+i
    out = [step + SYNC for step in steps]
    out.append(b"\x4C" + LOADER.to_bytes(2, "little") + SYNC)  # jmp LOADER
    out += [program[i:i + 8].ljust(8, b"\0") for i in range(0, len(program), 8)]
    return [line(eight) for eight in out]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("program")
    parser.add_argument("movie")
    parser.add_argument("--idle", type=int, default=0)
    given = parser.parse_args()
    with open(given.program, "rb") as file:
        program = file.read()
    if not 0 < len(program) <= 0xFFF8:
        parser.error("the program must fit into bank $7F, eight bytes a frame")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "credits.sbm")) as file:
        opening = file.read().splitlines()[:1 + GLITCH]
    lines = opening + frames(program) + ["0000 0000 0000 0000"] * given.idle
    with open(given.movie, "w") as file:
        file.write("\n".join(lines) + "\n")
    print(len(lines) - 1 - given.idle, "frames until the program is loaded")


if __name__ == "__main__":
    main()
