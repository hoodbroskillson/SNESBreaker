; Waits for each frame in a loop, for tests/test_leap.py. LOOP is the kind of loop, HDMA whether a table runs
; meanwhile, ENABLE goes to $4200, MASKED leaves IRQ off, and ACK says whether the handler reads $4210.
.include "common.inc"
ticks = $10
work = $20
on_nmi:
        rep #$30
        pha
        phx
        sep #$20
.if ACK
        lda $4210
.endif
        inc work
        lda work
        sta $2140
        lda $2141
        sta work + 1
        ldx $4218
        stx work + 2
        lda #1
        sta ticks
        sta ticks + 1
        stz $2100
        rep #$20
        plx
        pla
        rti
on_irq: rep #$30
        pha
        sep #$20
        lda $4211
        inc work + 4
        lda $213F
        lda $2137
        lda $213C
        sta work + 5
        rep #$20
        pla
        rti
start:
.a8
.i16
        lda #SETINI
        sta $2133
        ldx #0
        stx ticks
        ldx #77
        stx $4207
        ldx #100
        stx $4209
.if HDMA
        channel 3, $02, $22, table, $00, 0
        lda #$08
        sta $420C
.endif
        lda $4210
        lda #ENABLE
        sta $4200
.if !MASKED
        cli
.endif
again:
.if LOOP = 0                    ; one byte of the direct page, as Super Mario World waits
:       lda ticks
        beq :-
.elseif LOOP = 1                ; an absolute address and a comparison
:       lda a:ticks
        cmp #1
        bne :-
.elseif LOOP = 2                ; 16 bits, from the other end of WRAM's banks
:       rep #$20
        lda f:$7E0000 + ticks
        sep #$20
        beq :-
.elseif LOOP = 3                ; an address with an effect, so it cannot be leapt over
:       lda $4212
        lda ticks
        beq :-
.elseif LOOP = 4                ; a loop that counts its turns
:       inc work + 8
        lda ticks
        beq :-
.elseif LOOP = 5                ; a loop that counts only in a register
:       inx
        lda ticks
        beq :-
.elseif LOOP = 6                ; one that nothing ends
:       bra :-
.endif
        stx work + 10
        ldx #0
        stx ticks
        ldx #200
:       dex
        bne :-
        jmp again
table:  .byte $03, 1, 2, $82, 3, 4, 5, 6, $20, 7, 8, $7F, 9, 9, $00
