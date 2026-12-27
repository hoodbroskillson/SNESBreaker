"""Packs sound into BRR, the 4-bit format of the S-DSP: 16 samples in 9 bytes."""


def _predict(way, a, b):
    if way == 0:
        return 0
    if way == 1:
        return a + ((-a) >> 4)
    if way == 2:
        return 2 * a + ((-3 * a) >> 5) - b + (b >> 4)
    return 2 * a + ((-13 * a) >> 6) - b + ((3 * b) >> 4)


def _clamp(v):
    return max(-32768, min(32767, v))


def encode(samples, loop=None):
    """BRR bytes for samples in -16384..16383, a multiple of 16 of them. `loop` is a block number."""
    out, a, b = bytearray(), 0, 0
    count = len(samples) // 16
    for block in range(count):
        want = [int(v) for v in samples[block * 16:block * 16 + 16]]
        best = None
        for way in range(4) if block else (0,):
            for shift in range(1, 13):
                p, q, error, nibbles = a, b, 0, []
                for w in want:
                    guess = _predict(way, p, q)
                    n = max(-8, min(7, round((w - guess) * 2 / (1 << shift))))
                    v = _clamp(guess + ((n << shift) >> 1))
                    v = ((v * 2 + 32768) & 65535) - 32768 >> 1
                    error += (v - w) ** 2
                    if best and error >= best[0]:
                        break
                    nibbles.append(n & 15)
                    p, q = v, p
                else:
                    best = (error, way, shift, nibbles, p, q)
        _, way, shift, nibbles, a, b = best
        last = block == count - 1
        out.append(shift << 4 | way << 2 | (3 if last and loop is not None else 1 if last else 0))
        out += bytes(nibbles[i] << 4 | nibbles[i + 1] for i in range(0, 16, 2))
    return bytes(out)
