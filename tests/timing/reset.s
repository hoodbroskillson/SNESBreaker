; What RESET keeps: DMA's registers and WRAM; and where the beam is after it.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda $00
        cmp #$A5
        beq again
        lda #$A5
        sta $00
        lda #$3C
        sta $4315
        sta $4202               ; a factor for later
        lda #$81
        sta $4200
        sta $420D
:       bra :-
again:
        lda $4315
        sta $01
        lda #$02
        sta $4203
        nop
        nop
        nop
        nop
        lda $4216
        sta $02
        jmp done
