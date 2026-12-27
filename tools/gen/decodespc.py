#!/usr/bin/env python3
"""Writes crates/spc/src/decode.rt: the SPC700's opcode matrix and the bus program of each
addressing mode.

Source: https://wiki.superfamicom.org/spc700-reference
The result is pinned, cycle by cycle, by SingleStepTests/spc700 (tests/test_cpu.py).

    python3 tools/gen/decodespc.py > crates/spc/src/decode.rt
"""
MATRIX = """
NOP.IMP  TCALL.TCL SET1.DPM BBS.DBR OR.DP   OR.ABS  OR.IX   OR.IDX  OR.IMM   OR.DD   OR1.BIO   ASL.DPM ASL.ABM PUSHP.PSH TSET1.TST BRK.BRK
BPL.REL  TCALL.TCL CLR1.DPM BBC.DBR OR.DPX  OR.ABX  OR.ABY  OR.IDY  OR.DIM   OR.XY   DECW.WRW  ASL.DXM ASL.IMP DECX.IMP  CMPX.ABS  JMPX.JIX
CLRP.IMP TCALL.TCL SET1.DPM BBS.DBR AND.DP  AND.ABS AND.IX  AND.IDX AND.IMM  AND.DD  OR1N.BIO  ROL.DPM ROL.ABM PUSHA.PSH CBNE.DBR  BRA.REL
BMI.REL  TCALL.TCL CLR1.DPM BBC.DBR AND.DPX AND.ABX AND.ABY AND.IDY AND.DIM  AND.XY  INCW.WRW  ROL.DXM ROL.IMP INCX.IMP  CMPX.DP   CALL.CAL
SETP.IMP TCALL.TCL SET1.DPM BBS.DBR EOR.DP  EOR.ABS EOR.IX  EOR.IDX EOR.IMM  EOR.DD  AND1.BIT  LSR.DPM LSR.ABM PUSHX.PSH TCLR1.TST PCALL.PCL
BVC.REL  TCALL.TCL CLR1.DPM BBC.DBR EOR.DPX EOR.ABX EOR.ABY EOR.IDY EOR.DIM  EOR.XY  CMPW.WCM  LSR.DXM LSR.IMP MOVXA.IMP CMPY.ABS  JMP.JAB
CLRC.IMP TCALL.TCL SET1.DPM BBS.DBR CMP.DP  CMP.ABS CMP.IX  CMP.IDX CMP.IMM  CMP.DDC AND1N.BIT ROR.DPM ROR.ABM PUSHY.PSH DBNZ.DBZ  RET.RET
BVS.REL  TCALL.TCL CLR1.DPM BBC.DBR CMP.DPX CMP.ABX CMP.ABY CMP.IDY CMP.DIC  CMP.XYC ADDW.WRD  ROR.DXM ROR.IMP MOVAX.IMP CMPY.DP   RETI.RTI
SETC.IMP TCALL.TCL SET1.DPM BBS.DBR ADC.DP  ADC.ABS ADC.IX  ADC.IDX ADC.IMM  ADC.DD  EOR1.BIO  DEC.DPM DEC.ABM MOVY.IMM  POPP.POP  MOV.DIM
BCC.REL  TCALL.TCL CLR1.DPM BBC.DBR ADC.DPX ADC.ABX ADC.ABY ADC.IDY ADC.DIM  ADC.XY  SUBW.WRD  DEC.DXM DEC.IMP MOVXS.IMP DIV.DIV   XCN.XCN
EI.IM2   TCALL.TCL SET1.DPM BBS.DBR SBC.DP  SBC.ABS SBC.IX  SBC.IDX SBC.IMM  SBC.DD  LDC.BIT   INC.DPM INC.ABM CMPY.IMM  POPA.POP  STXI.SXI
BCS.REL  TCALL.TCL CLR1.DPM BBC.DBR SBC.DPX SBC.ABX SBC.ABY SBC.IDY SBC.DIM  SBC.XY  LDW.WRD   INC.DXM INC.IMP MOVSX.IMP DAS.IM2   LDXI.LXI
DI.IM2   TCALL.TCL SET1.DPM BBS.DBR STA.DPM STA.ABM STA.IXM STA.IDM CMPX.IMM STX.ABM STC.BST   STY.DPM STY.ABM MOVX.IMM  POPX.POP  MUL.MUL
BNE.REL  TCALL.TCL CLR1.DPM BBC.DBR STA.DXM STA.AXM STA.AYM STA.IYM STX.DPM  STX.DYM STW.WST   STY.DXM DECY.IMP MOVAY.IMP CBNE.DXB DAA.IM2
CLRV.IMP TCALL.TCL SET1.DPM BBS.DBR MOVA.DP MOVA.ABS MOVA.IX MOVA.IDX MOVA.IMM MOVX.ABS NOT1.BNT MOVY.DP MOVY.ABS NOTC.IM2 POPY.POP SLEEP.HLT
BEQ.REL  TCALL.TCL CLR1.DPM BBC.DBR MOVA.DPX MOVA.ABX MOVA.ABY MOVA.IDY MOVX.DP MOVX.DPY MOV.DDM MOVY.DPX INCY.IMP MOVYA.IMP DBNZY.DYB STOP.HLT
"""
MICRO = """
END  the instruction is over
OP1  operand byte 1
OP2  operand byte 2
DR   a read of the next program byte that does not consume it
IO   internal
PL   pointer low
PH   pointer high
RS   read the source operand
RD   read the destination, or the only operand
RH   read the high byte of a word
WR   write the result
WH   write the high byte of a word
SCH  push PCH
SCL  push PCL
SP   push PSW
SD   push a register
LCL  pull PCL
LCH  pull PCH
LP   pull PSW
LD   pull a register
VL   vector low
VH   vector high
BT   internal, if the branch is taken
AGN  internal, and back to the first step: SLEEP and STOP
"""
MODES = {
 'IMP':'DR', 'IM2':'DR IO', 'IMM':'OP1', 'HLT':'DR AGN',
 'DP':'OP1 RD', 'DPM':'OP1 RD WR', 'DPX':'OP1 IO RD', 'DXM':'OP1 IO RD WR',
 'DPY':'OP1 IO RD', 'DYM':'OP1 IO RD WR',
 'ABS':'OP1 OP2 RD', 'ABM':'OP1 OP2 RD WR', 'TST':'OP1 OP2 RD RD WR',
 'ABX':'OP1 OP2 IO RD', 'AXM':'OP1 OP2 IO RD WR', 'ABY':'OP1 OP2 IO RD', 'AYM':'OP1 OP2 IO RD WR',
 'IX':'DR RD', 'IXM':'DR RD WR', 'SXI':'DR IO WR', 'LXI':'DR RD IO',
 'IDX':'OP1 IO PL PH RD', 'IDM':'OP1 IO PL PH RD WR', 'IDY':'OP1 IO PL PH RD', 'IYM':'OP1 PL PH IO RD WR',
 'DD':'OP1 RS OP2 RD WR', 'DDC':'OP1 RS OP2 RD IO', 'DDM':'OP1 RS OP2 WR',
 'DIM':'OP1 OP2 RD WR', 'DIC':'OP1 OP2 RD IO', 'XY':'DR RS RD WR', 'XYC':'DR RS RD IO',
 'WRD':'OP1 RD IO RH', 'WCM':'OP1 RD RH', 'WST':'OP1 RD WR WH', 'WRW':'OP1 RD WR RH WH',
 'BIT':'OP1 OP2 RD', 'BIO':'OP1 OP2 RD IO', 'BST':'OP1 OP2 RD IO WR', 'BNT':'OP1 OP2 RD WR',
 'REL':'OP2 BT BT', 'DBR':'OP1 RD IO OP2 BT BT', 'DXB':'OP1 IO RD IO OP2 BT BT',
 'DBZ':'OP1 RD WR OP2 BT BT', 'DYB':'DR IO OP2 BT BT',
 'JAB':'OP1 OP2', 'JIX':'OP1 OP2 IO PL PH', 'CAL':'OP1 OP2 IO SCH SCL IO IO', 'PCL':'OP1 IO SCH SCL IO',
 'TCL':'DR IO SCH SCL IO VL VH', 'BRK':'DR SCH SCL SP IO VL VH',
 'RET':'DR IO LCL LCH', 'RTI':'DR IO LP LCL LCH', 'PSH':'DR SD IO', 'POP':'DR IO LD',
 'XCN':'DR IO IO IO', 'MUL':'DR' + ' IO' * 7, 'DIV':'DR' + ' IO' * 10,
}
# In ranges, so that a small test picks the part of the code that runs an operation.
OPS = {
 'ALU': 'OR AND EOR CMP ADC SBC MOV',
 'RMW': 'ASL ROL LSR ROR INC DEC SET1 CLR1 TSET1 TCLR1 STC NOT1 DBNZ',
 'STORE': 'STA STX STY STXI',
 'LOAD': 'MOVA MOVX MOVY LDXI CMPX CMPY',
 'BIT': 'OR1 OR1N AND1 AND1N EOR1 LDC',
 'WORD': 'INCW DECW ADDW SUBW CMPW LDW STW',
 'BRANCH': 'BPL BMI BVC BVS BCC BCS BNE BEQ BRA BBS BBC CBNE DBNZY',
 'JUMP': 'JMP JMPX CALL PCALL TCALL BRK RET RETI',
 'STACK': 'PUSHA PUSHX PUSHY PUSHP POPA POPX POPY POPP',
 'OTHER': 'NOP CLRP SETP CLRC SETC CLRV NOTC EI DI MOVXA MOVAX MOVXS MOVSX MOVAY MOVYA INCX DECX INCY DECY '
          'DAA DAS XCN MUL DIV SLEEP STOP',
}

def main():
    cells = MATRIX.split()
    assert len(cells) == 256, len(cells)
    out = ['//! Generated by tools/gen/decodespc.py. Do not edit.',
           '//!', '//! The opcode matrix and the bus program of each addressing mode.',
           '//! Source: https://wiki.superfamicom.org/spc700-reference',
           '#![dialect(Rust)]', '']
    mid = {}
    for i, line in enumerate(MICRO.strip().splitlines()):
        n, doc = line.split(None, 1)
        mid[n] = i
        out += ['/// %s.' % doc, 'pub const U_%s: u8 = %d;' % (n, i)]
    out.append('')
    modes = {n: i for i, n in enumerate(MODES)}
    assert len(modes) <= 64
    out += ['pub const MODE_%s: u8 = %d;' % (n, i) for n, i in modes.items()] + ['']
    ops = {}
    for cls, names in OPS.items():
        for n in names.split():
            ops[n] = len(ops)
            out.append('pub const OP_%s: u8 = %d;' % (n, ops[n]))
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
        prog += ([mid[u] for u in p] + [0]*16)[:16]
    table('PROGRAM', 'Sixteen entries for each mode: what each cycle after the opcode fetch does.', prog)
    print('\n'.join(out))

main()
