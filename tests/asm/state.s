; A program that keeps as much of the console busy at once as it can, for tools/statecheck: DMA and
; HDMA (direct and indirect), multiplication and division, both timers, NMI, the controllers, the
; counters' latches, WRAM's port, save RAM, and a sound program with timers, a voice and echo.
; Nothing it does has a meaning. Assemble: ca65 state.s && ld65 -C state.cfg -o state.sfc state.o
.p816
.smart
.segment "CODE"

seed = $10
frames = $12
hits = $14

reset:
        sei
        clc
        xce
        rep #$38
        ldx #$1FFF
        txs
        lda #$0000
        tcd
        lda #$ACE1
        sta seed
        sep #$20
        lda #$8F
        sta $2100
        lda #$01
        sta $420D               ; fast ROM, which only the banks from $80 on have
        jml high + $800000
high:

; The sound program goes to $0200 by the boot ROM's own protocol.
        ldx #$BBAA
wait_ready:
        cpx $2140
        bne wait_ready
        ldx #$0200
        stx $2142
        lda #$01
        sta $2141
        lda #$CC
        sta $2140
wait_begin:
        cmp $2140
        bne wait_begin
        ldx #$0000
upload:
        lda sound,x
        sta $2141
        txa
        sta $2140
wait_byte:
        cmp $2140
        bne wait_byte
        inx
        cpx #sound_end - sound
        bne upload
        ldy #$0200
        sty $2142
        stz $2141
        txa
        inc a
        inc a
        sta $2140

; Picture: mode 1, all layers, some windows and colour math.
        lda #$09
        sta $2105
        lda #$1F
        sta $212C
        sta $212D
        lda #$60                ; sprites of 16 and 32 dots: too many on a line
        sta $2101
        lda #$02
        sta $2130
        lda #$3F
        sta $2131
        lda #$0F
        sta $2100

; HDMA: channel 6 the scroll, direct; channel 7 the brightness, indirect.
        lda #$02
        sta $4360
        lda #$0D
        sta $4361
        ldx #table_direct
        stx $4362
        stz $4364
        lda #$40
        sta $4370
        lda #$00
        sta $4371
        ldx #table_indirect
        stx $4372
        stz $4374
        stz $4377
        lda #$C0
        sta $420C

; Timers: IRQ at a place that moves, NMI, and the automatic reading of the controllers.
        ldx #100
        stx $4207
        ldx #50
        stx $4209
        lda #$B1
        sta $4200
        cli

main:
; Next pseudo-random word.
        rep #$20
        lda seed
        asl a
        bcc :+
        eor #$1021
:       sta seed
        sep #$20

; Division and multiplication, read back too early as well as on time.
        lda seed
        sta $4204
        lda seed+1
        sta $4205
        lda seed
        ora #$01
        sta $4206
        ldx $4214
        stx $20
        nop
        nop
        nop
        nop
        ldx $4214
        stx $22
        ldx $4216
        stx $24
        lda $22
        sta $4202
        lda $24
        sta $4203
        nop
        ldx $4216
        stx $26

; Save RAM, the port to WRAM, block moves and decimal arithmetic.
        rep #$30
        lda seed
        and #$03FF
        tax
        sep #$20
        lda $26
        sta f:$700000,x
        stx $2181
        lda #$01
        sta $2183
        lda $22
        sta $2180
        lda $2180
        sed
        adc $20
        cld
        sta $28
        rep #$20
        phb
        lda #$0007
        ldx #$0020
        ldy #$0100
        mvn #$00, #$7E
        plb
        sei
        lda seed                ; another direct page for a moment
        and #$01FF
        tcd
        lda $20
        pha
        lda #$0000
        tcd
        pla
        sta $2A
        cli
        sep #$20

; DMA on two channels at once: to VRAM, and from WRAM to CGRAM.
        ldx seed
        stx $2116
        lda #$80
        sta $2115
        lda #$01
        sta $4300
        lda #$18
        sta $4301
        ldx #reset
        stx $4302
        stz $4304
        lda seed
        and #$3F
        inc a
        sta $4305
        stz $4306
        stz $4310
        lda #$22
        sta $4311
        ldx #$0000
        stx $4312
        lda #$7E
        sta $4314
        ldx #$0021
        stx $4315
        lda #$03
        sta $420B

; Whatever a register reads as goes to save RAM, so that a wrong one shows. Registers are also
; written at random, but not those that would stop the program.
        rep #$30
        lda seed
        and #$007F
        tax
        clc
        adc #$0400
        tay
        lda $4300,x
        sta f:$700400,x
        lda seed+1
        and #$003F
        tax
        sep #$20
        lda $2134
        sta $3A
        lda $2138
        sta $3B
        lda $2139
        sta $3C
        lda $213A
        sta $3D
        lda $213B
        sta $3E
        lda $213E
        sta $3F
        lda seed
        sta $430B,x             ; one byte of a channel that is not in use, or the unused one
        cpx #$0004              ; now and then only, so that what is there gets used
        bcs :+
        sta $210D
        sta $210E
:       sta $2110
        lda $4213
        eor #$80
        sta $4201
        lda seed+1
        sta $2121
        sta $2122
        sta $2132
        cpx #$0019
        bcs :+
        sta $2123,x             ; windows, layers, the counters' latch: from $2123 to $213B
:
        lda #$1F
        sta $212C
        lda #$00
        sta $2133

; Mode 7's product, the counters, OAM and the sound program's ports.
        lda seed
        sta $211B
        lda seed+1
        sta $211B
        sta $211C
        lda $2135
        sta $30
        lda $2137
        lda $213C
        sta $31
        lda $213D
        sta $32
        lda $213F
        sta $33
        lda seed
        sta $2102
        sta $2141
        sta $2104
        lda seed+1
        sta $2104
        lda $2142
        sta $34
        lda $2143
        sta $35
        lda $4016
        sta $36
        lda seed
        and #$7F
        bne :+
        wai
:       jmp main

nmi:
        rep #$30
        pha
        phx
        phd
        lda #$0000
        tcd
        sep #$20
        lda f:$004210
        rep #$20
        inc frames
        lda frames
        and #$007F
        clc
        adc #20
        sta $4209
        asl a
        sta $4207
        sep #$20
        lda frames
        and #$09                ; overscan off; interlace and pseudo hi-res come and go
        sta $2133
        lda frames
        and #$07
        sta $2105               ; every mode has its frame
        bne :+                  ; what mode 7 shows was written seven frames before
        lda seed
        sta $211B               ; mode 7: about the size of the picture, turned a little
        lda #$01
        sta $211B
        lda seed+1
        sta $211C
        stz $211C
        sta $211D
        stz $211D
        sta $211E
        lda #$01
        sta $211E
        lda frames
        sta $211F
        stz $211F
        sta $2120
        stz $2120
:       lda $4218
        sta $38
        lda #$01
        sta $4016
        stz $4016
        lda $4016
        rep #$30
        pld
        plx
        pla
        rti

irq:
        rep #$20
        pha
        sep #$20
        lda f:$004211
        lda f:$002137
        lda hits
        inc a
        sta hits
        sta f:$002106
        rep #$20
        pla
        rti

table_direct:
        .byte $20, $11, $01, $90, $01, $00, $02, $00, $03, $00, $04, $00, $05, $00, $06, $00
        .byte $07, $00, $08, $00, $09, $00, $0A, $00, $0B, $00, $0C, $00, $0D, $00, $0E, $00
        .byte $0F, $00, $10, $00, $05, $33, $02, $00
table_indirect:
        .byte $30
        .addr levels
        .byte $85
        .addr levels
        .byte $40
        .addr levels+3
        .byte $00
levels: .byte $0F, $0C, $09, $06, $03

; SPC700 code, by hand. It starts at $0200.
sound:
        .byte $8F, $6C, $F2, $8F, $1E, $F3      ; FLG: sound on, echo writes on, fast noise
        .byte $8F, $6D, $F2, $8F, $20, $F3      ; ESA = $20
        .byte $8F, $7D, $F2, $8F, $01, $F3      ; EDL = 1
        .byte $8F, $0D, $F2, $8F, $40, $F3      ; EFB
        .byte $8F, $4D, $F2, $8F, $FF, $F3      ; EON
        .byte $8F, $0F, $F2, $8F, $7F, $F3      ; FIR 0
        .byte $8F, $2C, $F2, $8F, $40, $F3      ; EVOL left
        .byte $8F, $0C, $F2, $8F, $60, $F3      ; MVOL left
        .byte $8F, $5D, $F2, $8F, $03, $F3      ; DIR = $0300
        .byte $8F, $00, $F2, $8F, $50, $F3      ; voice 0's volume and pitch
        .byte $8F, $03, $F2, $8F, $08, $F3
        .byte $8F, $05, $F2, $8F, $8F, $F3      ; ADSR
        .byte $8F, $06, $F2, $8F, $4A, $F3
        .byte $8F, $10, $F2, $8F, $30, $F3      ; voice 1: pitch modulated by voice 0
        .byte $8F, $12, $F2, $8F, $77, $F3
        .byte $8F, $13, $F2, $8F, $05, $F3
        .byte $8F, $17, $F2, $8F, $F4, $F3      ; GAIN: a bent line
        .byte $8F, $2D, $F2, $8F, $02, $F3
        .byte $8F, $20, $F2, $8F, $28, $F3      ; voice 2: noise
        .byte $8F, $27, $F2, $8F, $7F, $F3
        .byte $8F, $3D, $F2, $8F, $04, $F3
        .byte $8F, $4C, $F2, $8F, $07, $F3      ; key on
        .byte $8F, $05, $FA                     ; timers 0-2
        .byte $8F, $09, $FB
        .byte $8F, $33, $FC
        .byte $8F, $07, $F1
sound_loop:
        .byte $E4, $FD                          ; mov a,$FD
        .byte $EB, $FF                          ; mov y,$FF
        .byte $CF                               ; mul ya
        .byte $84, $F5                          ; adc a,$F5
        .byte $C4, $F6                          ; mov $F6,a
        .byte $E4, $FE                          ; mov a,$FE
        .byte $9E                               ; div ya,x
        .byte $C4, $F7                          ; mov $F7,a
        .byte $CD, $CF, $BD, $2D, $AE           ; another stack: mov x,#$CF; mov sp,x; push a; pop a
        .byte $E2, $10, $B3, $10, $02, $AB, $11 ; set1 $10.7; bbc $10.5,+2; inc $11
        .byte $E4, $11, $C4, $F4                ; mov $F4,$11
        .byte $E4, $F5                          ; key on again, now and then
        .byte $28, $3F                          ; and a,#$3F
        .byte $D0, $06                          ; bne: over the two writes
        .byte $8F, $4C, $F2, $8F, $07, $F3
        .byte $2F, <(sound_loop - sound_here)
sound_here:
        .res $100 - (sound_here - sound), $00
        .word $0304, $030D                      ; the directory: one sample, and where it loops
        .byte $B4, $17, $52, $E9, $C3, $08, $7F, $91, $2D       ; filter 1
        .byte $98, $31, $F2, $4E, $D7, $6A, $05, $8C, $19       ; filter 2
        .byte $9F, $E1, $24, $B3, $70, $5F, $A8, $1C, $42       ; filter 3, the end, looping
sound_end:

.segment "HEADER"
        .byte "SNESBREAKER STATE    "
        .byte $20, $02, $05, $03, $01, $00, $00
        .word $FFFF, $0000

.segment "VECTORS"
        .word 0, 0, 0, 0, 0, nmi, 0, irq
        .word 0, 0, 0, 0, 0, 0, reset, 0
