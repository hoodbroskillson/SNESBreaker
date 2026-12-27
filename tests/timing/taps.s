; Both data lines of both ports: the strobe up, twenty bits by hand from $4016 and $4017 into
; $00 and on, and then what the automatic reading found.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda #$01
        sta $4016
        lda $4016
        sta $00
        lda $4017
        sta $01
        stz $4016
        ldx #0
:       lda $4016
        sta $02,x
        lda $4017
        sta $16,x
        inx
        cpx #20
        bne :-
        lda #$01
        sta $4200
:       lda $4212
        lsr
        bcc :-
:       lda $4212
        lsr
        bcs :-
        ldx $4218
        stx $2A
        ldx $421A
        stx $2C
        ldx $421C
        stx $2E
        ldx $421E
        stx $30
        jmp done
