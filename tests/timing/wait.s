; WAI with the I flag set goes on without an interrupt, which shows the clock at which the timer's
; flag was set. Each row of the table is $4200, HTIME and VTIME.
.include "common.inc"
on_nmi: rti
on_irq:
        lda $4211
        rti
start:
        ldy #0
next:
        lda table,y
        beq finish
        sta $4200
        ldx table+1,y
        stx $4207
        ldx table+3,y
        stx $4209
        lda $4211
        .repeat 3               ; several phases for each
        wai
        nop
        lda $4211
        nop
        .endrepeat
        iny
        iny
        iny
        iny
        iny
        bra next
finish:
        lda #$10                ; the same with the interrupt taken
        sta $4200
        ldx #100
        stx $4207
        lda $4211
        cli
        .repeat 4
        wai
        nop
        .endrepeat
        jmp done
.macro row mode, across, down
        .byte mode
        .word across, down
.endmacro
table:
        row $10, 0, 0
        row $10, 1, 0
        row $10, 50, 0
        row $10, 153, 0
        row $10, 322, 0
        row $10, 337, 0
        row $10, 338, 0
        row $10, 339, 0
        row $20, 77, 90         ; HTIME does not matter
        row $30, 0, 95
        row $30, 200, 97
        row $30, 339, 99
        .byte 0
