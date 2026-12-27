#!/usr/bin/env python3
"""Packs SingleStepTests' JSON traces into the binary files that cpucheck and spccheck read.

    python3 -I tests/traces.py cpu ROMS/65816/v1 OUT
    python3 -I tests/traces.py spc ROMS/spc700/v1 OUT
"""
import json
import multiprocessing
import os
import struct
import sys

CPU = struct.Struct("<HHBHHHBHBB")
SPC = struct.Struct("<HBBBBB")
BYTE = struct.Struct("<IB")
BUS = struct.Struct("<IBB")


def memory(cells, out):
    out += struct.pack("<H", len(cells))
    for addr, value in cells:
        out += BYTE.pack(addr, value)


def cpu_registers(r):
    return CPU.pack(r["pc"], r["s"], r["p"], r["a"], r["x"], r["y"], r["dbr"], r["d"], r["pbr"], r["e"])


def spc_registers(r):
    return SPC.pack(r["pc"], r["sp"], r["psw"], r["a"], r["x"], r["y"])


def cpu_cycle(cycle):
    addr, value, pins = cycle
    flags = (pins[3] == "w") | (pins[0] == "d" or pins[1] == "p") << 1 | (value is not None) << 2 | (pins[1] == "p") << 3
    return BUS.pack(addr or 0, value or 0, flags)


def spc_cycle(cycle):
    addr, value, kind = cycle
    return BUS.pack(addr or 0, value or 0, (kind == "write") | (kind != "wait") << 1 | (value is not None) << 2)


def convert(job):
    kind, source, target = job
    registers, cycle = (cpu_registers, cpu_cycle) if kind == "cpu" else (spc_registers, spc_cycle)
    opcode = int(os.path.basename(source)[:2], 16)
    out = bytearray()
    with open(source) as f:
        cases = json.load(f)
    for case in cases:
        out.append(opcode)
        out += registers(case["initial"])
        out += registers(case["final"])
        memory(case["initial"]["ram"], out)
        memory(case["final"]["ram"], out)
        out += struct.pack("<H", len(case["cycles"]))
        for item in case["cycles"]:
            out += cycle(item)
    with open(target + ".tmp", "wb") as f:
        f.write(out)
    os.replace(target + ".tmp", target)
    return len(cases)


def pack(kind, source, target):
    """Converts what is missing in `target`, and returns the paths of all the packed files."""
    os.makedirs(target, exist_ok=True)
    names = sorted(n for n in os.listdir(source) if n.endswith(".json"))
    paths = [os.path.join(target, n[:-5] + ".bin") for n in names]
    jobs = [(kind, os.path.join(source, n), p) for n, p in zip(names, paths) if not os.path.exists(p)]
    if jobs:
        with multiprocessing.Pool() as pool:
            pool.map(convert, jobs, chunksize=1)
    return paths


if __name__ == "__main__":
    print(len(pack(*sys.argv[1:4])), "files")
