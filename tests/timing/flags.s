; $4210 to $4212 read over and over: $4211 through a frame with the timer at dot 100 of every line,
; then $4210, then $4212.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda #$10
        sta $4200
        ldx #100
        stx $4207
        ldy #40
timer:
        .repeat 60
        lda $4211
        .endrepeat
        dey
        beq :+
        jmp timer
:
        ldy #250
status:
        .repeat 60
        lda $4212
        .endrepeat
        dey
        beq :+
        jmp status
:
        ldy #500
blank:
        .repeat 60
        lda $4210
        .endrepeat
        dey
        beq :+
        jmp blank
:
        jmp done
