; Timers that never hit: HTIME 340, and dot 153 of a frame's last line and of the short line.
; Nor does a match on another line. $00-$05 hold the flag after a frame or two each.
.include "common.inc"
on_nmi: rti
on_irq: rti
.macro try mode, across, down, place, frames
        ldx #across
        stx $4207
        ldx #down
        stx $4209
        lda #mode
        sta $4200
        lda $4211
        ldy #frames
:       lda $4210
        bpl :-
        dey
        bne :-
        lda $4211
        and #$80
        sta place
.endmacro
start:
        try $10, 339, 0, $00, 1
        try $10, 340, 0, $01, 1
        try $30, 153, 261, $02, 3
        try $30, 152, 261, $03, 2
        try $30, 153, 260, $04, 2
        try $30, 153, 262, $05, 2
        lda $4211
        ldx #153                ; the short line comes in every second frame
        stx $4207
        ldx #240
        stx $4209
        lda $4211
        lda #0
        sta $06
        ldy #4
frame:
:       lda $4212
        bpl :-
:       lda $4212
        bmi :-
        lda $4211
        and #$80
        beq :+
        inc $06
:       dey
        bne frame
        lda #$01
        sta $07
        jmp done
