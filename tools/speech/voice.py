"""Turns English text into the bytes that driver.asm speaks.

Words become ARPAbet sounds with the CMU Pronouncing Dictionary (pip install cmudict) and the list
EXTRA; sounds become steps of resonance frequencies and loudness by the tables below. The resonances
of the vowels are the averages that Peterson and Barney measured in 1952, a little adjusted.
"""
import math
import os
import random
import re

import brr
import spcasm

HERE = os.path.dirname(os.path.abspath(__file__))
STEP = 4.0  # ms

# name: F1 F2 F3, loudness 0..1, ms when stressed. A pair is a glide.
VOWELS = {
    "IY": [(280, 2280, 2950)], "IH": [(400, 1960, 2560)], "EH": [(550, 1800, 2500)],
    "AE": [(680, 1700, 2430)], "AA": [(730, 1100, 2450)], "AO": [(590, 880, 2420)],
    "UH": [(450, 1050, 2260)], "UW": [(320, 1050, 2250)], "AH": [(640, 1200, 2420)],
    "AX": [(500, 1420, 2420)], "ER": [(480, 1320, 1680)],
    "EY": [(480, 1900, 2530), (320, 2200, 2750)], "AY": [(730, 1180, 2450), (380, 2050, 2600)],
    "OW": [(540, 1020, 2350), (370, 820, 2300)], "AW": [(730, 1280, 2430), (420, 900, 2300)],
    "OY": [(540, 850, 2400), (370, 1980, 2500)],
}
LENGTH = dict(IY=130, IH=95, EH=110, AE=145, AA=145, AO=150, UH=95, UW=130, AH=100, AX=60, ER=140, EY=150,
              AY=175, OW=155, AW=185, OY=205, S=105, SH=105, F=95, TH=90, Z=78, ZH=75, V=60, DH=46, M=70, N=62,
              NG=75, L=65, R=65, W=65, Y=58)
# name: F1 F2 F3, A1 A2 A3 A4 of 127, noise of 127, noise centre in Hz, which noise,
# how fast the resonances, the loudness and the noise get there (of 255)
NARROW, WIDE = 1, 2
OTHERS = {
    "SIL": (500, 1500, 2500, 0, 0, 0, 0, 0, 0, None, 20, 120, 150),
    "L": (360, 1100, 2700, 50, 16, 7, 4, 0, 0, None, 60, 90, 150),
    "LX": (430, 800, 2650, 52, 18, 5, 3, 0, 0, None, 40, 90, 150),
    "R": (330, 1100, 1480, 50, 22, 16, 3, 0, 0, None, 50, 90, 150),
    "W": (300, 640, 2200, 52, 16, 3, 2, 0, 0, None, 55, 90, 150),
    "Y": (260, 2250, 3000, 46, 12, 9, 6, 0, 0, None, 55, 90, 150),
    "M": (270, 1000, 2200, 46, 5, 3, 2, 0, 0, None, 90, 170, 150),
    "N": (270, 1650, 2550, 46, 6, 4, 3, 0, 0, None, 90, 170, 150),
    "NG": (270, 2150, 2650, 46, 6, 4, 3, 0, 0, None, 90, 170, 150),
    "S": (320, 1650, 2600, 0, 0, 0, 0, 46, 6000, NARROW, 90, 150, 110),
    "SH": (320, 1850, 2500, 0, 0, 0, 0, 56, 3000, NARROW, 90, 150, 110),
    "F": (320, 1000, 2250, 0, 0, 0, 0, 17, 5200, WIDE, 90, 150, 110),
    "TH": (320, 1350, 2550, 0, 0, 0, 0, 16, 6400, WIDE, 90, 150, 110),
    "Z": (270, 1650, 2600, 26, 4, 2, 1, 30, 6000, NARROW, 90, 150, 110),
    "ZH": (270, 1850, 2500, 26, 4, 2, 1, 34, 3000, NARROW, 90, 150, 110),
    "V": (270, 1000, 2250, 34, 7, 3, 1, 9, 5200, WIDE, 90, 150, 110),
    "DH": (290, 1350, 2550, 36, 7, 4, 2, 8, 6400, WIDE, 90, 150, 110),
    "HHF": (420, 2050, 2650, 0, 5, 3, 1, 30, 2300, NARROW, 90, 150, 110),
    "HHM": (520, 1400, 2450, 0, 5, 3, 1, 30, 1500, NARROW, 90, 150, 110),
    "HHB": (480, 950, 2350, 0, 5, 3, 1, 30, 1000, NARROW, 90, 150, 110),
    "DX": (300, 1700, 2600, 26, 6, 3, 1, 5, 4500, WIDE, 120, 200, 200),
    # closures, silent or with a hum, and bursts, by the place in the mouth
    "PC": (300, 850, 2150, 0, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "TC": (300, 1750, 2650, 0, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "KCF": (290, 2250, 2700, 0, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "KCB": (290, 1250, 2150, 0, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "BC": (200, 850, 2150, 22, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "DC": (200, 1750, 2650, 22, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "GCF": (200, 2250, 2700, 22, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "GCB": (200, 1250, 2150, 22, 0, 0, 0, 0, 0, None, 120, 230, 230),
    "PB": (300, 850, 2150, 0, 0, 0, 0, 36, 1100, WIDE, 120, 230, 255),
    "TB": (300, 1750, 2650, 0, 0, 0, 0, 54, 4600, NARROW, 120, 230, 255),
    "KBF": (290, 2250, 2700, 0, 0, 0, 0, 56, 2500, NARROW, 120, 230, 255),
    "KBB": (290, 1250, 2150, 0, 0, 0, 0, 56, 1400, NARROW, 120, 230, 255),
}
STOPS = {"P": ("PC", "PB"), "T": ("TC", "TB"), "K": ("KC", "KB"), "B": ("BC", "PB"), "D": ("DC", "TB"),
         "G": ("GC", "KB")}
VOICELESS = {"P", "T", "K", "F", "TH", "S", "SH", "CH", "HH"}
NAMES = [f"{v}{i}" for v, parts in VOWELS.items() for i in range(len(parts))] + list(OTHERS)

EXTRA = {
    "goomba": "G UW1 M B AH0", "goombas": "G UW1 M B AH0 Z", "miyamoto": "M IY2 Y AH0 M OW1 T OW0",
    "shigeru": "SH IH0 G EH1 R UW0", "niftski": "N IH1 F T S K IY0", "koji": "K OW1 JH IY0",
    "kondo": "K AA1 N D OW0", "luigi": "L UW0 IY1 JH IY0", "mario": "M AA1 R IY0 OW0", "bros": "B R OW1 Z",
    "nes": "EH1 N IY1 EH1 S", "bonk": "B AA1 NG K", "a": "AH0", "the": "DH AH0", "to": "T AH0", "and": "AE0 N D",
    "of": "AH0 V", "for": "F ER0", "you": "Y UW0", "your": "Y AO0 R", "i": "AY1", "that": "DH AE1 T",
    "it": "IH0 T", "is": "IH0 Z", "in": "IH0 N", "on": "AA0 N", "or": "AO0 R", "are": "AA0 R", "was": "W AH0 Z",
    "at": "AE0 T", "we": "W IY0", "he": "HH IY0", "there": "DH EH1 R", "read": "R EH1 D", "live": "L AY1 V",
    "lives": "L AY1 V Z", "buzzy": "B AH1 Z IY0", "oh": "OW1", "ugh": "AH1 G", "wait": "W EY1 T",
    "warp": "W AO1 R P",
}
WEAK = set("a the to and of for you your it is in on or are was at we he that there i'm it's you're this than "
           "from with as him they them if so but be i my me his she can".split())


def _band(f):
    return 60 + f * 0.04


def _loud(parts, f4):
    """How strong each resonance of a row of them is, from the partial fractions of the whole row."""
    f = list(parts) + [f4, 4500]
    out = []
    for i in range(4):
        a = 1.0
        for j in range(5):
            if j != i:
                a *= f[j] ** 2 / abs(complex(f[j] ** 2 - f[i] ** 2, f[i] * _band(f[j])))
        out.append(a * (f[i] / 500) ** 0.75)  # brighter than life, to be clear through a small speaker
    k = 92 / sum(out) * (sum(out) / 4) ** 0.12
    return [min(127, a * k) for a in out]


class Speaker:
    def __init__(self, name, hertz, throat, f4, left, right, lift=(1, 1, 1, 1)):
        self.name, self.hertz, self.throat, self.f4 = name, hertz, throat, f4
        self.left, self.right, self.lift = left, right, lift

    def rows(self):
        """The table `sounds`: 14 bytes for each of NAMES."""
        out = bytearray()
        scale = lambda f: min(255, round(f * self.throat / 15.625))
        for vowel, parts in VOWELS.items():
            for i, part in enumerate(parts):
                loud = [a * k for a, k in zip(_loud(part, self.f4), self.lift)]
                if vowel == "AX":
                    loud = [a * 0.85 for a in loud]
                out += bytes([*map(scale, part), *(round(min(127, a)) for a in loud), 0])
                out += bytes([24 if i else 48, 90, 160, 0, 0, 255])
        for f1, f2, f3, a1, a2, a3, a4, hiss, centre, which, rf, ra, rn in OTHERS.values():
            loud = [round(min(127, a * k)) for a, k in zip((a1, a2, a3, a4), self.lift)]
            pitch = min(0x3FFF, round(centre * self.throat / 6000 * 4096))
            out += bytes([scale(f1), scale(f2), scale(f3), *loud, hiss, rf, ra, rn, pitch >> 8, pitch & 255])
            out.append(255 if which is None else which)
        return bytes(out)

    def bytes(self):
        pitch = round(self.f4 * self.throat * 2.048)
        return bytes([self.left, self.right, pitch & 255, pitch >> 8])


MARIO = Speaker("Mario", 118, 0.97, 3300, 255, 170)
LUIGI = Speaker("Luigi", 152, 1.09, 3400, 170, 255, (0.85, 1.1, 1.25, 1.2))


def pronounce(word, _cache={}):
    if not _cache:
        import cmudict
        _cache.update(cmudict.dict())
    word = word.lower()
    if word in EXTRA:
        return EXTRA[word].split()
    if word in _cache:
        return list(_cache[word][0])
    raise KeyError(f"no pronunciation for {word!r}: add it to EXTRA")


def front(sound):
    """Whether the tongue is forward: 2 front, 1 middle, 0 back."""
    f2 = VOWELS.get(sound, [(0, {"Y": 2200, "W": 700, "L": 1100, "R": 1200}.get(sound, 1400), 0)])[0][1]
    return 2 if f2 > 1650 else 1 if f2 > 1150 else 0


def phrase_sounds(words):
    """[sound, stress, word number, first of word, last of word, weak] for each sound."""
    out = []
    for w, word in enumerate(words):
        loud = word.isupper() and len(word) > 1 and word != "NES"
        sounds = pronounce(word)
        for i, s in enumerate(sounds):
            stress = int(s[-1]) if s[-1].isdigit() else None
            name = s.rstrip("012")
            if name == "AH" and stress == 0:
                name = "AX"
            weak = word.lower() in WEAK and not loud
            if stress == 1 and weak:
                stress = 0.5
            if stress == 1 and loud:
                stress = 1.5
            out.append([name, stress, w, i == 0, i == len(sounds) - 1, weak])
    for i in range(1, len(out)):  # "the end": DH IY before a vowel
        if out[i - 1][0] == "AX" and out[i][3] and out[i][0] in VOWELS and out[i - 1][4] and out[i - 1][5] \
                and words[out[i - 1][2]].lower() == "the":
            out[i - 1][0] = "IY"
    return out


def speak(line, speaker, pace=1.0, height=1.0, width=1.0, dice=random.Random(1)):
    """The stream's bytes for one line, without the command for the speaker."""
    out = []

    def add(name, ms, hertz):
        period = max(40, min(255, round(16000 / hertz)))
        steps = max(1, round(ms / STEP))
        while steps > 0:
            out.append((NAMES.index(name), min(steps, 255), period))
            steps -= 255

    phrases = re.findall(r"([^,.;:?!]+)([,.;:?!]*)", line)
    base = speaker.hertz * height
    for number, (text, mark) in enumerate(phrases):
        words = re.findall(r"[A-Za-z']+", text)
        if not words:
            continue
        sounds = phrase_sounds(words)
        peaks = [i for i, s in enumerate(sounds) if s[1] and s[1] >= 1]
        if not peaks:
            peaks = [max((i for i, s in enumerate(sounds) if s[1] is not None), default=0)]
        final = peaks[-1]
        last_vowel = max(i for i, s in enumerate(sounds) if s[1] is not None)
        ask = "?" in mark
        end = any(c in mark for c in ".!")
        n = len(sounds)
        for i, (s, stress, w, first, last, weak) in enumerate(sounds):
            before = sounds[i - 1][0] if i else None
            after = sounds[i + 1][0] if i + 1 < n else None
            next_vowel = next((q[0] for q in sounds[i + 1:] if q[1] is not None), "AX")
            # the tune: it sinks through the phrase, stands up on stressed syllables, and falls or rises at its end
            at = i / max(1, n - 1)
            tone = 1.10 - 0.17 * at * width
            near = next((p for p in peaks if p >= i and p - i <= 2 and (sounds[p][2] == w)), None)
            if i in peaks or near is not None:
                p = i if i in peaks else near
                tone += (0.20 if p == peaks[0] else 0.13) * width * (1.6 if sounds[p][1] == 1.5 else 1)
            if i > final or (i >= last_vowel):
                tone += (0.32 if ask else -0.16 if end else 0.05) * width
            if "!" in mark:
                tone += 0.08
            hertz = base * tone * (1 + dice.uniform(-0.012, 0.012))
            k = pace
            if i >= final and i >= last_vowel - 1:
                k *= 1.32
            if stress is not None:
                parts = VOWELS[s]
                ms = LENGTH[s] * k * (1.12 if stress == 1.5 else 1 if stress >= 1 else 0.8 if stress == 2 else
                                      0.72 if s != "AX" else 1)
                if after in VOICELESS and not (i + 1 < n and sounds[i + 1][3]):
                    ms *= 0.82
                elif after in ("Z", "D", "G", "V", "B", None):
                    ms *= 1.12
                if len(parts) == 1:
                    if i == final and end:
                        add(s + "0", ms * 0.5, base * (tone + 0.16 * width))
                        add(s + "0", ms * 0.5, hertz * 0.92)
                    else:
                        add(s + "0", ms, hertz)
                else:
                    fall = 0.88 if i == final and end else 1.2 if ask and i >= last_vowel else 1
                    add(s + "0", ms * 0.5, hertz if fall <= 1 else hertz * 0.9)
                    add(s + "1", ms * 0.5, hertz * fall)
                continue
            cluster = 0.8 if (before and before not in VOWELS and not first) or (after and after not in VOWELS and
                                                                                 not last) else 1
            if s in ("T", "D") and before in VOWELS and after in VOWELS and (sounds[i + 1][1] or 0) < 1 and not first:
                add("DX", 28, hertz)
            elif s in STOPS:
                closure, burst = STOPS[s]
                if s in "KG":
                    where = "F" if front(after if after else next_vowel) == 2 else "B"
                    closure, burst = closure + where, burst + where
                same = after in STOPS and STOPS[after][0][0] == closure[0]
                add(closure, (62 if s in "PTK" else 52) * cluster * k * (0.7 if before == "S" else 1), hertz)
                if after in STOPS or after in ("CH", "JH"):  # not let go before another stop
                    if not same:
                        add(burst, 5, hertz)
                    continue
                add(burst, 14 if s in "TK" else 8, hertz)
                if s in "PTK":
                    if before == "S" and not first:
                        breath = 6
                    elif after is None or last and after not in VOWELS:
                        breath = 18
                    else:
                        breath = 42 if (sounds[i + 1][1] or 0) >= 1 or first or after in ("L", "R", "W", "Y") else 20
                    add("HH" + "BMF"[front(after if after else "AX")], breath, hertz)
            elif s in ("CH", "JH"):
                add("TC" if s == "CH" else "DC", 46 * k, hertz)
                add("TB", 5, hertz)
                add("SH" if s == "CH" else "ZH", (74 if s == "CH" else 52) * k, hertz)
            elif s == "HH":
                add("HH" + "BMF"[front(next_vowel)], 62 * k, hertz)
            else:
                name = "LX" if s == "L" and (after not in VOWELS) else s
                add(name, LENGTH[s] * k * cluster * (0.85 if weak else 1), hertz)
        pause = 330 if any(c in mark for c in ".!?") else 190 if mark else 60
        if number == len(phrases) - 1:
            pause = 60
        add("SIL", pause * min(pace, 1.1), base * 0.95)
    return b"".join(bytes(e) for e in out)


def samples():
    """A sine of 16 samples a turn, and two hisses: one around a pitch, one broad."""
    turns = 6
    sine = [16000 * math.sin(2 * math.pi * i / 16) for i in range(16 * turns)]
    dice = random.Random(85)
    count = 2048

    def hiss(shape):
        lines = [(k, shape(k / count * 32000) * math.sqrt(dice.expovariate(1)), dice.uniform(0, 2 * math.pi))
                 for k in range(1, count // 2)]
        lines = [q for q in lines if q[1] > 0.02]
        out = [sum(a * math.cos(2 * math.pi * (k * i % count) / count + p) for k, a, p in lines) for i in range(count)]
        top = max(map(abs, out))
        return [15500 * v / top for v in out]

    narrow = hiss(lambda f: 1 / (1 + ((f - 6000) / 900) ** 2) + 0.03)
    wide = hiss(lambda f: 1 / (1 + ((f - 6000) / 3500) ** 4))
    return [(brr.encode(sine, 2), 2), (brr.encode(narrow, 0), 0), (brr.encode(wide, 0), 0)]


BASE = 0x0300
_samples = []


def image(stream, speakers=(MARIO, LUIGI)):
    """What to load at BASE in the sound RAM, which is also where it starts."""
    if not _samples:
        _samples.extend(samples())
    text = open(os.path.join(HERE, "driver.asm")).read()
    names = dict(stream=0x4000, sounds=0x4000, speakers=0x4000, directory=0x4000)
    code, labels = spcasm.assemble(text, BASE, names)
    at = names["speakers"] = BASE + len(code)
    at += 8 * len(speakers)
    tables = []
    for s in speakers:
        tables.append(at)
        at += 14 * len(NAMES)
    at = names["directory"] = (at + 255) // 256 * 256
    places, at = [], at + 4 * len(_samples)
    for data, loop in _samples:
        places.append((at, at + 9 * loop))
        at += len(data)
    names["stream"] = at
    code, labels = spcasm.assemble(text, BASE, names)
    out = bytearray(code)
    for s, table in zip(speakers, tables):
        out += bytes([table & 255, table >> 8]) + s.bytes() + b"\0\0"
    for s in speakers:
        out += s.rows()
    out += bytes(names["directory"] - BASE - len(out))
    for a, b in places:
        out += bytes([a & 255, a >> 8, b & 255, b >> 8])
    for data, _ in _samples:
        out += data
    out += stream + b"\xFF"
    assert BASE + len(out) < 0xFF00
    return bytes(out)
