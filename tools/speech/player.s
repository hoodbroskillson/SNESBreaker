; The main processor's half of the podcast: it hands the sound unit its program, and then only draws.
;
; It runs from work RAM at $7F0000 and takes the console from any state, as long as it is entered in
; native mode: from a cartridge of its own (cart.s) or out of a running Super Mario World. That game's
; sound program is asked to receive data, and is sent four instructions over the end of its own
; receiver, which then goes back to the boot program.
.p816
.smart

MAP1 = $0800            ; the text's tile map, copied to video memory in every blank
MAP2 = $1000            ; the faces'
source = $10
count = $13
kick = $15
where = $16
seen = $18              ; the line on the screen
mouth = $19
who = $1A
cell = $1B
ptr = $1D
state = $20
row = $22
shade = $24
open = $25
frames = $26

.macro io reg, value
        lda #value
        sta reg
.endmacro

.segment "CODE"
entry:  sei
        clc
        xce
        rep #$38
.a16
.i16
        lda #$0000
        tcd
        ldx #$1FFF
        txs
        sep #$20
.a8
        lda #$00
        pha
        plb
        stz $4200
        stz $420B
        stz $420C
        io $2100, $80

; ---- the sound unit
        lda $2140
        cmp #$AA
        bne game
        lda $2141
        cmp #$BB
        beq boot
game:   io $2141, $FF           ; Super Mario World: receive
        jsr ready
        ldx #.loword(patch)
        stx source
        ldx #patchend - patch
        stx count
        ldx #$1360
        stx where
        lda #$CC
        jsr block
        ldx #.loword(hook)
        stx source
        ldx #3
        stx count
        ldx #$1338
        stx where
        jsr block
        ldx #$1360
        stx where
        jsr leave
boot:   jsr ready
        ldx #.loword(sound)
        stx source
        ldx #soundend - sound
        stx count
        ldx #$0300
        stx where
        lda #$CC
        jsr block
        jsr leave

; ---- the picture
        ldx #$2101
zero:   stz $00,x               ; $2101 to $2133, twice for those that take two bytes
        stz $00,x
        inx
        cpx #$2134
        bne zero
        io $2107, $10           ; maps at words $1000 and $1400, tiles at $0000
        io $2108, $14
        io $212C, $03
        io $2115, $80
        ldx #$0000
        stx $2116
        stx $4300
        ldx #$0000
clear:  stz $2118
        stz $2119
        inx
        cpx #$2000
        bne clear
        ldx #$0000
        stx $2116
        rep #$20
.a16
glyphs: lda f:$7F0000 + font,x
        and #$00FF
        sta $2118
        inx
        cpx #fontend - font
        bne glyphs
        ldy #8
solid1: lda #$00FF
        sta $2118
        dey
        bne solid1
        ldy #8
solid2: lda #$FF00
        sta $2118
        dey
        bne solid2
        ldy #8
solid3: lda #$FFFF
        sta $2118
        dey
        bne solid3
        ldx #$0000
wipe:   stz MAP1,x
        inx
        inx
        cpx #$1000
        bne wipe
        sep #$20
.a8
        stz $2121
        ldx #$0000
paint:  lda f:$7F0000 + colours,x
        sta $2122
        inx
        cpx #coloursend - colours
        bne paint
        ldx #.loword(title)
        stx ptr
        ldx #MAP1 + $40 * 1 + 2 * 1
        lda #$0C
        jsr write
        lda #$FF
        sta seen
        stz mouth
        stz state
        lda #1
        sta $2143

; ---- one picture after another
frame:  lda $4212
        bmi frame
blank:  lda $4212
        bpl blank
        ldx #$1000              ; both maps at once
        stx $2116
        io $4300, $01
        io $4301, $18
        ldx #MAP1
        stx $4302
        stz $4304
        ldx #$1000
        stx $4305
        io $420B, $01
        io $2100, $0F
        lda $2142
        and #1
        sta who
        lda $2143
        sta state
        lda $2141
        sta mouth
        lda $2140
        cmp $2140
        bne faces
        cmp seen
        beq faces
        sta seen
        jsr caption
faces:  jsr heads
        bra frame

; ---- subroutines
ready:  lda $2140
        cmp #$AA
        bne ready
        lda $2141
        cmp #$BB
        bne ready
        rts

; Sends `count` bytes from `source` in this bank to `where`; A is the kick, and gives the next one.
block:  ldx where
        stx $2142
        pha
        lda #1
        sta $2141
        pla
        sta $2140
taken:  cmp $2140
        bne taken
        ldx #0
        txy
        ldx source
byte:   lda f:$7F0000,x
        sta $2141
        tya
        sta $2140
same:   cmp $2140
        bne same
        inx
        iny
        cpy count
        bne byte
        clc
        adc #$22                ; neither 0 nor one more than the last
        beq more
        rts
more:   lda #$10
        rts
leave:  ldx where
        stx $2142
        stz $2141
        sta $2140
gone:   cmp $2140
        bne gone
        rts

; Writes the text at ptr to the map at X, with A as the high byte; 10 starts a line, 0 ends.
write:  sta shade
        stx cell
letter: ldx ptr
        lda f:$7F0000,x
        beq written
        inx
        stx ptr
        cmp #10
        beq return
        sec
        sbc #32
        ldx cell
        sta $00,x
        lda shade
        sta $01,x
        inx
        inx
        stx cell
        bra letter
return: rep #$20
.a16
        lda cell
        and #$FFC0
        clc
        adc #$0082               ; two rows down
        sta cell
        sep #$20
.a8
        bra letter
written: rts

caption: ldx #$0000
rub:    stz MAP1 + $40 * 18,x
        inx
        cpx #$40 * 10
        bne rub
        lda seen
        cmp #LINES
        bcs written
        rep #$20
.a16
        and #$00FF
        asl a
        tax
        lda f:$7F0000 + places,x
        sta ptr
        sep #$20
.a8
        lda who
        inc a
        asl a
        asl a
        ldx #MAP1 + $40 * 18 + 2 * 1
        jmp write

; Draws both faces; the one that is silent is dark, the other's mouth follows the first resonance.
heads:  ldx #.loword(mario)
        stx ptr
        ldx #MAP2 + $40 * 2
        lda #0
        jsr head
        ldx #.loword(luigi)
        stx ptr
        ldx #MAP2 + $40 * 2 + $20
        lda #1
head:   stx cell
        stz shade
        stz open
        cmp who
        bne dark
        lda state
        cmp #1
        bne dark
        lda mouth
        cmp #20
        bcc lit
        inc open
        cmp #44
        bcc lit
        inc open
        bra lit
dark:   lda #$10
        sta shade
lit:    ldy #15
line:   lda #16
        sta row
dot:    ldx ptr
        lda f:$7F0000,x
        inx
        stx ptr
        cmp #$20                ; $20 and $21: the mouth's two rows
        bcc plain
        and #1
        inc a                   ; the upper row opens from 1, the lower from 2
        cmp open
        beq gape
        bcc gape
        lda #3                  ; skin
        bra plain
gape:   lda #11
plain:  ldx cell
        cmp #0
        beq put
        pha
        and #3
        clc
        adc #95
        sta $00,x
        pla
        and #$FC
        ora shade
        sta $01,x
        bra on
put:    sta $00,x
        sta $01,x
on:     inx
        inx
        stx cell
        dec row
        bne dot
        rep #$20
.a16
        txa
        clc
        adc #$0020
        sta cell
        sep #$20
.a8
        dey
        bne line
        rts

patch:  .byte $8F, $6C, $F2, $8F, $E0, $F3      ; at $1360: mov $f2,#$6c; mov $f3,#$e0 (all quiet, no echo)
        .byte $8F, $80, $F1, $5F, $C0, $FF      ; mov $f1,#$80; jmp $ffc0
patchend:
hook:   .byte $5F, $60, $13                     ; at $1338, after the game's receiver: jmp $1360
.include "data.inc"
.assert * <= $8000 || * > $FFFF, error, "too long for the loader"
