; What every timing program shares. A program defines `start`, `on_nmi` and `on_irq`, and ends in
; `done`. It runs in slow ROM, 8 clocks an access, with 8-bit A and 16-bit X and Y.
.p816
.smart
.segment "HEADER"
        .byte "SNESBREAKER TIMING   "
        .byte $20, $00, $05, $00, $01, $00, $00
        .word $FFFF, $0000
.segment "VECTORS"
        .word 0, 0, reset, reset, reset, on_nmi, 0, on_irq
        .word 0, 0, reset, reset, reset, reset, reset, reset
.segment "CODE"
.a8
.i16
reset:
        sei
        clc
        xce
        rep #$38
        ldx #$1FFF
        txs
        lda #$0000
        tcd
        sep #$20
        jmp start
done:
        bra done

; Sets one DMA channel's first seven registers: mode, port, address, bank, count.
.macro channel n, mode, port, source, bank, count
        lda #mode
        sta $4300 + n * 16
        lda #port
        sta $4301 + n * 16
        ldx #source
        stx $4302 + n * 16
        lda #bank
        sta $4304 + n * 16
        ldx #count
        stx $4305 + n * 16
.endmacro
