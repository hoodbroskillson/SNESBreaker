; Watches the automatic pad reading, frame after frame: $4212 all the time, and $4218 once it ends.
.include "common.inc"
on_nmi: rti
on_irq: rti
start:
        lda #$01
        sta $4200
        ldy #0
frame:
:       lda $4212
        lsr
        bcc :-
:       lda $4212
        lsr
        bcs :-
        ldx $4218
        ldx $421A
        ldx $421C
        ldx $421E
        iny
        cpy #6
        bne frame
        lda $4016               ; sixteen bits were taken: ones follow
        sta $00
        jmp done
