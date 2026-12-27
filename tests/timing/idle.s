; Nothing but NOPs, in which pauses and the lengths of lines show. SETINI is set by the assembler.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda #SETINI
        sta $2133
loop:
        .repeat 200
        nop
        .endrepeat
        jmp loop
