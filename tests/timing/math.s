; Results on the first cycle at which they are documented to be there: the eighth and sixteenth
; CPU cycle after the write.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda #$C7
        sta $4202
        lda #$B3
        sta $4203
        nop
        nop
        lda $4216               ; read in cycle 8
        sta $00
        lda $4217
        sta $01
        ldx #$FEDC
        stx $4204
        lda #$3B
        sta $4206
        .repeat 6
        nop
        .endrepeat
        lda $4214               ; cycle 16
        sta $02
        lda $4215
        sta $03
        ldx $4216
        stx $04
        lda #$00                ; by nothing
        sta $4206
        .repeat 8
        nop
        .endrepeat
        ldx $4214
        stx $06
        ldx $4216
        stx $08
        jmp done
