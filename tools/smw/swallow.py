"""What Yoshi puts into Mario's item box for each enemy he swallows, read from a ROM of Super Mario World (USA).

    python3 -I tools/smw/swallow.py ROM

An enemy with bit 6 set in the table at 07F4C7 is treated like a mushroom once Yoshi has swallowed it. The game takes its
kind less 74, times 4, plus Mario's power, as the place in two tables of 20 entries: 01C510, what goes into the item
box, and 01C524, what happens to Mario. It doesn't check that the kind is a mushroom's or a flower's, so for
most enemies it reads past the end of both, and takes code for entries. The item box later drops the kind that is
73 more than what is in it. All of these numbers are hexadecimal.

Prints one line for each enemy and power. docs/smw.md says how a movie uses this.
"""
import argparse

GIVES, ITEMS, ACTIONS = 0x07F4C7, 0x01C510, 0x01C524
KINDS, BIT, FIRST, IN_BOX = 0xC9, 0x40, 0x74, 0x73
POWERS = ("small", "big", "cape", "fire")
NAMES = {0x4A: "the goal sphere", 0x80: "a key"}


def main():
    parser = argparse.ArgumentParser(description="Lists what Yoshi puts into the item box for each enemy.")
    parser.add_argument("rom")
    with open(parser.parse_args().rom, "rb") as file:
        rom = file.read()
    rom = rom[len(rom) % 1024:]    # some files have 512 bytes in front

    def byte(address):
        return rom[(address >> 16 & 0x7F) << 15 | address & 0x7FFF]

    for kind in range(KINDS):
        if not byte(GIVES + kind) & BIT:
            continue
        for power, name in enumerate(POWERS):
            place = (kind - FIRST) * 4 + power & 0xFF
            item, action = byte(ITEMS + place), byte(ACTIONS + place)
            drops = (item + IN_BOX) & 0xFF
            what = f"{item:02X}, drops {drops:02X} {NAMES.get(drops, '')}".rstrip() if item else "as it was"
            print(f"{kind:02X} {name:5}  box {what}; action {action:02X}")


if __name__ == "__main__":
    main()
