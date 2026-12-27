#!/usr/bin/env python3
"""Runs both processors against the recorded bus traces.

    python3 -I tests/test_cpu.py CPUCHECK SPCCHECK TRACES

TRACES has the folders cpu and spc that tests/traces.py wrote. Every trace has to match, with one
exception, which is a decision and not an oversight: in emulation mode with a low byte of D that is
not zero, (direct,X) takes the high byte of its pointer from the same page. The traces do not have
that wrap. gilyon's cputest (https://github.com/gilyon/snes-tests), whose results come from
consoles, does. Only traces of those eight opcodes may differ, and exactly 264 do.
"""
import concurrent.futures
import os
import re
import subprocess
import sys

CONSOLE_WRAP = {f"{op}.e" for op in ("01", "21", "41", "61", "81", "a1", "c1", "e1")}
DIFFERENT = 264


def run(tool, files):
    done = subprocess.run([tool, *files], capture_output=True, text=True)
    text = done.stdout + done.stderr
    total = re.search(r"^\w+: (\d+) passed, (\d+) failed$", text, re.M)
    if not total:
        sys.exit(f"{tool} gave no result:\n{text[-2000:]}")
    return int(total[1]), int(total[2])


def check(tool, folder, may_differ):
    names = sorted(n for n in os.listdir(folder) if n.endswith(".bin"))
    if not names:
        sys.exit(f"no traces in {folder}")
    strict = [os.path.join(folder, n) for n in names if n[:-4] not in may_differ]
    loose = [os.path.join(folder, n) for n in names if n[:-4] in may_differ]
    parts = [strict[i:i + 32] for i in range(0, len(strict), 32)]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda part: run(tool, part), parts))
    passed, failed = (sum(column) for column in zip(*results))
    known = run(tool, loose) if loose else (0, 0)
    print(f"{os.path.basename(tool)}: {passed + known[0]} traces match, {failed} fail, "
          f"{known[1]} differ in the console's page wrap")
    return failed == 0 and known[1] == (DIFFERENT if loose else 0) and len(loose) == len(may_differ)


def main():
    cpucheck, spccheck, traces = (os.path.abspath(p) for p in sys.argv[1:4])
    good = check(cpucheck, os.path.join(traces, "cpu"), CONSOLE_WRAP)
    good = check(spccheck, os.path.join(traces, "spc"), set()) and good
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
