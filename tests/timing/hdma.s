; One frame of HDMA over a field of NOPs. KIND chooses the channels.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
:       lda $4212
        bpl :-
.if KIND = 0                    ; direct: one byte on line 0, idle for two, two bytes a line, end
        channel 3, $02, $22, direct, $00, 0
        lda #$08
.elseif KIND = 1                ; indirect, four bytes, ends as the only channel
        channel 3, $44, $22, indirect, $00, 0
        stz $4337
        lda #$08
.elseif KIND = 2                ; the same, with a later channel still running
        channel 3, $44, $22, indirect, $00, 0
        stz $4337
        channel 5, $00, $22, long, $00, 0
        lda #$28
.endif
        sta $420C
        ldy #25
loop:
        .repeat 300
        nop
        .endrepeat
        dey
        beq :+
        jmp loop
:
        lda $4212
        ldx $4335
        ldx $4338
        jmp done
direct:
        .byte $03, 1, 2, $82, 3, 4, 5, 6, $00
indirect:
        .byte $02
        .word bytes
        .byte $81
        .word bytes
        .byte $00, $5A, $A5
long:   .byte $7F, 0, $7F, 0, $00
bytes:  .byte 1, 2, 3, 4
