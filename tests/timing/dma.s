; What a DMA of three bytes costs, from every place on its 8-clock grid. Each STA $420B is followed
; by an instruction whose second cycle has 6 clocks (NOP) or 8 (LDA #). In between, NOPs of
; 14 clocks move the program along the grid.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        channel 0, $08, $22, data, $00, 3
        channel 1, $08, $22, data, $00, 3
        ldx #3
        .repeat 16, I
        lda #$01
        sta $420B
        nop
        stx $4305
        .repeat I & 3
        nop
        .endrepeat
        .endrepeat
        .repeat 16, I
        lda #$01
        sta $420B
        lda #$00
        stx $4305
        .repeat I & 3
        nop
        .endrepeat
        .endrepeat
        .repeat 4, I            ; two channels
        lda #$03
        sta $420B
        nop
        stx $4305
        stx $4315
        .repeat I & 3
        nop
        .endrepeat
        .endrepeat
        jmp done
data:   .byte 0
