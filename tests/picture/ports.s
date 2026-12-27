; Writes to the picture unit's ports and keeps what it reads back, in order, from $7E0100 on.
; tests/test_picture.py lists what each byte must be, and why.
.include "start.inc"

.macro put at, value                    ; one byte to a port
        lda #value
        sta at
.endmacro
.macro putw at, value                   ; a word to two ports, or a 16-bit address
        ldx #value
        stx at
.endmacro
.macro twice at, value                  ; a word to a port that is written twice
        lda #<(value)
        sta at
        lda #>(value)
        sta at
.endmacro
.macro keep at
        lda at
        jsr store
.endmacro

.segment "CODE"
store:  sta $0100,y
        iny
        rts

; Waits for line A (below 256), by the latched counter.
line:   sta $10
@again: lda $2137
        lda $213F
        lda $2137
        lda $213D
        cmp $10
        bne @again
        lda $213D
        and #1
        bne @again
        rts

main:   ldy #0

        ; --- OAM
        putw $2102, $0010
        put $2104, $12
        put $2104, $34
        put $2104, $56                  ; half a word: it must not arrive
        putw $2102, $0010
        keep $2138
        keep $2138
        keep $2138
        keep $2138
        putw $2102, $0100               ; the second table takes single bytes
        put $2104, $9A
        putw $2102, $0110               ; and is there again 32 bytes on
        keep $2138
        keep $2104                      ; write-only: what PPU1 last put on the bus

        ; --- CGRAM
        put $2121, 7
        put $2122, $78
        put $2122, $D6                  ; the top bit is not stored
        put $2122, $FF                  ; half a word again
        put $2121, 7
        keep $213B                      ; $78, and bit 7 of PPU2's bus is now 0
        keep $213B
        keep $213B
        keep $213B
        put $2121, 9
        put $2122, $80
        put $2122, $01
        put $2121, 9
        keep $213B                      ; $80, so that bit 7 of the bus is 1
        keep $213B

        ; --- VRAM: the latch is filled by the address, then before each step
        put $2115, $80
        putw $2116, $1000
        putw $2118, $1111
        putw $2118, $2222
        putw $2118, $3333
        putw $2116, $1000
        keep $2139
        keep $213A
        keep $2139
        keep $213A
        keep $2139
        keep $213A
        putw $2116, $9001               ; bit 15 has no effect
        keep $2139
        put $2115, $00                  ; now the low byte steps
        putw $2116, $1000
        keep $213A
        keep $2139
        keep $213A
        put $2115, $81                  ; steps of 32 and 128
        putw $2116, $1100
        putw $2118, $4444
        put $2115, $82
        putw $2118, $5555
        put $2115, $83
        putw $2118, $6666
        put $2115, $80
        putw $2116, $1120
        keep $2139
        putw $2116, $11A0
        keep $2139

        ; --- the low 8, 9 or 10 bits of the address turned left by three: $E1 to $0F,
        ; $1C2 to $17, $383 to $1F
        put $2115, $84
        putw $2116, $00E1
        putw $2118, $7777
        put $2115, $88
        putw $2116, $01C2
        putw $2118, $8888
        put $2115, $8C
        putw $2116, $0383
        putw $2118, $9999
        put $2115, $80
        putw $2116, $000F
        keep $2139
        putw $2116, $0017
        keep $2139
        putw $2116, $001F
        keep $2139

        ; --- the product, signed, of M7A and the last byte written to M7B
        twice $211B, $8001
        put $211C, $7F
        keep $2134
        keep $2135
        keep $2136
        put $211C, $FF
        keep $2134
        keep $2135
        keep $2136

        ; --- status: version, and PPU1's own bus in bit 4
        putw $2102, $0008
        put $2104, $10
        put $2104, $00
        putw $2102, $0008
        lda $2138                       ; $10 on PPU1's bus
        keep $213E
        lda $2138                       ; $00
        keep $213E

        ; --- the counters: low byte, then bit 8 with the rest from PPU2's bus
        lda #100
        jsr show                        ; the screen on, with crowded lines: see below
        lda #60
        jsr line
        lda $213F                       ; starts with the low bytes again
        lda $2137
        keep $213D
        lda $213D
        and #$FE
        jsr store                       ; 60, but for bit 0
        keep $213D
        lda $213F
        and #$4F
        jsr store                       ; latched, version 3
        lda $213F
        and #$4F
        jsr store                       ; and not latched any more

        ; --- VRAM is out of reach while the picture is drawn, but the address steps
        putw $2116, $1000
        putw $2118, $BEEF
        putw $2118, $BEEF

        ; --- 33 sprites of 16 pixels at Y = 100: too many for line 101, and too many tiles
        lda #99
        jsr line
        jsr late
        keep $213E                      ; none yet
        lda #100
        jsr line
        jsr late
        keep $213E                      ; all sprites have been looked at: range
        lda #101
        jsr line
        keep $213E                      ; the tiles too
        lda #230
        jsr line
        keep $213E                      ; both stay through vertical blank
        lda #20
        jsr line
        keep $213E                      ; and are gone with the next picture

        ; --- the OAM address comes back as vertical blank begins
        lda #230
        jsr line
        putw $2102, $0010
        lda $2138
        lda #230                        ; one frame on
        jsr past
        keep $2138

        ; --- forced blank keeps both the address and the flags
        lda #150
        jsr line
        put $2100, $80
        putw $2102, $0010
        lda $2138
        lda #235
        jsr line
        keep $2138
        lda #20
        jsr line
        keep $213E

        ; --- what was written to VRAM while it was busy
        lda $2117                       ; the address cannot be read
        putw $2116, $1000
        keep $2139

        ; --- nothing but the bus answers at $2137
        keep $2137
        lda #1
        sta $0FFF
@stay:  bra @stay

; Past the middle of the line: later than any sprite is looked at.
late:   ldx #$10
@loop:  dex
        bne @loop
        rts

; Waits for the line after A and then for A, a frame later.
past:   pha
        inc a
        jsr line
        pla
        jmp line

; Puts 33 sprites of 16x16 in one row at line A and the rest out of sight, and shows the screen.
show:   sta $11
        phy
        ldx #0
        stx $2102
        ldx #128
@each:  cpx #96                         ; the first 32 are hidden, so the last comes late
        bcs @hide
        cpx #63
        bcc @hide
        txa
        asl a
        sta $2104
        lda $11
        bra @tall
@hide:  lda #0
        sta $2104
        lda #240
@tall:  sta $2104
        stz $2104
        stz $2104
        dex
        bne @each
        ldx #32
@size:  lda #$AA                        ; all large
        sta $2104
        dex
        bne @size
        stz $2101                       ; 8x8 and 16x16
@wait:  lda $4212
        bpl @wait
        put $2100, $0F
        ply
        rts
