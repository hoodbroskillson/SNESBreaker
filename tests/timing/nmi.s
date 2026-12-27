; NMI turned on in the middle of vertical blank, with its flag up and with its flag read; NMI
; that comes in a long DMA; and IRQ around CLI, RTI and PLP. on_nmi counts in $20.
.include "common.inc"
start:
        stz $20
        jsr blank
        lda #$80
        sta $4200               ; the flag is up: NMI
        nop
        nop
        lda $20
        sta $00
        stz $4200
        stz $20
        jsr blank
        lda $4210
        lda #$80
        sta $4200               ; the flag was read: none
        nop
        nop
        lda $20
        sta $01
        stz $4200
        stz $20
        jsr blank               ; the flag is down again on line 0
:       lda $4212
        bmi :-
        lda #$80
        sta $4200
        nop
        nop
        lda $20
        sta $02
; A DMA from before vertical blank until after it is over: 65536 bytes are 1.47 frames.
        lda $4210
:       lda $4212
        bpl :-
:       lda $4212
        bmi :-
        lda $4210
        stz $20
        channel 0, $08, $22, zero, $00, 0
        lda #$01
        sta $420B
        nop
during: nop
        nop
        nop
        lda $20
        sta $03
        stz $4200
; IRQ is pending all the time from here, until on_irq reads $4211.
        stz $21
        ldx #1
        stx $4207
        lda #$10
        sta $4200
        ldy #200
:       dey
        bne :-
        cli
        inc $21                 ; still runs: CLI took effect too late
        nop
        lda $22
        sta $04
        sei
        ldy #200
:       dey
        bne :-
        lda #$00                ; P without I, for PLP
        pha
        plp
        rep #$10
        sei
        jmp done
zero:   .byte 0
blank:                          ; returns in line 226 or after, $4210 not read
:       lda $4212
        bmi :-
:       lda $4212
        bpl :-
        ldy #200
:       dey
        bne :-
        rts
on_nmi:
        inc $20
        rti
on_irq:
        pha
        lda $21
        sta $22
        lda $4211
        pla
        rti
