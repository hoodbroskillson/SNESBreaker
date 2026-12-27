; The beam's place as $2137 and $4201 latch it, all along a line.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda #$80
        sta $4201
        ldy #40
loop:
        lda $2137
        lda $213F
        lda $213C
        xba
        lda $213C
        xba
        nop                     ; A is the place by $2137
        stz $4201
        lda #$80
        sta $4201
        lda $213F
        lda $213C
        xba
        lda $213C
        xba
        nop                     ; by $4201
        lda $0000
        dey
        bne loop
        jmp done
