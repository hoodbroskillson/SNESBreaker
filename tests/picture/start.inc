; What both programs begin with: the header, the vectors and a known state.
.p816
.smart

.segment "HEADER"
        .byte "SNESBREAKER PICTURE  "   ; 21 characters
        .byte $20, $00, $07, $00, $01, $00, $00
        .word $FFFF, $0000              ; checksum and its complement: not used
        .word 0, 0, stop, stop, stop, stop, 0, stop
        .word 0, 0, stop, 0, stop, stop, reset, stop

.segment "CODE"
stop:   rti

reset:  sei
        clc
        xce
        rep #$38                        ; 16-bit registers, no decimal mode
        ldx #$1FFF
        txs
        lda #$0000
        tcd
        sep #$20
        pha
        plb
        lda #$80                        ; blank the screen
        sta $2100
        stz $4200
        stz $420C
        ldx #$2101                      ; clear the registers, writing twice for those that take two
@clear: stz $00,x
        stz $00,x
        inx
        cpx #$2134
        bne @clear
        lda #$80
        sta $2115
        jmp main
