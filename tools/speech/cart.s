; A cartridge that copies the player to $7F0000 and enters it: for tests, without any other game.
.p816
.smart
.segment "BOOT"
reset:  sei
        clc
        xce
        rep #$30
.a16
.i16
        ldx #$1FFF
        txs
        lda #$7FFF
        ldx #$8000
        ldy #$0000
        mvn #$01, #$7F
        jml $7F0000
.segment "HEADER"
        .byte "TWO LIVES LEFT       "
        .byte $20, $00, $06, $00, $01, $00, $00
        .word $FFFF, $0000
        .word 0, 0, reset, reset, reset, reset, 0, reset
        .word 0, 0, reset, reset, reset, reset, reset, reset
.segment "PAYLOAD"
        .incbin "payload.bin"
