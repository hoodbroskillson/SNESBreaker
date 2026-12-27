; Shows a scene that tests/test_picture.py describes: the contents of VRAM, CGRAM and OAM, a list of
; register writes, and up to eight HDMA channels that change registers from line to line.
; The files it includes are made by the test, in the folder where it is assembled.
.include "start.inc"

main:   ldx #0                          ; VRAM, by DMA from two banks
        stx $2116
        ldx #$1801
        stx $4300
        ldx #$8000
        stx $4302
        stx $4305
        lda #1
        sta $4304
        sta $420B
        ldx #$8000
        stx $4302
        stx $4305
        lda #2
        sta $4304
        lda #1
        sta $420B

        stz $2121                       ; CGRAM
        ldx #$2200
        stx $4300
        ldx #.loword(palette)
        stx $4302
        ldx #512
        stx $4305
        lda #3
        sta $4304
        lda #1
        sta $420B

        ldx #0                          ; OAM
        stx $2102
        ldx #$0400
        stx $4300
        ldx #.loword(sprites)
        stx $4302
        ldx #544
        stx $4305
        lda #1
        sta $420B

        phb                             ; the register writes: pairs of $21xx and value
        lda #3
        pha
        plb
        ldx #0
@next:  lda .loword(writes),x
        cmp #$FF
        beq @done
        sta $00                         ; the pointer at $00 is $0021xx
        lda #$21
        sta $01
        stz $02
        inx
        lda .loword(writes),x
        inx
        sta [$00]
        bra @next
@done:  ldx #0                          ; the HDMA channels' registers, $4300-$437F
@copy:  lda .loword(channels),x
        sta f:$004300,x
        inx
        cpx #$80
        bne @copy
        plb

@blank: lda $4212                       ; begin in vertical blank, so that no frame is half shown
        bpl @blank
        lda f:enable
        sta $420C
        lda f:display
        sta $2100
@stay:  bra @stay

.segment "VRAM1"
        .incbin "vram.bin", 0, $8000
.segment "VRAM2"
        .incbin "vram.bin", $8000, $8000
.segment "REST"
        .incbin "tables.bin"            ; 16 KiB: the HDMA tables, from $038000
palette:  .incbin "cgram.bin"
sprites:  .incbin "oam.bin"
writes:   .incbin "writes.bin"
channels: .incbin "channels.bin"
enable:   .incbin "enable.bin"
display:  .incbin "display.bin"
