"""Checks `snesbreaker bound` with players who obey the rules but play at random.

usage: python3 -I tests/test_bound.py BINARY

None of them may reach the goal sooner than the answer, and the one who always takes the most has to
reach it exactly then. The rules are written here a second time, from docs/bound.md. No cartridge is needed.
"""
import random
import subprocess
import sys
import unittest

BINARY = ""


def ask(start, goal, early, late, mark, turn, meter, *more):
    words = [",".join(map(str, each)) for each in (start, early, late, meter)]
    return subprocess.run([BINARY, "bound", "--start", words[0], "--goal", str(goal), "--early", words[1],
                           "--late", words[2], "--mark", str(mark), "--turn", str(turn), "--meter", words[3], *more],
                          capture_output=True, text=True)


def race(start, goal, early, late, mark, turn, meter, share, longest):
    """Frames to the goal of one who takes as much of what he may have as `share` says each time."""
    (place, speed, fullest), (need, rise, full) = start, meter
    for frame in range(longest):
        if place >= goal:
            return frame
        if speed >= need:
            fullest += int(rise * share())
        push, gain, top = late if fullest >= full or place >= mark else early
        place += int((speed // 256 + push) * share())
        speed = int(min(max(speed + gain, turn), top) * share())
    return longest


class Bound(unittest.TestCase):
    def test_nobody_is_sooner_and_the_fastest_is_as_soon(self):
        chance = random.Random(1)
        for _ in range(150):
            r = chance.randrange
            early = r(3), 1 + r(500), 1 + r(9000)
            late = tuple(most + r(more) for most, more in zip(early, (20, 1000, 4000)))
            case = ((r(300), r(3000), r(20)), r(6000), early, late, r(8000), r(1500), (r(9000), r(4), r(120)))
            answer = ask(*case, "--limit", "3000")
            self.assertEqual(answer.returncode, 0, answer.stderr)
            least = int(answer.stdout)
            self.assertEqual(race(*case, lambda: 1, 3000), least, case)
            for low in (.3, .9, .99):
                self.assertGreaterEqual(race(*case, lambda: chance.uniform(low, 1), least + 1), least, case)

    def test_late_may_not_be_less_than_early(self):
        good = (0, 0, 0), 5000, (1, 300, 9000), (1, 300, 9000), 9999, 0, (0, 1, 9)
        self.assertEqual(ask(*good).returncode, 0)
        for late in ((0, 300, 9000), (1, 299, 9000), (1, 300, 8999)):
            self.assertEqual(ask(*good[:3], late, *good[4:]).returncode, 1)

    def test_numbers_too_large_end_it_early(self):
        """An answer that is too small is still a lower bound."""
        most = 10 ** 15 - 1
        answer = ask((0, 0, 0), most, (most, most, most), (most, most, most), 0, 0, (0, most, 0))
        self.assertEqual((answer.returncode, answer.stdout), (0, "1\n"))


if __name__ == "__main__":
    BINARY = sys.argv.pop(1)
    unittest.main()
