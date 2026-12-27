"""A small assembler for the SPC700, for the instructions that driver.spc uses.

One instruction a line, `name:` labels, `name = value` constants, `.byte`, `.word`; `;` starts a comment.
A direct page operand is written plain, an absolute one with `!`, as in the maker's manual.
"""
import re
import struct

# operand shapes: d direct page, i immediate, a absolute, r branch distance
TABLE = {}


def _op(text):
    for part in text.split("|"):
        shape, code = part.rsplit("=", 1)
        TABLE[shape.strip()] = int(code, 16)


_op("mov a,#i=E8|mov a,(x)=E6|mov a,d=E4|mov a,d+x=F4|mov a,!a=E5|mov a,!a+x=F5|mov a,!a+y=F6|mov a,[d]+y=F7")
_op("mov x,#i=CD|mov x,d=F8|mov x,!a=E9|mov y,#i=8D|mov y,d=EB|mov y,!a=EC|mov y,d+x=FB")
_op("mov d,a=C4|mov d+x,a=D4|mov !a,a=C5|mov !a+x,a=D5|mov !a+y,a=D6|mov [d]+y,a=D7|mov d,x=D8|mov d,y=CB")
_op("mov d+x,y=DB|mov a,x=7D|mov a,y=DD|mov x,a=5D|mov y,a=FD|mov sp,x=BD|mov d,d=FA|mov d,#i=8F")
_op("adc a,#i=88|adc a,d=84|adc a,d+x=94|sbc a,#i=A8|sbc a,d=A4|sbc a,d+x=B4|cmp a,#i=68|cmp a,d=64")
_op("cmp a,d+x=74|cmp x,#i=C8|cmp x,d=3E|cmp y,#i=AD|cmp y,d=7E|cmp d,#i=78|cmp d,d=69")
_op("and a,#i=28|and a,d=24|or a,#i=08|or a,d=04|eor a,#i=48|eor a,d=44")
_op("inc a=BC|inc d=AB|inc x=3D|inc y=FC|dec a=9C|dec d=8B|dec x=1D|dec y=DC")
_op("asl a=1C|asl d=0B|lsr a=5C|lsr d=4B|rol a=3C|rol d=2B|ror a=7C|ror d=6B|xcn a=9F")
_op("movw ya,d=BA|movw d,ya=DA|incw d=3A|decw d=1A|addw ya,d=7A|subw ya,d=9A|cmpw ya,d=5A")
_op("mul ya=CF|div ya,x=9E|bra r=2F|beq r=F0|bne r=D0|bcs r=B0|bcc r=90|bmi r=30|bpl r=10")
_op("dbnz d,r=6E|dbnz y,r=FE|cbne d,r=2E|jmp !a=5F|jmp [!a+x]=1F|call !a=3F|ret=6F|nop=00")
_op("push a=2D|push x=4D|push y=6D|pop a=AE|pop x=CE|pop y=EE|clrc=60|setc=80|clrp=20|di=C0")


def _shape(operand, target):
    """The shape of one operand, and its expression or None."""
    s = operand.strip()
    if s in ("a", "x", "y", "ya", "sp", "(x)"):
        return s, None
    if s.startswith("#"):
        return "#i", s[1:]
    m = re.fullmatch(r"\[!(.+)\+x\]", s)
    if m:
        return "[!a+x]", m[1]
    m = re.fullmatch(r"\[(.+)\]\+y", s)
    if m:
        return "[d]+y", m[1]
    m = re.fullmatch(r"(!?)(.+?)(\+[xy])?", s)
    kind = "!a" if m[1] else "r" if target else "d"
    return kind + (m[3] or ""), m[2]


def assemble(text, base, names=()):
    """The bytes of the program, and its labels."""
    names = dict(names)
    items, at = [], base
    for number, line in enumerate(text.split("\n"), 1):
        line = line.split(";")[0].strip()
        while True:
            m = re.match(r"(\w+):\s*", line)
            if not m:
                break
            names[m[1]] = at
            line = line[m.end():]
        if not line:
            continue
        m = re.fullmatch(r"(\w+)\s*=\s*(.+)", line)
        if m:
            names[m[1]] = _value(m[2], names)
            continue
        word, _, rest = line.partition(" ")
        if word in (".byte", ".word"):
            values = rest.split(",")
            size = len(values) * (1 if word == ".byte" else 2)
            items.append((at, number, word, values, None))
            at += size
            continue
        operands = [o for o in rest.split(",") if o.strip()]
        shapes, values = [], []
        for i, o in enumerate(operands):
            last = i == len(operands) - 1
            branch = last and (word == "bra" or word in ("dbnz", "cbne") or (word[0] == "b" and len(word) == 3))
            shape, value = _shape(o, branch)
            shapes.append(shape)
            if value is not None:
                values.append((shape, value))
        key = (word + " " + ",".join(shapes)).strip()
        if key not in TABLE:
            raise SyntaxError(f"line {number}: {line!r} is {key!r}")
        items.append((at, number, key, values, TABLE[key]))
        at += 1 + sum(2 if "!" in s else 1 for s, _ in values)
    out = bytearray()
    for at, number, key, values, code in items:
        if key == ".byte":
            out += bytes(_value(v, names) & 0xFF for v in values)
            continue
        if key == ".word":
            out += b"".join(struct.pack("<H", _value(v, names) & 0xFFFF) for v in values)
            continue
        out.append(code)
        if key in ("mov d,d", "mov d,#i", "cmp d,#i", "cmp d,d"):
            values = values[::-1]
        size = 1 + sum(2 if "!" in s else 1 for s, _ in values)
        for shape, expression in values:
            v = _value(expression, names)
            if "!" in shape:
                out += struct.pack("<H", v)
            elif shape == "r":
                v -= at + size
                if not -128 <= v < 128:
                    raise SyntaxError(f"line {number}: branch of {v}")
                out.append(v & 0xFF)
            else:
                if not -128 <= v < 256:
                    raise SyntaxError(f"line {number}: {v} does not fit a byte")
                out.append(v & 0xFF)
    return bytes(out), names


def _value(expression, names):
    expression = expression.strip()
    if expression[0] in "<>":
        v = _value(expression[1:], names)
        return v & 0xFF if expression[0] == "<" else v >> 8
    return int(eval(expression.replace("$", "0x"), {"__builtins__": {}}, names))
