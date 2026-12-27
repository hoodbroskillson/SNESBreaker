"""Tests the sound unit with small programs of our own, by what they read and by what is heard.

usage: python3 -I tests/test_sound.py BINARY [--demos FOLDER] [--rom FILE]... [--only NAME]

Every test is a 32 KiB cartridge that this file assembles: the main processor uploads blocks to the
sound unit by the documented protocol and then notes each byte that the SPC700 program sends back.
What is expected is worked out here from the documents that docs/sound.md names, never from what the
model gave. --demos runs PeterLemon's SPC700 programs (https://github.com/PeterLemon/SNES), --rom
any other cartridge, and both only ask that the sound is there and is not clipped.
"""
import argparse
import array
import cmath
import math
import os
import random
import re
import struct
import subprocess
import sys
import tempfile

NOTES = 0x1000  # where the main processor keeps what it was sent, in work RAM

# The main processor's side. A is 8 bits and X, Y are 16. X walks the table of blocks:
# address, length, bytes; a length of 0 is a jump, and then a byte that says if another upload
# follows once the boot program is back.
LOADER = """
start:  78 18 FB C2 10 E2 20        ; sei; clc; xce; rep #$10; sep #$20
        A2 @@table                  ; ldx #table
ready:  AD 40 21 C9 AA D0 @ready    ; $2140 = $AA?
        AD 41 21 C9 BB D0 @ready    ; $2141 = $BB?
        A9 CC                       ; the first kick
block:  85 00                       ; sta $00
        C2 20 BD 00 00 8D 42 21     ; address to $2142
        BD 02 00 85 02 E2 20        ; length to $02
        E8 E8 E8 E8                 ; inx
        A5 02 05 03 F0 @kick A9 01  ; 0 to jump, 1 for more
kick:   8D 41 21 A5 00 8D 40 21
echo:   CD 40 21 D0 @echo
        A5 02 05 03 F0 @jumped
        A0 00 00                    ; ldy #0
byte:   BD 00 00 8D 41 21 98 8D 40 21
same:   CD 40 21 D0 @same
        E8 C8 C4 02 D0 @byte        ; inx; iny; cpy $02
        98 18 69 22 C9 02 B0 @block ; the next kick is `kick` past the last count, not 0 or 1
        69 02 80 @block
jumped: BD 00 00 F0 @listen E8 80 @ready
listen: A2 00 00 A9 01              ; ldx #0; lda #1
hear:   CD 40 21 D0 @hear
        48 AD 41 21 9D 00 10        ; pha; lda $2141; sta $1000,x
        68 8D 40 21 1A E8 80 @hear  ; pla; sta $2140; inc a; inx
table:
"""


def assemble(text, base):
    """Hex bytes, `name:`, `@name` for a branch and `@@name` for an address."""
    code, labels, near, far = bytearray(), {}, [], []
    for line in text.strip().split("\n"):
        for word in line.split(";")[0].split():
            if word.endswith(":"):
                labels[word[:-1]] = len(code)
            elif word.startswith("@@"):
                far.append((len(code), word[2:]))
                code += b"\0\0"
            elif word.startswith("@"):
                near.append((len(code), word[1:]))
                code.append(0)
            else:
                code.append(int(word, 16))
    for at, name in near:
        distance = labels[name] - at - 1
        assert -128 <= distance < 128, name
        code[at] = distance & 0xFF
    for at, name in far:
        code[at:at + 2] = struct.pack("<H", base + labels[name])
    return bytes(code)


def cartridge(uploads, kick=35):
    """`uploads` is a list of (blocks, entry), and a block is (address, bytes)."""
    table = b""
    for i, (blocks, entry) in enumerate(uploads):
        for address, data in blocks:
            table += struct.pack("<HH", address, len(data)) + data
        table += struct.pack("<HHB", entry, 0, i + 1 < len(uploads))
    rom = bytearray(0x8000)
    code = assemble(LOADER.replace("69 22", f"69 {kick - 1:02X}"), 0x8000) + table
    assert len(code) < 0x7FC0
    rom[:len(code)] = code
    rom[0x7FC0:0x7FD5] = b"SNESBREAKER SOUND    "
    rom[0x7FD5:0x7FDC] = bytes([0x20, 0, 5, 0, 1, 0, 0])
    for vector in range(0x7FE4, 0x8000, 2):
        rom[vector:vector + 2] = b"\x00\x80"
    rom[0x7FDC:0x7FE0] = b"\xFF\xFF\0\0"
    total = sum(rom) & 0xFFFF
    rom[0x7FDC:0x7FE0] = struct.pack("<HH", total ^ 0xFFFF, total)
    return bytes(rom)


class Program:
    """An SPC700 program at $0400. $10 counts what it has sent, $11 is free."""

    def __init__(self):
        self.text = ["8F 00 10 2F @main",
                     "send: C4 F5 AB 10 FA 10 F4",       # mov $f5,a; inc $10; mov $f4,$10
                     "heard: E4 F4 64 10 D0 @heard 6F",  # until the main processor says the same
                     "main:"]
        self.blocks = []
        self.names = 0

    def raw(self, text):
        self.text.append(text)

    def name(self):
        self.names += 1
        return f"l{self.names}"

    def put(self, at, value):
        self.raw(f"8F {value & 0xFF:02X} {at:02X}")

    def dsp(self, *pairs):
        for at, value in pairs:
            self.put(0xF2, at)
            self.put(0xF3, value)

    def send(self, at):
        self.raw(f"E4 {at:02X} 3F @@send")

    def send_dsp(self, at):
        self.put(0xF2, at)
        self.send(0xF3)

    def wait(self, ticks):
        """Waits so many ticks of 128 cycles, 4 samples, on timer 0, and ends just after one."""
        label = self.name()
        self.put(0xF1, 0x80)
        self.put(0xFA, ticks)
        self.put(0xF1, 0x81)
        self.raw(f"{label}: E4 FD F0 @{label}")

    def cycles(self, count):
        self.raw("00 " * (count // 2))

    def rom(self):
        label = self.name()
        code = assemble("\n".join(self.text + [f"{label}: 2F @{label}"]), 0x0400)
        return cartridge([(self.blocks + [(0x0400, code)], 0x0400)])


class Machine:
    def __init__(self, binary):
        self.binary = binary

    def run(self, rom, frames, notes=0, sound=False, extra=()):
        with tempfile.TemporaryDirectory() as folder:
            path, wav = os.path.join(folder, "t.sfc"), os.path.join(folder, "t.wav")
            if isinstance(rom, bytes):
                with open(path, "wb") as file:
                    file.write(rom)
            else:
                path = rom
            words = [self.binary, "run", path, "--frames", str(frames), *extra]
            for i in range(notes):
                words += ["--peek", f"{NOTES + i:X}"]
            if sound:
                words += ["--wav", wav]
            done = subprocess.run(words, capture_output=True, text=True, timeout=300)
            assert done.returncode == 0, done.stderr
            heard = []
            if sound:
                with open(wav, "rb") as file:
                    data = array.array("h", file.read()[44:])
                heard = [data[0::2], data[1::2]]
            return [int(v, 16) for v in re.findall(r"=(\w\w)", done.stdout)], heard, done.stdout


# What the documents say, in Python.

def brr(header, nibbles):
    assert len(nibbles) == 16
    return bytes([header] + [(nibbles[i] & 15) << 4 | nibbles[i + 1] & 15 for i in range(0, 16, 2)])


def clamp(value, low=-32768, high=32767):
    return max(low, min(high, value))


def wrap(value, bits):
    half = 1 << (bits - 1)
    return ((value + half) & ((1 << bits) - 1)) - half


def decoded(blocks):
    """15-bit samples of a string of BRR blocks, by the formulas of anomie's S-DSP document."""
    out, one, two = [], 0, 0
    for at in range(0, len(blocks), 9):
        header = blocks[at]
        shift, kind = header >> 4, header >> 2 & 3
        for byte in blocks[at + 1:at + 9]:
            for nibble in (wrap(byte >> 4, 4), wrap(byte & 15, 4)):
                value = (nibble << shift) >> 1 if shift <= 12 else (-2048 if nibble < 0 else 0)
                if kind == 1:
                    value += one + (-one >> 4)
                elif kind == 2:
                    value += 2 * one + (-3 * one >> 5) - two + (two >> 4)
                elif kind == 3:
                    value += 2 * one + (-13 * one >> 6) - two + (3 * two >> 4)
                value = wrap(clamp(value), 15)
                out.append(value)
                one, two = value, one
    return out


def table():
    """The interpolation table, from the model's source: tools/gen/gauss.py says where it is from."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../crates/apu/src/gauss.rt")
    with open(path) as file:
        text = file.read()
    return [int(v) for v in re.findall(r"-?\d+", text[text.index("= [") + 3:])]


def heard(samples, step, envelope, volume, gauss, count):
    """The left output of one voice at full main volume 127."""
    samples, out = samples + [0] * 8, []
    for n in range(count):
        at = n * step
        i, d = at >> 12, at >> 4 & 255
        a, b, c, e = samples[i:i + 4]
        value = (gauss[255 - d] * a >> 10) + (gauss[511 - d] * b >> 10) + (gauss[256 + d] * c >> 10)
        value = clamp(wrap(value, 16) + (gauss[d] * e >> 10)) & ~1
        value = (value * envelope >> 11) & ~1
        out.append(clamp(wrap(wrap(value * volume >> 7, 16) * 127 >> 7, 16)))
    return out


def spectrum(values):
    """The strongest frequency, in Hz, of a power of two of samples."""
    def fft(x):
        if len(x) == 1:
            return x
        a, b = fft(x[0::2]), fft(x[1::2])
        half = [cmath.exp(-2j * math.pi * k / len(x)) * b[k] for k in range(len(b))]
        return [p + q for p, q in zip(a, half)] + [p - q for p, q in zip(a, half)]
    n = len(values)
    mean = sum(values) / n
    bins = fft([(v - mean) * (0.5 - 0.5 * math.cos(2 * math.pi * i / n)) for i, v in enumerate(values)])
    size = [abs(v) for v in bins[:n // 2]]
    k = max(range(1, n // 2 - 1), key=size.__getitem__)
    shift = (size[k + 1] - size[k - 1]) / (size[k - 1] + size[k] + size[k + 1])
    return (k + shift) * 32000 / n


SINE = [round(7 * math.sin(2 * math.pi * i / 32)) for i in range(32)]
SAMPLES = {
    0: brr(0xC0, SINE[:16]) + brr(0xC3, SINE[16:]),       # 32 samples to a turn, looping
    1: brr(0xC3, [7] * 16),                               # a constant, looping
    2: brr(0xC0, [7] * 16) * 4 + brr(0xC1, [7] * 16),     # five blocks, then silence
}


def instruments(samples=None):
    """The directory at $0200 and samples from $0300 on."""
    directory, data = b"", b""
    for _, sample in sorted((samples or SAMPLES).items()):
        address = 0x0300 + len(data)
        directory += struct.pack("<HH", address, address)
        data += sample
    assert len(data) <= 0x100
    return [(0x0200, directory), (0x0300, data)]


def player(samples=None, flags=0x20):
    p = Program()
    p.blocks = instruments(samples)
    p.dsp((0x6C, flags), (0x5C, 0), (0x4C, 0), (0x5D, 2), (0x0C, 127), (0x1C, 127), (0x2C, 0),
          (0x3C, 0), (0x2D, 0), (0x3D, 0), (0x4D, 0), (0x0D, 0), (0x7D, 0), (0x6D, 0x80))
    return p


def voice(v, source, pitch=0x1000, gain=0x7F, adsr1=0, adsr2=0, left=127, right=127):
    v *= 16
    return ((v, left), (v + 1, right), (v + 2, pitch & 255), (v + 3, pitch >> 8), (v + 4, source),
            (v + 5, adsr1), (v + 6, adsr2), (v + 7, gain))


def near(got, wanted, slack=1):
    assert all(abs(a - b) <= slack for a, b in zip(got, wanted)) and len(got) == len(wanted), \
        f"got {got}, wanted {wanted} within {slack}"


def same(got, wanted):
    assert got == wanted, f"got {got}, wanted {wanted}"


# The tests. Each takes the machine.

def test_upload(m):
    """Blocks of every awkward size, then the jump; and once more after a jump back to $FFC0."""
    chance = random.Random(1)
    sizes = [1, 2, 127, 128, 255, 256, 257, 511, 512, 513, 1000]
    blocks, at = [], 0x1001
    for size in sizes:
        blocks.append((at, bytes(chance.randrange(256) for _ in range(size))))
        at += size + 3
    p = Program()
    for address, data in blocks:
        # s = rotate(s) xor byte, which notices a swap or a gap. asl leaves the top bit in the
        # carry, and adc #0 brings it back.
        loop, step = p.name(), p.name()
        p.put(0x20, address & 255)
        p.put(0x21, address >> 8)
        p.put(0x22, len(data) & 255)
        p.put(0x23, (len(data) + 255) >> 8)
        p.put(0x24, 0)
        p.raw(f"8D 00 {loop}: E4 24 1C 88 00 57 20 C4 24 3A 20 8B 22 D0 @{loop} 8B 23 D0 @{loop}")
        p.send(0x24)
        p.raw("8D 00 F7 20")  # the byte past the block, which nobody wrote
        p.raw("3F @@send")
    code = assemble("\n".join(p.text + ["end: 2F @end"]), 0x0400)
    wanted = []
    for _, data in blocks:
        total = 0
        for byte in data:
            total = ((total << 1 | total >> 7) & 255) ^ byte
        wanted += [total, 0]
    once = (blocks + [(0x0400, code)], 0x0400)
    back = ([(0x0300, bytes([0x5F, 0xC0, 0xFF]))], 0x0300)
    for uploads, kick in (([once], 35), ([once], 2), ([once], 126), ([back, once], 35)):
        same(m.run(cartridge(uploads, kick), 30, len(wanted))[0], wanted)


def test_start_state(m):
    """The boot program leaves page 0 clear but for its pointer, the stack at $EF, IPL on."""
    p = Program()
    p.text.insert(0, "9D D8 30")  # mov x,sp; mov $30,x
    p.send(0x30)
    for at in (0x02, 0x7F, 0xEF):
        p.send(at)
    p.raw("E5 FE FF 3F @@send E5 FF FF 3F @@send")
    p.put(0xF1, 0)                # now $FFFE is RAM, which holds 0 from power-on
    p.raw("E5 FF FF 3F @@send")
    same(m.run(p.rom(), 10, 7)[0], [0xEF, 0, 0, 0, 0xC0, 0xFF, 0])


def test_ports(m):
    """$F1 clears what the main processor wrote, in pairs. RAM lies under the registers."""
    p = Program()
    p.raw("E4 F6 C4 20")          # the entry address is still in ports 2 and 3
    p.send(0x20)
    p.send(0xF7)
    p.put(0xF1, 0xA0)
    p.send(0xF6)
    p.send(0xF7)
    p.raw("E4 F4 C4 21")          # the last count, 4: ports 0 and 1 were left alone
    p.put(0xF1, 0x90)
    p.raw("E4 F4 C4 22")
    p.send(0x21)                  # the main processor writes port 0 again after this
    p.send(0x22)
    same(m.run(p.rom(), 10, 6)[0], [0x00, 0x04, 0, 0, 4, 0])


def test_timers(m):
    p = Program()
    # Five times 8 * 128 cycles of timer 0 hold five times 63 * 16 of timer 2.
    p.wait(1)
    p.put(0xF1, 0x80)
    p.put(0xFA, 8)
    p.put(0xFC, 63)
    p.put(0xF1, 0x85)
    p.put(0x20, 0)
    p.raw("t: E4 FD 60 84 20 C4 20 68 05 90 @t E4 FF C4 21")
    p.send(0x20)
    p.send(0x21)
    # The count has four bits: after 20 ticks of timer 0, timer 2 four times as fast shows 80 & 15.
    p.put(0xF1, 0x80)
    p.put(0xFA, 160)
    p.put(0xFC, 63)
    p.put(0xF1, 0x85)
    p.raw("u: E4 FD F0 @u E4 FF C4 21 E4 FF C4 22")
    p.send(0x21)                  # 20 & 15
    p.send(0x22)                  # reading has cleared it
    # Writing 1 over 1 restarts nothing.
    p.put(0xF1, 0x80)
    p.put(0xFA, 80)
    p.put(0xFC, 63)
    p.put(0xF1, 0x85)
    p.raw("v: E4 FD F0 @v")
    p.put(0xF1, 0x85)
    p.raw("E4 FF C4 21")
    p.send(0x21)
    # Turning off holds the count, and turning on clears it.
    p.wait(1)
    p.put(0xFC, 1)
    p.put(0xF1, 0x84)
    p.cycles(56)
    p.put(0xF1, 0x80)
    p.raw("E4 FF C4 21")
    p.put(0xFC, 1)
    p.put(0xF1, 0x84)
    p.cycles(56)
    p.put(0xF1, 0x80)
    p.put(0xFC, 0)
    p.put(0xF1, 0x84)
    p.raw("E4 FF C4 22")
    p.send(0x21)
    p.send(0x22)
    # Target 0 is 256: 4096 cycles of timer 2, 32 ticks of timer 0.
    p.put(0xF1, 0x80)
    p.put(0xFA, 200)
    p.put(0xFC, 0)
    p.put(0xF1, 0x85)
    p.raw("w: E4 FD F0 @w E4 FF C4 21")
    p.send(0x21)
    # Targets and $F0, $F1 cannot be read.
    for at in (0xF0, 0xF1, 0xFA, 0xFB, 0xFC):
        p.send(at)
    got = m.run(p.rom(), 30, 13)[0]
    same(got[:2], [5, 5])
    same(got[2:4], [4, 0])
    same(got[4], 10)
    near(got[5:6], [4])           # 56 cycles of NOPs and 9 more
    same(got[6], 0)
    same(got[7:], [6, 0, 0, 0, 0, 0])


def test_registers(m):
    p = player()
    p.dsp((0x0A, 0x55), (0x8A, 0x66))
    p.send_dsp(0x0A)              # $8A did not write
    p.send_dsp(0x8A)              # but reads the same
    p.put(0xF2, 0x8A)
    p.send(0xF2)                  # whose top bit does not come back
    same(m.run(p.rom(), 10, 3)[0], [0x55, 0x55, 0x0A])


def test_gain(m):
    """GAIN: a fixed level, and each slope after a known time."""
    p = player()
    p.dsp(*voice(0, 1), (0x4C, 1))
    p.wait(8)
    p.send_dsp(0x08)
    p.send_dsp(0x09)
    p.dsp((0x07, 0x00))
    p.wait(2)
    p.send_dsp(0x08)
    # Rate 20 steps every 24 samples; 128 ticks are 512 samples.
    p.dsp((0x07, 0xC0 | 20))
    p.wait(128)
    p.send_dsp(0x08)
    p.dsp((0x07, 0x40))
    p.wait(2)
    p.dsp((0x07, 0x80 | 20))
    p.wait(128)
    p.send_dsp(0x08)
    p.dsp((0x07, 0x7F))
    p.wait(2)
    p.dsp((0x07, 0xA0 | 24))
    p.wait(128)
    p.send_dsp(0x08)
    # The bent line: from 0 to $600 in 48 steps, then 8 a step. Rate 27 is 5 samples.
    p.dsp((0x07, 0))
    p.wait(2)
    p.dsp((0x07, 0xE0 | 27))
    p.wait(100)                   # 80 steps: 48 of 32 and 32 of 8
    p.send_dsp(0x08)
    p.dsp((0x07, 0xE0))           # rate 0 never steps
    p.wait(255)
    p.send_dsp(0x08)
    got = m.run(p.rom(), 30, 8)[0]
    same(got[0], 0x7F)
    level = heard([7 << 12 >> 1] * 8, 0, 0x7F0, 127, table(), 1)[0]
    near(got[1:2], [level * 128 * 128 // 127 // 127 >> 8])
    same(got[2], 0)
    near(got[3:4], [512 // 24 * 32 >> 4], 2)
    near(got[4:5], [0x400 - 512 // 24 * 32 >> 4], 2)
    fall = 0x7F0
    for _ in range(51):
        fall -= 1
        fall -= fall >> 8
    near(got[5:6], [fall >> 4], 2)
    near(got[6:7], [0x600 + 32 * 8 >> 4], 2)
    same(got[7], got[6])


def test_adsr(m):
    """Attack 15 is there at once, decay stops at the sustain level, key off falls by 8 a sample."""
    p = player()
    p.dsp(*voice(0, 1, adsr1=0x8F, adsr2=0xE0), (0x4C, 1))
    p.wait(5)
    p.send_dsp(0x08)
    p.dsp(*voice(0, 1, adsr1=0xFF, adsr2=0x60), (0x4C, 1))  # decay 7: rate 30; level 3
    p.wait(255)
    p.wait(255)
    p.wait(255)
    p.send_dsp(0x08)
    p.dsp(*voice(0, 1), (0x4C, 1))
    p.wait(10)
    p.dsp((0x5C, 1))
    p.wait(32)                    # 128 samples: 1024 less
    p.send_dsp(0x08)
    p.wait(40)
    p.send_dsp(0x08)
    p.dsp((0x4C, 1))              # with KOFF still set nothing is heard
    p.wait(4)
    p.send_dsp(0x08)
    got = m.run(p.rom(), 30, 5)[0]
    near(got[:1], [0x7F], 0)
    # The next value, $3FF, is what ends the decay, while $400 still stands: rate 0 keeps it.
    near(got[1:2], [0x400 >> 4], 0)
    near(got[2:3], [0x7F0 - 1024 >> 4], 2)
    same(got[3:], [0, 0])


def test_end(m):
    """ENDX: set by an end block, cleared by a write or a key on. Without loop, silence."""
    p = player()
    p.dsp(*voice(0, 2), *voice(1, 1), (0x7C, 0), (0x4C, 3))
    p.wait(5)                     # 20 samples: voice 0 is in its first blocks
    p.raw("8F 7C F2 E4 F3 C4 20 8F 08 F2 E4 F3 C4 21")
    p.wait(25)
    p.raw("8F 7C F2 E4 F3 C4 22 8F 08 F2 E4 F3 C4 23")
    p.wait(4)
    p.dsp((0x5C, 2), (0x7C, 0xFF))
    p.wait(1)
    p.raw("8F 7C F2 E4 F3 C4 24")
    p.wait(20)
    p.raw("8F 7C F2 E4 F3 C4 25") # voices in release go on decoding
    p.dsp((0x5C, 0), *voice(0, 2, pitch=0), (0x4C, 1))
    p.wait(3)
    p.raw("8F 7C F2 E4 F3 C4 26")
    for at in range(0x20, 0x27):
        p.send(at)
    got = m.run(p.rom(), 10, 7)[0]
    same(got[0] & 1, 0)
    same(got[1], 0x7F)
    same(got[2:4], [3, 0])
    same(got[4] & 1, 0)
    same(got[5], 3)
    same(got[6] & 1, 0)


def test_key_on_poll(m):
    """KON is looked at every 64 cycles, and one that has served is cleared 63 cycles later."""
    results = []
    for second in (None, 0, 100, 120):
        p = player()
        p.dsp(*voice(0, 1), *voice(1, 1), (0x7C, 0))
        p.put(0xF2, 0x4C)
        p.wait(4)                 # a tick of timer 0: the next looks are 62 and 126 cycles after it
        if second is None:
            p.put(0xF3, 1)
            p.put(0xF3, 2)        # the first never was looked at
            p.wait(10)
            p.send_dsp(0x08)
            p.send_dsp(0x18)
            results += m.run(p.rom(), 10, 2)[0]
            continue
        p.put(0xF3, 1)            # seen at 62; voice 0's envelope is back by about 230
        if second:
            p.cycles(second)
            p.put(0xF3, 1)
        p.cycles(290 - second)
        p.raw("8F 08 F2 E4 F3 C4 20")
        p.send(0x20)
        results += m.run(p.rom(), 10, 1)[0]
    # A second write 100 cycles on is lost with the first; one after the clearing starts over.
    same(results, [0, 0x7F, 0x7F, 0x7F, 0])


def find(needle, hay):
    """Where `needle` begins in `hay`, exactly."""
    first = needle[0]
    for at in range(len(hay) - len(needle)):
        if hay[at] == first and list(hay[at:at + len(needle)]) == needle:
            return at
    return -1


def test_waveform(m):
    """Random BRR in every filter and shift, at several pitches, equals the documents' formulas."""
    gauss = table()
    chance = random.Random(7)
    for step in (0x1000, 0x0800, 0x0DAD, 0x2345):
        for trial in range(3):
            blocks = brr(0xA0, [chance.randrange(-8, 8) for _ in range(16)])
            for i in range(23):
                shift = chance.choice([13, 15]) if i % 8 == 7 else chance.randrange(6, 13)
                header = shift << 4 | (i & 3) << 2
                blocks += brr(header, [chance.randrange(-8, 8) for _ in range(16)])
            blocks += brr(0xC3, [1] * 16)
            p = player({0: blocks})
            p.dsp(*voice(0, 0, pitch=step, left=100, right=-100 & 255), (0x4C, 1))
            p.wait(200)
            sound = m.run(p.rom(), 20, sound=True)[1]
            count = (len(blocks) // 9 - 2) * 16 * 4096 // step
            wanted = heard(decoded(blocks), step, 0x7F0, 100, gauss, count)
            wanted = wanted[next(i for i, v in enumerate(wanted) if v):]
            assert find(wanted, sound[0]) > 0, f"pitch {step:04X}, trial {trial}: not the same wave"
            quiet = next(i for i, v in enumerate(sound[0]) if v)
            same(sum(map(abs, sound[1][:quiet - 1])), 0)


def test_pitch(m):
    """A sine of 32 samples a turn sounds at pitch / 4096 kHz."""
    for step in (0x1000, 0x0800, 0x1555, 0x3000):
        p = player()
        p.dsp(*voice(0, 0, pitch=step, right=0), (0x4C, 1))
        sound = m.run(p.rom(), 40, sound=True)[1]
        got, wanted = spectrum(sound[0][8000:8000 + 8192]), 1000 * step / 4096
        assert abs(got - wanted) < 1, f"{got:.2f} Hz, wanted {wanted:.2f}"
        same(max(map(abs, sound[1])), 0)
        assert max(sound[0]) > 25000


def test_modulation(m):
    """PMON: voice 1's pitch grows by voice 0's output, / 32 / 1024. Voice 0 cannot be bent."""
    p = player()
    p.dsp(*voice(0, 1, gain=0x40, left=0, right=0), *voice(1, 0, left=100, right=100), (0x2D, 3),
          (0x4C, 3))
    sound = m.run(p.rom(), 40, sound=True)[1]
    constant = heard([7 << 12 >> 1] * 8, 0, 0x400, 128, table(), 1)[0] * 128 // 127
    wanted = 1000 * (4096 + ((constant >> 5) * 4096 >> 10)) / 4096
    got = spectrum(sound[0][8000:8000 + 8192])
    assert abs(got - wanted) < 1, f"{got:.2f} Hz, wanted {wanted:.2f}"


def test_noise(m):
    """At rate 31 each sample is the next state of the 15-bit shift register, from $4000 on."""
    p = player(flags=0x3F)
    p.dsp(*voice(0, 1), (0x3D, 1), (0x4C, 1))
    p.wait(255)
    sound = m.run(p.rom(), 20, sound=True)[1][0]
    state, wave = 0x4000, []
    for _ in range(40000):
        state = state >> 1 | ((state << 14 ^ state << 13) & 0x4000)
        value = (wrap(state << 1, 16) * 0x7F0 >> 11) & ~1
        wave.append(wrap(value * 127 >> 7, 16) * 127 >> 7)
    start = next(i for i, v in enumerate(sound) if v)
    piece = list(sound[start + 10:start + 510])
    assert find(piece, wave) >= 0, "not the documented shift register"
    # Half the time at half the rate.
    p = player(flags=0x3E)
    p.dsp(*voice(0, 1), (0x3D, 1), (0x4C, 1))
    p.wait(255)
    sound = m.run(p.rom(), 20, sound=True)[1][0]
    start = next(i for i, v in enumerate(sound) if v) + 10
    assert find(list(sound[start:start + 500:2]), wave) >= 0
    # FLG bit 6 mutes.
    p = player(flags=0x7F)
    p.dsp(*voice(0, 1), (0x3D, 1), (0x4C, 1))
    p.wait(255)
    same(max(map(abs, m.run(p.rom(), 20, sound=True)[1][0])), 0)


def test_echo(m):
    """The echo comes EDL * 512 samples later, at the FIR's and EVOL's level, and EFB repeats it."""
    for size in (1, 2):
        p = player(flags=0x20)
        # FIR 7 weighs the newest sample. The voice is heard left; its echo only right.
        p.dsp(*((i * 16 + 15, 0) for i in range(7)), (0x7F, 0x40), (0x7D, size), (0x6D, 0x80),
              (0x1C, 0), (0x3C, 0x40), (0x0D, 0x40), (0x4D, 1))
        for _ in range(8):        # EDL waits for the buffer to start over, at first at once
            p.wait(255)
        p.dsp((0x6C, 0))
        for _ in range(8):
            p.wait(255)
        p.dsp(*voice(0, 2, left=64, right=64), (0x4C, 1))
        for _ in range(8):
            p.wait(255)
        left, right = m.run(p.rom(), 80, sound=True)[1]
        loud = next(i for i, v in enumerate(left) if v)
        echo = next(i for i, v in enumerate(right) if v)
        # Written at the end of one sample, read size * 512 samples later.
        near([echo - loud], [size * 512], 1)
        top = max(left)
        wet = top * 128 // 127    # before the main volume
        near([max(right[echo:echo + 200])], [(wet >> 1) // 2], 40)
        second = right[echo + size * 512:echo + size * 512 + 200]
        near([max(second)], [(wet >> 1) // 8], 40)  # a quarter of the first


def test_echo_memory(m):
    """FLG bit 5 guards RAM; EDL 0 uses four bytes at ESA; what is written there is the voice."""
    p = player(flags=0x20)
    for i in range(6):
        p.raw(f"E8 5A C5 {i:02X} 90")
    p.dsp((0x6D, 0x90), (0x4D, 1), *voice(0, 1, left=64, right=0xC0), (0x4C, 1))
    p.wait(20)
    read = "".join(f"E5 {i:02X} 90 C4 {0x20 + i:02X} " for i in range(6))
    p.raw(read)
    for i in range(6):
        p.send(0x20 + i)
    p.dsp((0x6C, 0x00))
    p.wait(4)
    p.raw(read)
    for i in range(6):
        p.send(0x20 + i)
    got = m.run(p.rom(), 10, 12)[0]
    same(got[:6], [0x5A] * 6)
    left, right = struct.unpack("<hh", bytes(got[6:10]))
    top = heard([7 << 12 >> 1] * 8, 0, 0x7F0, 127, table(), 1)[0] * 128 * 128 // 127 // 127
    near([left, right], [top // 2, -top // 2], 3)
    same(got[10:], [0x5A] * 2)


def test_test_register(m):
    """$F0: only with the direct page at 0; it slows the processor and stops the timers."""
    def loop(p, value, at):
        """Counts the passes of a loop in 8 ticks of timer 0 at a speed."""
        label = p.name()
        p.wait(1)
        p.put(0xFA, 8)
        p.put(0xF1, 0x80)
        p.put(0xF1, 0x81)
        p.put(0xF0, value)
        p.raw(f"8D 00 {label}: FC E4 FD F0 @{label}")
        p.put(0xF0, 0x0A)
        p.raw(f"CB {at:02X}")
    p = Program()
    loop(p, 0x0A, 0x20)
    loop(p, 0x1A, 0x21)
    loop(p, 0x4A, 0x22)
    loop(p, 0x5A, 0x23)
    for at in range(0x20, 0x24):
        p.send(at)
    # Timers stand still with bit 0 set or bit 3 clear, and a write in page 1 is lost.
    for value, page in ((0x0B, 0), (0x02, 0), (0x0B, 1)):
        p.wait(1)
        p.put(0xFC, 1)
        p.put(0xF1, 0x84)
        if page:
            p.raw(f"40 E8 {value:02X} C5 F0 00 20")
        else:
            p.put(0xF0, value)
        p.raw("E4 FF")
        p.cycles(80)
        p.raw("E4 FF C4 24")
        p.put(0xF0, 0x0A)
        p.send(0x24)
    # Bit 1 clear guards RAM.
    p.put(0x25, 0x77)
    p.put(0xF0, 0x08)
    p.put(0x25, 0x11)
    p.put(0xF0, 0x0A)
    p.send(0x25)
    got = m.run(p.rom(), 10, 8)[0]
    # inc y, mov a,$fd, beq: 2 + 3 + 4 cycles, of which 6 read RAM, 1 the timer, 2 inside.
    near(got[:4], [1024 / 9, 1024 / 15, 1024 / 12, 1024 / 18], 2.5)
    same(got[4:6], [0, 0])
    near(got[6:7], [5])
    same(got[7], 0x77)


def test_steps(m):
    """The step at which a register is read and its effect shows, against the timing chart.

    GAIN of voices 0 and 7 changes between step 30 of one sample and step 19 of the next. Voice 7
    takes it at step 19 and shows it in ENVX at 25; voice 0 at 30, and at 4 of the next sample:
    11 cycles later. A chip that did a sample at once would show both together.
    """
    first = []
    for at in (0x08, 0x78):
        for delay in range(4, 40):
            p = player()
            p.dsp(*voice(0, 1, gain=0), *voice(7, 1, gain=0), (0x4C, 0x81))
            p.wait(20)
            p.put(0xF2, 0x77)
            p.wait(1)
            p.cycles(82)          # to about cycle 96 after the tick: step 0 of the last sample in 4
            p.put(0xF3, 0x7F)
            p.dsp((0x07, 0x7F))
            p.put(0xF2, at)
            p.raw("E4 00 " * (delay & 1))
            p.cycles(delay - 3 * (delay & 1))
            p.send(0xF3)
            # Programs of one length are uploaded in one time, so all meet the timer alike.
            p.blocks.append((0x0F00, bytes(64 - len(p.text[-2].split()) - len(p.text[-3].split()))))
            if m.run(p.rom(), 6, 1)[0] == [0x7F]:
                first.append(delay)
                break
    same(first[0] - first[1], 11)


def test_savestate(m):
    """A state saved while eight voices, noise and echo run goes on as if nothing had happened."""
    p = player(flags=0x1A)
    p.dsp((0x7D, 1), (0x0D, 0x30), (0x2C, 0x30), (0x3C, 0x30), (0x4D, 0x5A), (0x3D, 0x20),
          (0x2D, 0x44), *((i * 16 + 15, 5 * i + 3) for i in range(8)))
    for v in range(8):
        p.dsp(*voice(v, v % 2, pitch=0x700 + 0x123 * v, left=20, right=20, adsr1=0x8A, adsr2=0x4C))
    p.dsp((0x4C, 0xFF))
    p.wait(255)
    rom = p.rom()
    with tempfile.TemporaryDirectory() as folder:
        for frames in (11, 12, 13):
            state = os.path.join(folder, "state")
            m.run(rom, frames, extra=["--save-state", state])
            resumed = m.run(rom, 7, extra=["--load-state", state, "--hash"])[2]
            same(resumed, m.run(rom, frames + 7, extra=["--hash"])[2])


# Buttons that a program waits for: A for the first song from frame 30, B for the second from 300.
HELD = {"PlayTwoSong.sfc": [0] * 30 + [0x0080] * 5 + [0] * 265 + [0x8000] * 5}


def listen(m, path, frames):
    """How loud it is, how often at the limit, how often it jumps, and the loudness over time."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as movie:
        movie.write("snesbreaker movie 1\n")
        movie.writelines(f"{pad:04X} 0000\n" for pad in HELD.get(os.path.basename(path), []))
        movie.flush()
        left, right = m.run(path, frames, sound=True, extra=["--movie", movie.name])[1]
    both = list(left) + list(right)
    limit = sum(abs(v) >= 32767 for v in both) / len(both)
    loud = []
    for at in range(0, len(left) - 16000, 16000):
        piece = left[at:at + 16000]
        mean = sum(piece) / len(piece)
        loud.append(math.sqrt(sum((v - mean) ** 2 for v in piece) / len(piece)))
    top = max(map(abs, both))
    jumps = sum(abs(a - b) > 24000 for a, b in zip(left, left[1:])) / len(left)
    print(f"      peak {top}, at the limit {limit:.4%}, jumps {jumps:.4%}, half seconds "
          + " ".join(f"{v:.0f}" for v in loud))
    assert top > 1000, "silent"
    assert limit < 0.001, "clipped"
    return loud


def main():
    options = argparse.ArgumentParser()
    options.add_argument("binary")
    options.add_argument("--demos")
    options.add_argument("--rom", action="append", default=[])
    options.add_argument("--only", default="")
    options.add_argument("--frames", type=int, default=600)
    args = options.parse_args()
    machine = Machine(args.binary)
    work = [(name[5:], lambda test=test: test(machine)) for name, test in list(globals().items())
            if name.startswith("test_")]
    roms = list(args.rom)
    if args.demos:
        roms += sorted(os.path.join(folder, name) for folder, _, names in os.walk(args.demos)
                       for name in names if name.endswith(".sfc"))
    work += [(os.path.basename(rom), lambda rom=rom: listen(machine, rom, args.frames)) for rom in roms]
    bad = 0
    for name, test in work:
        if args.only not in name:
            continue
        try:
            test()
            print(f"ok    {name}", flush=True)
        except AssertionError as why:
            bad += 1
            print(f"FAIL  {name}: {why}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
