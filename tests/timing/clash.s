; HDMA against DMA. Channel 0 does both: its DMA dies as HDMA begins. Then channel 1 does a DMA
; that HDMA on channel 0 only holds up.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
:       lda $4212
        bpl :-
        channel 0, $00, $22, table, $00, 0
        lda #$01
        sta $420C
:       lda $4212
        bmi :-
        ldx #$0800              ; more than a line's worth
        stx $4305
        lda #$01
        sta $420B
        nop
        ldx $4305
        stx $00
        channel 1, $08, $22, table, $00, $0400
        lda #$02
        sta $420B
        nop
        ldx $4315
        stx $02
        jmp done
table:  .byte $7F, 0, $7F, 0, $00
