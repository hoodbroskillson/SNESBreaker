#!/usr/bin/env python3
"""Writes crates/cpu/src/decode.rt: the 65C816's opcode matrix and the bus program of each
addressing mode.

Source: WDC W65C816S datasheet, table 5-7 (instruction operation) and the opcode matrix.
The result is pinned, cycle by cycle, by SingleStepTests/65816 (tests/test_cpu.py).

    python3 tools/gen/decode65816.py > crates/cpu/src/decode.rt
"""
MATRIX = """
BRK.INT ORA.IZX COP.INT ORA.SR  TSB.DPM ORA.DP  ASL.DPM ORA.IDL PHP.PSH ORA.IMM ASL.IMP PHD.PSH TSB.ABM ORA.ABS ASL.ABM ORA.LNG
BPL.REL ORA.IZY ORA.IZP ORA.ISY TRB.DPM ORA.DPX ASL.DXM ORA.ILY CLC.IMP ORA.ABY INC.IMP TCS.IMP TRB.ABM ORA.ABX ASL.AXM ORA.LNX
JSR.JSR AND.IZX JSL.JSL AND.SR  BIT.DP  AND.DP  ROL.DPM AND.IDL PLP.PUL AND.IMM ROL.IMP PLD.PUL BIT.ABS AND.ABS ROL.ABM AND.LNG
BMI.REL AND.IZY AND.IZP AND.ISY BIT.DPX AND.DPX ROL.DXM AND.ILY SEC.IMP AND.ABY DEC.IMP TSC.IMP BIT.ABX AND.ABX ROL.AXM AND.LNX
RTI.RTI EOR.IZX WDM.WDM EOR.SR  MVP.BLK EOR.DP  LSR.DPM EOR.IDL PHA.PSH EOR.IMM LSR.IMP PHK.PSH JMP.JAB EOR.ABS LSR.ABM EOR.LNG
BVC.REL EOR.IZY EOR.IZP EOR.ISY MVN.BLK EOR.DPX LSR.DXM EOR.ILY CLI.IMP EOR.ABY PHY.PSH TCD.IMP JML.JLG EOR.ABX LSR.AXM EOR.LNX
RTS.RTS ADC.IZX PER.PER ADC.SR  STZ.DPW ADC.DP  ROR.DPM ADC.IDL PLA.PUL ADC.IMM ROR.IMP RTL.RTL JMI.JIN ADC.ABS ROR.ABM ADC.LNG
BVS.REL ADC.IZY ADC.IZP ADC.ISY STZ.DXW ADC.DPX ROR.DXM ADC.ILY SEI.IMP ADC.ABY PLY.PUL TDC.IMP JMI.JIX ADC.ABX ROR.AXM ADC.LNX
BRA.REL STA.IXW BRL.RLL STA.SRW STY.DPW STA.DPW STX.DPW STA.ILW DEY.IMP BIM.IMM TXA.IMP PHB.PSH STY.ABW STA.ABW STX.ABW STA.LNW
BCC.REL STA.IYW STA.IPW STA.SYW STY.DXW STA.DXW STX.DYW STA.LYW TYA.IMP STA.AYW TXS.IMP TXY.IMP STZ.ABW STA.AXW STZ.AXW STA.LXW
LDY.IMM LDA.IZX LDX.IMM LDA.SR  LDY.DP  LDA.DP  LDX.DP  LDA.IDL TAY.IMP LDA.IMM TAX.IMP PLB.PUL LDY.ABS LDA.ABS LDX.ABS LDA.LNG
BCS.REL LDA.IZY LDA.IZP LDA.ISY LDY.DPX LDA.DPX LDX.DPY LDA.ILY CLV.IMP LDA.ABY TSX.IMP TYX.IMP LDY.ABX LDA.ABX LDX.ABY LDA.LNX
CPY.IMM CMP.IZX REP.REP CMP.SR  CPY.DP  CMP.DP  DEC.DPM CMP.IDL INY.IMP CMP.IMM DEX.IMP WAI.WAI CPY.ABS CMP.ABS DEC.ABM CMP.LNG
BNE.REL CMP.IZY CMP.IZP CMP.ISY PEI.PEI CMP.DPX DEC.DXM CMP.ILY CLD.IMP CMP.ABY PHX.PSH STP.STP JMI.JIL CMP.ABX DEC.AXM CMP.LNX
CPX.IMM SBC.IZX SEP.REP SBC.SR  CPX.DP  SBC.DP  INC.DPM SBC.IDL INX.IMP SBC.IMM NOP.IMP XBA.XBA CPX.ABS SBC.ABS INC.ABM SBC.LNG
BEQ.REL SBC.IZY SBC.IZP SBC.ISY PEA.PEA SBC.DPX INC.DXM SBC.ILY SED.IMP SBC.ABY PLX.PUL XCE.IMP JSI.JSI SBC.ABX INC.AXM SBC.LNX
"""
# One bus cycle each. "if": the cycle is skipped unless its condition holds.
MICRO = """
END  the instruction is over
OPL  operand byte 0
OPH  operand byte 1
OPB  operand byte 2
OPW  operand byte 1, if the operation is 16 bits wide
IO   internal
IOD  internal, if DL is not zero
IOX  internal, if indexing crosses a page or X/Y are 16 bits wide
PL   pointer byte 0
PH   pointer byte 1
PB   pointer byte 2
RL   data low
RH   data high, if wide
WL   store low
WH   store high, if wide
MIO  read-modify-write's internal cycle (a write without VDA in emulation mode)
BH   write back high, if wide
BL   write back low
SH   push high, if wide
SL   push low
SCH  push PCH
SCL  push PCL
SB   push PBR
SBN  push PBR, if native
SP   push P
LL   pull low
LH   pull high, if wide
LCL  pull PCL
LCH  pull PCH
LB   pull PBR
LBN  pull PBR, if native
LP   pull P
VL   vector low
VH   vector high
BT   internal, if the branch is taken
BX   internal, if taken across a page in emulation mode
MR   block move read
MW   block move write
WT   internal, repeated until an interrupt line is active
HLT  internal, repeated until reset
"""
MODES = {
 'IMP':'IO', 'WDM':'IO', 'XBA':'IO IO', 'WAI':'IO WT IO', 'STP':'IO HLT',
 'IMM':'OPL OPW', 'REP':'OPL IO',
 'DP':'OPL IOD RL RH', 'DPX':'OPL IOD IO RL RH', 'DPY':'OPL IOD IO RL RH',
 'DPW':'OPL IOD WL WH', 'DXW':'OPL IOD IO WL WH', 'DYW':'OPL IOD IO WL WH',
 'DPM':'OPL IOD RL RH MIO BH BL', 'DXM':'OPL IOD IO RL RH MIO BH BL',
 'IZX':'OPL IOD IO PL PH RL RH', 'IXW':'OPL IOD IO PL PH WL WH',
 'IZP':'OPL IOD PL PH RL RH', 'IPW':'OPL IOD PL PH WL WH',
 'IZY':'OPL IOD PL PH IOX RL RH', 'IYW':'OPL IOD PL PH IO WL WH',
 'IDL':'OPL IOD PL PH PB RL RH', 'ILW':'OPL IOD PL PH PB WL WH',
 'ILY':'OPL IOD PL PH PB RL RH', 'LYW':'OPL IOD PL PH PB WL WH',
 'SR':'OPL IO RL RH', 'SRW':'OPL IO WL WH',
 'ISY':'OPL IO PL PH IO RL RH', 'SYW':'OPL IO PL PH IO WL WH',
 'ABS':'OPL OPH RL RH', 'ABW':'OPL OPH WL WH', 'ABM':'OPL OPH RL RH MIO BH BL',
 'ABX':'OPL OPH IOX RL RH', 'AXW':'OPL OPH IO WL WH', 'AXM':'OPL OPH IO RL RH MIO BH BL',
 'ABY':'OPL OPH IOX RL RH', 'AYW':'OPL OPH IO WL WH',
 'LNG':'OPL OPH OPB RL RH', 'LNW':'OPL OPH OPB WL WH',
 'LNX':'OPL OPH OPB RL RH', 'LXW':'OPL OPH OPB WL WH',
 'REL':'OPL BT BX', 'RLL':'OPL OPH IO',
 'JAB':'OPL OPH', 'JLG':'OPL OPH OPB', 'JIN':'OPL OPH PL PH', 'JIL':'OPL OPH PL PH PB',
 'JIX':'OPL OPH IO PL PH',
 'JSR':'OPL OPH IO SCH SCL', 'JSL':'OPL OPH SB IO OPB SCH SCL', 'JSI':'OPL SCH SCL OPH IO PL PH',
 'RTS':'IO IO LCL LCH IO', 'RTL':'IO IO LCL LCH LB', 'RTI':'IO IO LP LCL LCH LBN',
 'PSH':'IO SH SL', 'PUL':'IO IO LL LH',
 'PEA':'OPL OPH SH SL', 'PEI':'OPL IOD PL PH SH SL', 'PER':'OPL OPH IO SH SL',
 'BLK':'OPL OPH MR MW IO IO', 'INT':'OPL SBN SCH SCL SP VL VH',
 # Entered without an opcode fetch: NMI, IRQ and RESET.
 'HWI':'IO IO SBN SCH SCL SP VL VH',
}
# Ordered so that the width of an operation is a range test.
OPS = {
 'M': 'ORA AND EOR ADC BIT LDA CMP SBC BIM STA STZ ASL ROL LSR ROR INC DEC TSB TRB PHA PLA',
 'X': 'LDX LDY CPX CPY STX STY PHX PHY PLX PLY',
 'W': 'PHD PLD PEA PEI PER',
 'B': 'PHB PHK PHP PLB PLP WDM REP SEP NOP BRK COP HWI '
      'BPL BMI BVC BVS BRA BCC BCS BNE BEQ BRL JMP JML JMI JSR JSL JSI RTS RTL RTI MVN MVP WAI STP '
      'CLC SEC CLI SEI CLV CLD SED XCE XBA TCS TSC TCD TDC TXA TYA TAX TAY TXY TYX TXS TSX INX INY DEX DEY',
}

def main():
    cells = MATRIX.split()
    assert len(cells) == 256
    out = ['//! Generated by tools/gen/decode65816.py. Do not edit.',
           '//!', '//! The opcode matrix and the bus program of each addressing mode.',
           '//! Source: WDC W65C816S datasheet, table 5-7 and the opcode matrix.',
           '#![dialect(Rust)]', '']
    micro = [l.split(None, 1) for l in MICRO.strip().splitlines()]
    mid = {}
    for i, (n, doc) in enumerate(micro):
        mid[n] = i
        out += ['/// %s.' % doc, 'pub const U_%s: u8 = %d;' % (n, i)]
    out.append('')
    modes = {n: i for i, n in enumerate(MODES)}
    assert len(modes) <= 64
    for n, i in modes.items():
        out.append('pub const MODE_%s: u8 = %d;' % (n, i))
    out.append('')
    ops = {}
    for cls, names in OPS.items():
        for n in names.split():
            ops[n] = len(ops)
            out.append('pub const OP_%s: u8 = %d;' % (n, ops[n]))
        out.append('/// Operations below this one, and not in an earlier class, are of class %s.' % cls)
        out.append('pub const END_%s: u8 = %d;' % (cls, len(ops)))
    def table(name, doc, vals):
        out.extend(['', '/// ' + doc, 'pub const %s: [u8; %d] = [' % (name, len(vals))])
        for r in range(0, len(vals), 16):
            out.append('    ' + ' '.join('%d,' % v for v in vals[r:r+16]))
        out.append('];')
    table('OPCODE_OP', 'The operation of each opcode.', [ops[c.split('.')[0]] for c in cells])
    table('OPCODE_MODE', 'The addressing mode of each opcode.', [modes[c.split('.')[1]] for c in cells])
    prog = []
    for i in range(64):
        p = list(MODES.values())[i].split() if i < len(modes) else []
        assert len(p) <= 8
        prog += ([mid[u] for u in p] + [0]*16)[:16]
    table('PROGRAM', 'Sixteen entries for each mode: what each cycle after the opcode fetch does.', prog)
    print('\n'.join(out))

main()
