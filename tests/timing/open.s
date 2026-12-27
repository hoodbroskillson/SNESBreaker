; What nobody drives: the last byte read, here the high byte of the address in the instruction.
.include "common.inc"
on_nmi: rti
on_irq: rti
.macro keep from, to
        lda from
        sta to
.endmacro
start:
        lda $4210
        keep $4000, $00
        keep $4200, $01
        keep $4211, $02
        keep $4210, $03
        keep $4212, $04
        keep $4016, $05
        keep $4017, $06
        keep $430C, $07
        keep $4300, $08
        keep $5000, $09
        keep $2180 - $40, $0A   ; the sound unit's port, for contrast
        keep $21C2, $0B
; DMA cannot reach registers or, on both ends, WRAM.
        lda #$5A
        sta $1000
        ldx #$1100
        stx $2181
        stz $2183
        lda #$77
        sta $1100
        channel 0, $00, $80, $1000, $7E, 1
        lda #$01
        sta $420B
        nop
        lda $1100
        sta $0C
; A register's own byte does not come through DMA: channel 1's would be $FF.
        channel 0, $00, $80, $4311, $00, 1
        lda #$33
        sta $4311
        ldx #$1100
        stx $2181
        lda #$01
        sta $420B
        nop
        lda $1100
        sta $0D
        ldx $4305               ; the count ends at 0, the address one on
        stx $0E
        ldx $4302
        stx $10
        jmp done
