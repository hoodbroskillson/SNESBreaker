#!/usr/bin/env python3
"""Writes the chips' savestate code, what it means, and the proofs that the two agree.

    python3 tools/gen/state.py          writes the files
    python3 tools/gen/state.py --check  only says whether they are up to date

To add a field to a chip's state, add a line to its table below, where the field shall stand among
the bytes, and run this. Per crate it writes src/state.rt, specs/State.antt (what the bytes mean),
specs/Lemmas/State.antt (reading undoes writing, and equal bytes mean equal states) and
proofs/State.antt (the code computes the specification). tests/test_state.py fails when a struct
has a field that no table names. crates/snes/src/state.rt is written by hand.

Kinds of field:
    u8 u16 u32 i16 bool     as they are
    <N  u16<N  u32<N        a byte or a word below N; loading refuses any other
    phase, hardware         the enumerations of ENUMS
    bytes*N u16s*N i16s*N   an array of N numbers
    NAME  NAME*N            a record of this file, or an array of N, which N is small
    crate.NAME              another crate's record
    -                       not saved, for the reason that follows

The clauses take their shape from RATNes's crates/cpu and crates/apu
(https://github.com/mikolalysenko/ratnes, MIT, Copyright (c) 2026 Mikola Lysenko): one for what is
written, one for what is read.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# An enumeration: the crate's name for it, and its variants by their byte.
ENUMS = {
    "phase": ("Phase", ["Exec", "Fetch"]),
    "hardware": ("Hardware", ["Reset", "Nmi", "Irq"]),
}

# By crate: what its file says of itself, whether its struct has the bounds as an invariant called
# `fits` (then the theorem needs no premise), and its records, each after those that it holds. The
# last one is the chip. A record is `struct module.Name`, then its fields.
CHIPS = {
    "cpu": ("The CPU's part of a savestate. Every field decides what the CPU does next, so "
            "the identity of\n//! a state and the saved state are the same bytes.", True, """
    struct Cpu
        a u16
        x u16
        y u16
        s u16
        d u16
        dbr u8
        pbr u8
        pc u16
        p u8
        e bool
        phase phase
        mode <64
        op u8
        step <16
        opr u32
        ptr u32
        dat u16
        held u32<0x1000000
        hw hardware
        nmi_prev bool
        nmi_pending bool
        irq_line bool
        due bool
    """),
    "spc": ("The SPC700's part of a savestate. Every field decides what it does next.", True, """
    struct Spc
        a u8
        x u8
        y u8
        sp u8
        pc u16
        psw u8
        fetching bool
        opcode u8
        mode <64
        op u8
        step <16
        op1 u8
        op2 u8
        ptr u16
        src u8
        dat u8
        high u8
    """),
    "apu": ("The sound unit's part of a savestate.", False, """
    struct Timer
        on bool
        target u8
        stage u8
        count <16
    struct voice.Voice
        samples i16s*12
        ring <12
        block u16
        offset <9
        source u8
        looping bool
        position u16
        delay <6
        stage <4
        envelope i16
        hidden i16
        output i16
    struct dsp.Dsp
        registers bytes*128
        voices Voice*8
        counter u16
        noise i16
        odd bool
        key_on u8
        keyed u8
        released u8
        pitch u16
        adsr1 u8
        header u8
        byte u8
        end_next u8
        outx_next u8
        envx_next u8
        bend u8
        noisy u8
        echoing u8
        directory u8
        dry i16s*2
        wet i16s*2
        history i16s*16
        taken <8
        filtered i16s*2
        feed i16s*2
        left i16
        echo_off bool
        echo_page u8
        echo_base u16
        echo_at u16
        echo_length u16
        echo_size <16
    struct Apu
        spc spc.Spc
        dsp Dsp
        ram - the console saves it with the other memories
        ipl - an input of the model, which never changes
        ipl_on bool
        dsp_at u8
        test u8
        waited <10
        to_apu bytes*4
        to_cpu bytes*4
        timers Timer*3
        phase <128
    """),
    "ppu": ("The picture unit's part of a savestate. The picture is not in it.", False, """
    struct Layer
        map u8
        tiles <16
        x u16
        y u16
    struct Matrix
        a i16
        b i16
        c i16
        d i16
        x u16
        y u16
        scroll_x u16
        scroll_y u16
        latch u8
        select u8
    struct Ppu
        vram - the console saves it with the other memories
        oam bytes*544
        cgram u16s*256
        regs bytes*64
        layers Layer*4
        matrix Matrix
        scroll_latch u8
        scroll_low u8
        fixed u16
        vram_at u16
        vram_latch u16
        oam_reload u16
        oam_at u16
        oam_latch u8
        cgram_at u8
        cgram_second bool
        cgram_latch u8
        line u16
        dot u16
        field bool
        latched_h u16
        latched_v u16
        latched bool
        h_second bool
        v_second bool
        bus1 u8
        bus2 u8
        range_over bool
        time_over bool
        mosaic_line u16
        mosaic_size u8
        pal - the console saves its own, which is the same
    """),
}
WIDTH = {"u16": 16, "u32": 32}
JOIN = ",\n        "


def lines(items, width=100, indent="    "):
    """A list of names, folded."""
    out, line = [], indent
    for item in items:
        if len(line) + len(item) + 2 > width:
            out.append(line.rstrip())
            line = indent
        line += item + ", "
    return "\n".join(out + [line.rstrip(", ")])


class Field:
    def __init__(self, name, kind, note):
        self.name, self.note = name, note
        self.kind, _, count = kind.partition("*")
        self.count = int(count) if count else None
        self.saved = self.kind != "-"
        self.enum = self.kind in ENUMS
        self.base, _, limit = self.kind.partition("<")
        self.limit = int(limit, 0) if limit else len(ENUMS[self.kind][1]) if self.enum else None
        if self.enum or (limit and not self.base):
            self.base = "u8"
        self.numbers = self.base in ("bytes", "u16s", "i16s")
        self.record = re.match(r"(\w+\.)?[A-Z]", self.base) is not None
        self.name_of = self.base.split(".")[-1].lower() if self.record else None

    def crate(self, own):
        return self.base.split(".")[0] if "." in self.base else own

    # ---- The specification

    def encoder(self):
        if self.numbers:
            return {"bytes": None, "u16s": "encode_all encode_u16", "i16s": "encode_all encode_i16"}[self.base]
        if self.record:
            return f"encode_all encode_{self.name_of}" if self.count else f"encode_{self.name_of}"
        return f"encode_{self.base}"

    def encoded(self, of):
        value = f"{of}.{self.name}"
        if self.base == "bytes":
            return value
        if self.enum:
            return f"encode_u8 ({self.kind}_tag {value})"
        return f"{self.encoder()} {value}"

    def decoder(self):
        if self.base == "bytes":
            return f"decode_bytes old.{self.name}"
        if self.numbers:
            return f"decode_all decode_{self.base[:-1]} {self.count}"
        if self.record:
            return f"decode_{self.name_of}{'s' if self.count else ''}"
        if self.limit:
            return f"decode_below{'' if self.base == 'u8' else '_' + self.base} {self.limit}"
        return f"decode_{self.base}"

    def valid(self):
        value = f"c.{self.name}"
        if self.numbers:
            each = {"bytes": None, "u16s": "IsU16", "i16s": "IsI16"}[self.base]
            return f"(length {value} ≡ {self.count})" + (f" × Every {each} {value}" if each else "")
        if self.record:
            each = f"{self.base.split('.')[-1]}Valid"
            return f"(length {value} ≡ {self.count}) × Every {each} {value}" if self.count else f"{each} {value}"
        if self.enum:
            return None
        if self.limit:
            return f"({value} < {self.limit})"
        if self.base == "i16":
            return f"IsI16 {value}"
        return f"({value} < 2 ^ {WIDTH[self.base]})" if self.base in WIDTH else None


class Record:
    def __init__(self, path, fields):
        self.path, self.fields = path, fields
        self.struct = path.split(".")[-1]
        self.name = self.struct.lower()
        self.kept = [f for f in fields if f.saved]
        # Arrays of bytes and left-out fields take what they were from the record loaded into.
        self.old = []

    def needs_old(self, records):
        return any(not f.saved or f.base == "bytes" or (f.record and f.name_of in records and records[f.name_of].old)
                   for f in self.fields)

    def valid(self):
        return [(f, v) for f in self.kept for v in [f.valid()] if v]


def parse(text):
    records, fields = [], None
    for line in text.strip().splitlines():
        word, rest = line.split(None, 1)
        if word == "struct":
            fields = []
            records.append((rest.strip(), fields))
        else:
            kind, _, note = rest.partition(" ")
            fields.append(Field(word, kind, note.strip()))
    records = {r.name: r for r in (Record(p, f) for p, f in records)}
    for r in records.values():
        r.old = r.needs_old(records)
    return records


class Crate:
    def __init__(self, name, about, fits, table):
        self.name, self.about, self.fits = name, about, fits
        self.records = parse(table)
        self.all = list(self.records.values())
        self.chip = self.all[-1]
        self.fields = [f for r in self.all for f in r.kept]
        self.enums = [e for e in ENUMS if any(f.kind == e for f in self.fields)]
        self.inner = [f for f in self.fields if f.record and f.crate(name) != name]
        self.arrays = []
        for f in self.fields:
            if f.record and f.count:
                self.arrays.append(f)
        # Records that are loaded in place; the others are made whole.
        self.placed = {r.name for r in self.all if r.old or r is self.chip}

    def old(self, record):
        return "old " if record.old else ""

    # ---- src/state.rt

    def code(self):
        puts = sorted({"put_" + f.base for f in self.fields if not f.record})
        roots = [r.struct for r in self.all if "." not in r.path] + [ENUMS[e][0] for e in self.enums]
        out = f"//! Generated by tools/gen/state.py. Do not edit.\n//!\n//! {self.about}\n"
        for r in self.all:
            for f in r.fields:
                if not f.saved:
                    out += f"//! Not here: {r.name}.{f.name}, since {f.note}.\n" if not f.note.startswith("the console") \
                        else f"//! Not here: {r.name}.{f.name}: {f.note}.\n"
        out += "#![dialect(Rust)]\n\n"
        out += f"use crate::{{{', '.join(sorted(roots))}}};\n" if len(roots) > 1 else f"use crate::{roots[0]};\n"
        for r in self.all:
            if "." in r.path:
                out += f"use crate::{r.path.replace('.', '::')};\n"
        out += f"use codec::{{Reader, {', '.join(puts)}}};\nghost {{ from Rattle.codec.specs use view as source }};\n"
        if self.fits:
            out += "ghost { from Rattle.codec.specs.Lemmas.RoundTrip use good };\n"
        for e in self.enums:
            name, variants = ENUMS[e]
            out += f"\nfn {e}_tag(of: {name}) -> u8\n    ensures tag {{ result ≡ specs.{e}_tag of }}\n{{\n    match of {{\n"
            out += "".join(f"        {name}::{v} => {i},\n" for i, v in enumerate(variants))
            out += f"    }}\n}}\n\nfn {e}_of(tag: u8) -> {name}\n    ensures of {{ result ≡ specs.{e}_of tag }}\n{{\n    match tag {{\n"
            out += "".join(f"        {i} => {name}::{v},\n" for i, v in enumerate(variants[:-1]))
            out += f"        _ => {name}::{variants[-1]},\n    }}\n}}\n"
        for r in self.all:
            out += self.save(r) + self.load(r)
        return out

    def save(self, r):
        chip = r is self.chip
        out = "\n"
        if chip:
            out += "/// Appends the state's bytes.\n"
        out += f"{'pub fn save' if chip else 'fn save_' + r.name}({r.name}: &{r.struct}, out: &mut Vec<u8>)\n"
        out += f"    ensures bytes {{ out.new ≡ out.old ++ specs.encode_{r.name} {r.name}.now }}\n"
        if chip and self.fits:
            out += f"""    ensures reads_back {{
        (rest : List ℕ) →
        specs.decode_{r.name} (good (specs.encode_{r.name} {r.name}.now ++ rest)) ≡ ({r.name}.now, good rest)
    }}
"""
        out += "{\n"
        for f in r.kept:
            value = f"{r.name}.{f.name}"
            if f.record:
                call = f"save_{f.name_of}" if f.crate(self.name) == self.name else f"{f.crate(self.name)}::state::save"
                if f.count:
                    out += f"    for {f.name_of} in &{value} {{\n        {call}({f.name_of}, out);\n    }}\n"
                else:
                    out += f"    {call}(&{value}, out);\n"
            elif f.numbers:
                out += f"    put_{f.base}(out, &{value});\n"
            else:
                out += f"    put_{f.base}(out, {f.kind + '_tag(' + value + ')' if f.enum else value});\n"
        return out + "}\n"

    def read(self, f):
        """What loads a field that is made whole."""
        if f.record:
            one = f"load_{f.name_of}(from)"
            return f"[\n{(' ' * 8 + one + ',' + chr(10)) * f.count}    ]" if f.count else one
        if f.limit:
            value = f"from.below{'' if f.base == 'u8' else '_' + f.base}({f.limit})"
            return f"{f.kind}_of({value})" if f.enum else value
        return f"from.{f.base}()"

    def load(self, r):
        chip = r is self.chip
        out = "\n"
        if chip:
            out += "/// Reads them back. A value out of its range is refused: `from` remembers it.\n"
        if r.name in self.placed:
            out += f"{'pub fn load' if chip else 'fn load_' + r.name}({r.name}: &mut {r.struct}, from: &mut Reader)\n"
            old = f" {r.name}.old" if r.old else ""
            out += f"    ensures reads {{ ({r.name}.new, source from.new) ≡ specs.decode_{r.name}{old} (source from.old) }}\n{{\n"
            for f in r.kept:
                place = f"{r.name}.{f.name}"
                if f.numbers:
                    out += f"    from.{f.base}(&mut {place});\n"
                elif f.record and f.crate(self.name) != self.name:
                    out += f"    {f.crate(self.name)}::state::load(&mut {place}, from);\n"
                elif f.record and f.name_of in self.placed:
                    out += f"    load_{f.name_of}(&mut {place}, from);\n"
                else:
                    out += f"    {place} = {self.read(f)};\n"
            return out + "}\n"
        out += f"fn load_{r.name}(from: &mut Reader) -> {r.struct}\n"
        out += f"    ensures reads {{ (result, source from.new) ≡ specs.decode_{r.name} (source from.old) }}\n{{\n"
        for f in r.kept:
            if f.numbers:
                zero = {"u16s": "0u16", "i16s": "0i16"}[f.base]
                out += f"    let mut {f.name} = [{zero}; {f.count}];\n    from.{f.base}(&mut {f.name});\n"
            else:
                out += f"    let {f.name} = {self.read(f)};\n"
        return out + f"    {r.struct} {{ {', '.join(f.name for f in r.kept)} }}\n}}\n".replace(
            "{ " + ", ".join(f.name for f in r.kept) + " }",
            "{\n" + lines([f.name for f in r.kept], indent="        ") + ",\n    }" if len(r.kept) > 8 else
            "{ " + ", ".join(f.name for f in r.kept) + " }")

    # ---- specs/State.antt

    def types(self):
        """The names that the prover gives to the types, by module."""
        return [r.path.replace(".", "-") + (f" as {r.struct}" if "." in r.path else "") for r in self.all] + [
            n for e in self.enums for n in [ENUMS[e][0], *ENUMS[e][1]]]

    def specification(self):
        used = {w for f in self.fields for w in ((f.decoder() + " " + (f.encoder() or "")).split())
                if re.match(r"(en|de)code_", w)}
        own = {f"{d}code_{r.name}" for r in self.all for d in ("en", "de")} | {f"decode_{f.name_of}s" for f in self.arrays}
        inner = {(f.crate(self.name), f.name_of) for f in self.inner}
        other = {f"{d}code_{n}" for _, n in inner for d in ("en", "de")}
        kinds = {f.base for f in self.fields}
        extra = [p for p, k in (("IsU16", {"u16s"}), ("IsI16", {"i16", "i16s"})) if kinds & k]
        if any(f.count and f.base != "bytes" for f in self.fields):
            extra.append("Every")
        out = f"""-- Generated by tools/gen/state.py. Do not edit.
--
-- The bytes of the savestate, and what they are read as.

from Prim.Native.Nat use suc, zero, ℕ, ◌<◌, ◌^◌
from Rattle.codec.specs use
{lines(sorted(used - own - other | {"Source", "and_then"} | set(extra)))}
"""
        for crate, name in sorted(inner):
            struct = next(f.base.split(".")[1] for f in self.inner if f.name_of == name)
            out += f"from Rattle.{crate}.specs.State use Valid as {struct}Valid, decode_{name}, encode_{name}\n"
        out += f"from Rattle.{self.name}.types use\n{lines(sorted(self.types()))}\n"
        out += "from native.List use length\nfrom std.List use List, [], ◌++◌, ◌∷◌\nfrom std.Path use ◌≡◌\n"
        for e in self.enums:
            name, variants = ENUMS[e]
            out += f"\nabbrev pub {e}_tag : {name} → ℕ\n"
            out += "".join(f"{e}_tag {v} = {i}\n" for i, v in enumerate(variants))
            out += f"\nabbrev pub {e}_of : ℕ → {name}\n"
            for i, v in enumerate(variants):
                pattern = "zero" if i < len(variants) - 1 else "_"
                for _ in range(i):
                    pattern = f"(suc {pattern})"
                out += f"{e}_of {pattern} = {v}\n"
        for r in self.all:
            valid = "Valid" if r is self.chip else r.struct + "Valid"
            if r is self.chip:
                out += "\n-- The ranges of the fields. Those of whole words hold of every state by its type; the\n-- others are what loading checks."
            out += f"\nabbrev pub {valid} : {r.struct} → Type 0\n{valid} c =\n  "
            out += "\n  × ".join(v for _, v in r.valid()) + "\n"
            # An encoding is shut in proofs about what holds the record.
            out += f"\nunfoldable pub encode_{r.name} : {r.struct} → List ℕ\nencode_{r.name} c =\n  "
            out += "\n  ++ ".join(f.encoded("c") for f in r.kept) + "\n"
            old = f"{r.struct} → " if r.old else ""
            out += f"\nunfoldable pub decode_{r.name} : {old}Source → {r.struct} × Source\ndecode_{r.name} {self.old(r)}from =\n"
            for f in r.kept:
                take = f.decoder()
                if f.record and f.name_of in self.records and self.records[f.name_of].old:
                    take += f" old.{f.name}"
                out += f"  and_then ({take} from) λ {f.name}_read from.\n"
            out += "  (record {\n"
            for f in r.fields:
                value = f"old.{f.name}" if not f.saved else f"{f.kind + '_of ' if f.enum else ''}{f.name}_read"
                out += f"    {f.name} = {value};\n"
            out += "  }, from)\n"
            for f in self.arrays:
                if f.name_of == r.name:
                    names = [f"item{i}" for i in range(f.count)]
                    out += f"\nunfoldable pub decode_{r.name}s : Source → List {r.struct} × Source\ndecode_{r.name}s from =\n"
                    out += "".join(f"  and_then (decode_{r.name} from) λ {n} from.\n" for n in names)
                    out += f"  ([ {', '.join(names)} ], from)\n"
        return out

    # ---- specs/Lemmas/State.antt

    def lemmas(self):
        inner = sorted({(f.crate(self.name), f.name_of) for f in self.inner})
        valids = {"Valid" if r is self.chip else r.struct + "Valid" for r in self.all}
        names = valids | {f"{d}code_{r.name}" for r in self.all for d in ("en", "de")}
        names |= {f"decode_{f.name_of}s" for f in self.arrays} | {f"{e}_{w}" for e in self.enums for w in ("of", "tag")}
        out = f"""-- Generated by tools/gen/state.py. Do not edit.
--
-- What was saved reads back as the same state, and so equal bytes mean equal states.

from Prim.Native.Nat use ℕ, ◌<◌
from Rattle.codec.specs use
    Every, Source, and_then, decode_all, decode_i16, decode_u16, encode_all, encode_i16, encode_u16
from Rattle.codec.specs.Lemmas.RoundTrip use
    and_then-is, and_then-pair, all-again, bind-below, bind-below_u32, bind-bool, bind-bytes, bind-i16,
    bind-i16s, bind-u16, bind-u16s, bind-u32, bind-u8, good
"""
        for crate, name in inner:
            out += f"from Rattle.{crate}.specs.State use decode_{name}, encode_{name}\n"
            out += f"from Rattle.{crate}.specs.Lemmas.State use again as {name}-again\n"
        out += f"from Rattle.{self.name}.specs.State use\n{lines(sorted(names))}\n"
        out += f"from Rattle.{self.name}.types use\n{lines(sorted(self.types()))}\n"
        out += "from native.List use length\nfrom std.List use List, append_assoc, ◌++◌\nfrom std.Path use ap, refl, sym, ◌∙◌, ◌≡◌\n"
        for e in self.enums:
            name, variants = ENUMS[e]
            out += f"\npub {e}-again : (e : {name}) → {e}_of ({e}_tag e) ≡ e\n"
            out += "".join(f"{e}-again {v} = refl\n" for v in variants)
            out += f"\npub {e}-small : (e : {name}) → {e}_tag e < {len(variants)}\n"
            out += "".join(f"{e}-small {v} = omega\n" for v in variants)
        for r in self.all:
            out += self.again(r)
            for f in self.arrays:
                if f.name_of == r.name:
                    out += self.arrays_again(f, r)
        return out + self.injective()

    def result(self, r, of):
        left = [f"{f.name} = old.{f.name}" for f in r.fields if not f.saved]
        return f"record {of} {{ {'; '.join(left)} }}" if left else of

    def again(self, r):
        chip = r is self.chip
        name = "again" if chip else r.name + "-again"
        valid = "Valid" if chip else r.struct + "Valid"
        rules, facts = ["append_assoc", "bind-u8", "bind-bool"], []
        premises = []
        for f in r.kept:
            value, fact = f"c.{f.name}", f.name + "1"
            if f.valid():
                facts.append(fact if not f.count or f.base == "bytes" else f"{fact}, {fact}s")
            if f.base == "bytes":
                premises.append(f"length old.{f.name} ≡ length c.{f.name}")
                rules.append(f"bind-bytes _ old.{f.name} c.{f.name} _ same{len(premises)}")
            elif f.numbers:
                rules.append(f"bind-{f.base} {f.count} _ c.{f.name} _ {fact} {fact}s")
            elif f.record and f.count:
                rules += [f"{f.name_of}s-again c.{f.name} _ {fact} {fact}s", "and_then-pair"]
            elif f.record:
                inner = self.records.get(f.name_of)
                if inner and inner.old:
                    sames = []
                    for g in inner.kept:
                        if g.base == "bytes":
                            premises.append(f"length old.{f.name}.{g.name} ≡ length c.{f.name}.{g.name}")
                            sames.append(f"same{len(premises)}")
                    rules += [f"{f.name_of}-again old.{f.name} c.{f.name} _ {' '.join(sames)} {fact}", "and_then-pair"]
                else:
                    rules += [f"{f.name_of}-again c.{f.name} _ {fact}", "and_then-pair"]
            elif f.enum:
                rules.append(f"bind-below {f.limit} _ ({f.kind}_tag {value}) _ ({f.kind}-small {value})")
                rules.append(f"{f.kind}-again")
            elif f.limit and f.base == "u32":
                rules.append(f"bind-below_u32 {f.limit} _ {value} _ {fact} omega")
            elif f.limit:
                rules.append(f"bind-below {f.limit} _ {value} _ {fact}")
            elif f.base in ("u16", "u32", "i16"):
                rules.append(f"bind-{f.base} _ {value} _ {fact}")
        rules = list(dict.fromkeys(rules))
        self.premises = getattr(self, "premises", {})
        self.premises[r.name] = premises
        old_type = f"(old c : {r.struct})" if r.old else f"(c : {r.struct})"
        same = "".join(f"  {p} →\n" for p in premises)
        sames = "".join(f" same{i + 1}" for i in range(len(premises)))
        opened = f"unfolding encode_{r.name} decode_{r.name}\n"
        pattern = f"({', '.join(facts)})" if len(facts) > 1 or "," in facts[0] else facts[0]
        return f"""
pub {name} : {old_type} (rest : List ℕ) →
{same}  {valid} c →
  decode_{r.name} {self.old(r)}(good (encode_{r.name} c ++ rest)) ≡ ({self.result(r, 'c')}, good rest)
{opened}{name} {self.old(r)}c rest{sames} {pattern} =
  simp ({JOIN.join(rules)})
    refl
"""

    def arrays_again(self, f, r):
        return f"""
pub {r.name}s-again : (items : List {r.struct}) (rest : List ℕ) →
  length items ≡ {f.count} → Every {r.struct}Valid items →
  decode_{r.name}s (good (encode_all encode_{r.name} items ++ rest)) ≡ (items, good rest)
{r.name}s-again items rest count each =
  let whole : (s : Source) → decode_{r.name}s s ≡ decode_all decode_{r.name} {f.count} s = {r.name}s-are-all in
  whole _
    ∙ ap (λ n. decode_all decode_{r.name} n (good (encode_all encode_{r.name} items ++ rest))) (sym count)
    ∙ all-again encode_{r.name} decode_{r.name} {r.struct}Valid {r.name}-again items rest each
""".replace(f"\npub {r.name}s-again", f"""
{r.name}s-are-all : (s : Source) → decode_{r.name}s s ≡ decode_all decode_{r.name} {f.count} s
unfolding decode_{r.name}s decode_all and_then
{r.name}s-are-all _ = refl

pub {r.name}s-again""", 1)

    def injective(self):
        r = self.chip
        left = [f for f in r.fields if not f.saved]
        premises = self.premises[r.name]
        text = "-- Equal bytes, whatever follows them, come from equal states: a search may tell states apart by\n-- their bytes alone."
        same_a = same_b = extra = args = ""
        if r.old:
            text += " What is not saved has to be compared for itself."
            sized = [re.match(r"length old\.(\S+) ≡", p)[1] for p in premises]
            # The lengths follow from Valid; asking for them keeps the statement short.
            extra = "".join(f"  length a.{s} ≡ length b.{s} →\n" for s in sized)
            args = "".join(f" same{i + 1}" for i in range(len(sized)))
            same_a = " refl" * len(sized)
            same_b = args
        old = "a " if r.old else ""
        b = self.result(r, "b").replace("old.", "a.")
        a_kept = "" if not left else ""
        return f"""
{text}
pub injective : (a b : {r.struct}) (after_a after_b : List ℕ) →
{extra}  Valid a → Valid b →
  encode_{r.name} a ++ after_a ≡ encode_{r.name} b ++ after_b → (a ≡ {b}) × (after_a ≡ after_b)
injective a b after_a after_b{args} va vb same =
  let both : (a, good after_a) ≡ ({b}, good after_b) =
    sym (again {old}a after_a{same_a} va) ∙ ap (λ bytes. decode_{r.name} {old}(good bytes)) same
      ∙ again {old}b after_b{same_b} vb in
  (ap (λ p. p.0) both, ap (λ p. p.1.rest) both)
""" + a_kept

    # ---- proofs/State.antt and what proofs/Invariants.antt needs

    def proofs(self):
        goals, body = [], ""
        for r in self.all:
            for part in (self.proof_save(r), self.proof_load(r)):
                goals.append(part[0])
                body += part[1]
        if self.fits:
            r = self.chip
            limited = [f.name for f in r.kept if f.limit and not f.enum]
            known = [f"known.ranges.{r.name}-invariant.fits.{limited.index(f.name)}" if f.name in limited
                     else f"known.ranges.{r.name}-{f.name}" for f, _ in r.valid()]
            goal = "state-save-returns-clause-reads_back"
            goals.append(goal)
            body += f"\npub {goal} {{𝓁}} : {goal}-goal {{𝓁}}\n{goal} known rest =\n  again known.args.{r.name}.now rest\n    ("
            body += (",\n     ").join(known) + ")\n"
        self.goals = goals
        needs = [g + "-goal" for g in goals]
        items = sorted(set(re.findall(r"sized (decode_\w+)", body)))
        opened = sorted({f"{d}code_{r.name}" for r in self.all for d in ("en", "de")}
                        | {f"decode_{f.name_of}s" for f in self.arrays})
        head = f"""-- Generated by tools/gen/state.py. Do not edit.
--
-- crates/{self.name}/src/state.rt writes and reads what specs/State.antt says.
from RattleGenerated.Prelude use ThisTarget
mod State ⦃this_target : ThisTarget⦄ where

{"from Rattle.codec.specs use " + ", ".join(items) + chr(10) if items else ""}from Rattle.codec.specs.Lemmas.RoundTrip use and_then-pair{", sized" * bool(items)}
from Rattle.{self.name}.crate.needs use
    {(',' + chr(10) + '    ').join(needs)}
"""
        if opened:
            head += f"from Rattle.{self.name}.specs.State use\n{lines(opened)}\n"
        if self.fits:
            head += f"from Rattle.{self.name}.specs.Lemmas.State use again\n"
        if self.arrays:
            shut = sorted(set(re.findall(r"encode_\w+", "".join(re.findall(r"let all_.*?= grind", body, re.S)))))
            own = {f"encode_{r.name}" for r in self.all}
            inner = {f"encode_{f.name_of}": f.crate(self.name) for f in self.inner}
            head += "".join(f"from Rattle.{inner[n]}.specs.State use {n}\n" for n in shut if n in inner)
            head += f"from Rattle.codec.specs use {', '.join(n for n in shut if n not in own and n not in inner)}\n"
            head += "from Rattle.core.specs.Lemmas.Auto use auto\nfrom std.List use append-nil, append_assoc, ◌++◌\n"
            if "length-replicate" in body:
                head += "from native.List use length-replicate\n"
            return head + """from std.Path use refl, sym, ◌≡◌

ruleset joined = (auto, append-nil, append_assoc)
""" + body
        return head + "from std.List use append_assoc\nfrom std.Path use refl, sym\n" + body

    def proof_save(self, r):
        seen, writes, loops = {}, [], ""

        def step(name):
            seen[name] = seen.get(name, 0) + 1
            return name if seen[name] == 1 else f"{name}-{seen[name]}"
        for f in r.kept:
            if f.enum:
                writes.append(f"known.{f.kind}_tag.ensures.tag")
            if f.record and f.count:
                writes.append(f"all_{f.name}")
                parts = [g.encoded(f"known.args.{r.name}.now") for g in r.kept[:r.kept.index(f) + 1]]
                loops += f"  let all_{f.name} : known.loop-{f.name_of}.out ≡\n    known.args.out.old ++ ({(chr(10) + '      ++ ').join(parts)})\n    = grind joined in\n"
            elif f.record:
                writes.append(f"known.{step('save' if f.crate(self.name) != self.name else 'save_' + f.name_of)}.ensures.bytes")
            else:
                writes.append(f"known.{step('put_' + f.base)}.ensures.bytes")
        goal = f"state-save{'' if r is self.chip else '_' + r.name}-returns-clause-bytes"
        opened = f"unfolding encode_{r.name}\n"
        return goal, f"\npub {goal} {{𝓁}} : {goal}-goal {{𝓁}}\n{opened}{goal} known =\n{loops}  simp ({JOIN.join(writes[::-1] + ['append_assoc'])})\n    refl\n"

    def proof_load(self, r):
        seen, reads = {}, []

        def step(name):
            seen[name] = seen.get(name, 0) + 1
            return name if seen[name] == 1 else f"{name}-{seen[name]}"
        for f in r.kept:
            if f.numbers and f.base != "bytes":
                fact = f"(omega known.ranges.{r.name}-{f.name}-length)" if r.name in self.placed else "(length-replicate _ _)"
                reads.append(f"sized decode_{f.base[:-1]} {f.count} {fact} known.{step(f.base)}.ensures.reads")
            elif f.numbers:
                reads.append(f"sym known.{step(f.base)}.ensures.reads")
            elif f.record and f.crate(self.name) != self.name:
                reads.append(f"sym known.{step('load')}.ensures.reads")
            elif f.record and f.count:
                reads += [f"sym known.{step('load_' + f.name_of)}.ensures.reads" for _ in range(f.count)]
            elif f.record and f.name_of in self.placed:
                reads.append(f"sym known.{step('load_' + f.name_of)}.ensures.reads")
            elif f.record:
                reads.append(f"sym known.load_{f.name_of}-{f.name}.ensures.reads")
            else:
                method = f"below{'' if f.base == 'u8' else '_' + f.base}" if f.limit else f.base
                if f.enum:
                    reads += [f"sym known.{step(method)}.ensures.reads", f"known.{f.kind}_of-{f.name}.ensures.of"]
                else:
                    reads.append(f"sym known.{method}-{f.name}.ensures.reads")
        goal = f"state-load{'' if r is self.chip else '_' + r.name}-returns-clause-reads"
        opened = [f"decode_{r.name}"]
        opened += [f"decode_{f.name_of}s" for f in r.kept if f.record and f.count]
        first = [f"known.end-{r.name}"] if r.name in self.placed else []
        opened = f"unfolding {' '.join(opened)}\n" if opened else ""
        return goal, f"\npub {goal} {{𝓁}} : {goal}-goal {{𝓁}}\n{opened}{goal} known =\n  simp ({JOIN.join(first + reads + ['and_then-pair'])})\n    refl\n"

    def invariants(self):
        """The loops that write a list of records."""
        def base(r):
            return "state-save" + ("" if r is self.chip else "_" + r.name)
        holders = [r for r in self.all if any(f.record and f.count for f in r.kept)]
        records = sorted({f"encode_{f.name_of}" for f in self.arrays})
        body, used = "", set(records)
        for r in holders:
            args = f"now.args.{r.name}.now"
            body += f"\nabbrev pub {base(r)} {{𝓁}} : {base(r)}-given {{𝓁, _}}\n{base(r)} = record {{\n"
            for i, f in enumerate(r.kept):
                if not (f.record and f.count):
                    continue
                parts = [g.encoded(args) for g in r.kept[:i + 1]]
                used |= {w for p in parts for w in re.findall(r"encode_\w+", p)}
                body += f"""  loop-{f.name_of} = λ now.
    now.out.old ++ encode_all encode_{f.name_of} now.{f.name_of}-iterator
      ≡ now.args.out.old ++ ({(chr(10) + "        ++ ").join(parts)});
"""
            body += "}\n"
        out = f"""-- Generated by tools/gen/state.py. Do not edit.
from RattleGenerated.Prelude use ThisTarget
mod invariants ⦃this_target : ThisTarget⦄ where

from Rattle.{self.name}.crate.given use
{lines([base(r) + "-given" for r in holders])}
"""
        inner = {f"encode_{f.name_of}": f.crate(self.name) for f in self.inner}
        own = {f"encode_{r.name}" for r in self.all}
        out += f"from Rattle.codec.specs use\n{lines(sorted(used - own - set(inner) | {'encode_all'}))}\n"
        for name in sorted(used & set(inner)):
            out += f"from Rattle.{inner[name]}.specs.State use {name}\n"
        out += f"from Rattle.{self.name}.specs.State use\n{lines(sorted(used & own))}\n"
        out += "from std.List use ◌++◌\nfrom std.Path use ◌≡◌\n"
        return out + "\n-- What was written and what is still to be written are always the whole." + body

    def files(self):
        return {
            **({"proofs/Invariants.antt": self.invariants()} if self.arrays else {}),
            "src/state.rt": self.code(),
            "specs/State.antt": self.specification(),
            "specs/Lemmas/State.antt": self.lemmas(),
            "proofs/State.antt": self.proofs(),
        }


def main():
    stale = []
    for name, (about, fits, table) in CHIPS.items():
        for path, text in Crate(name, about, fits, table).files().items():
            path = ROOT / "crates" / name / path
            if path.exists() and path.read_text() == text:
                continue
            stale.append(str(path.relative_to(ROOT)))
            if "--check" not in sys.argv:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
    for path in stale:
        print(("stale: " if "--check" in sys.argv else "wrote ") + path)
    return 1 if stale and "--check" in sys.argv else 0


if __name__ == "__main__":
    sys.exit(main())
