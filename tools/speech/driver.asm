; A formant synthesiser for the SNES sound unit.
;
; A vowel is a buzz sent through a few resonances. The S-DSP has no filter that could do that, but it
; can play a sine whose loudness falls in a straight line, and one resonance answers one push of the
; voice with nearly that. So every push of the vocal cords restarts one sine for each resonance, at
; the resonance's frequency:
;
;   voices 0-2 and 3-5   resonances 1 to 3, taking turns, so that one push can ring into the next
;   voice 6              resonance 4
;   voice 7              looped noise for s, f, h and the bursts of t, k and p
;
; The processor times the pushes with timer 2, and every 4 ms moves each parameter some way towards
; the target of the sound being spoken. That movement joins the sounds.
;
; `stream` holds three bytes a sound: its number in `sounds`, its length in 4 ms steps, and the
; period of the voice in 1/16000 s. $80 and $81 choose the speaker, $FE starts the next line of the
; script, $FF ends it.
;
; Ports, as the main processor sees them: $2140 the line, $2141 how far the mouth is open, $2142 the
; speaker, $2143 is $01 while speaking and $FF at the end.

low     = $00           ; nine parameters, each 8.8 bits: F1 F2 F3, A1 A2 A3 A4, noise, period
high    = $09
target  = $12
rate    = $1B
F1 = 0
A1 = 3
AN = 7
PERIOD = 8
pitch   = $24           ; low and high byte for the three resonances
left    = $2A           ; volumes: A1 to A4, noise
right   = $2F
elapsed = $34           ; in 1/32000 s since the last push
due     = $36           ; when the next is
task    = $38
time    = $39
next    = $3A
source  = $3C
table   = $3E
panl    = $40
panr    = $41
bank    = $42
sample  = $43
noise   = $44
work    = $45
line    = $47
pitch4  = $48           ; and $49
sign    = $4A
ticks   = $4B
TASKS   = 18

start:  clrp
        mov x,#$EF
        mov sp,x
        mov x,#0
        mov a,#0
clear:  mov $00+x,a
        inc x
        cmp x,#$F0
        bne clear
        mov $F1,#$00
        mov x,#0
setup:  mov a,!registers+x
        cmp a,#$FF
        beq ready
        mov $F2,a
        inc x
        mov a,!registers+x
        mov $F3,a
        inc x
        bra setup
ready:  mov next,#<stream
        mov next+1,#>stream
        mov high+PERIOD,#130
        mov target+PERIOD,#130
        mov rate+PERIOD,#24
        mov due,#4
        mov sample,#$FF
        mov task,#TASKS
        mov time,#1
        mov $F4,#0
        mov $F7,#1
        mov $FA,#32             ; timer 0: 4 ms
        mov $FC,#2              ; timer 2: 1/32000 s
        mov a,#0
        call !speaker
        mov $F1,#$05

loop:   call !count
        movw ya,elapsed
        subw ya,due
        bcs push
        cmp y,#$FF
        bne calm
        cmp a,#$F6              ; ten ticks or less to go: wait rather than be late
        bcs loop
calm:   mov x,task
        cmp x,#TASKS
        beq idle
        inc task
        mov a,x
        asl a
        mov x,a
        jmp [!tasks+x]
idle:   mov a,$FD
        clrc
        adc a,ticks
        mov ticks,a
        beq loop
        dec ticks
        mov task,#0
        bra loop

count:  mov a,$FF
        mov y,#0
        addw ya,elapsed
        movw elapsed,ya
        ret

; One push. The sines are key-on's to start: it holds the envelope at 0 for five samples, and only
; in that time may GAIN go to full without a click.
push:   movw elapsed,ya
        mov a,bank
        eor a,#1
        mov bank,a
        bne pushb
        mov x,#0
        call !shape
        mov $F2,#$4C
        mov $F3,#$47
        mov y,#14
pw1:    dbnz y,pw1
        mov $F2,#$07
        mov $F3,#$7F
        mov $F2,#$17
        mov $F3,#$7F
        mov $F2,#$27
        mov $F3,#$7F
        mov $F2,#$67
        mov $F3,#$7F
        call !count
        mov y,#26
pw2:    dbnz y,pw2
        mov $F2,#$07
        mov $F3,#FALL1
        mov $F2,#$17
        mov $F3,#FALL2
        mov $F2,#$27
        mov $F3,#FALL3
        bra pushed
pushb:  mov x,#$30
        call !shape
        mov $F2,#$4C
        mov $F3,#$78
        mov y,#14
pw3:    dbnz y,pw3
        mov $F2,#$37
        mov $F3,#$7F
        mov $F2,#$47
        mov $F3,#$7F
        mov $F2,#$57
        mov $F3,#$7F
        mov $F2,#$67
        mov $F3,#$7F
        call !count
        mov y,#26
pw4:    dbnz y,pw4
        mov $F2,#$37
        mov $F3,#FALL1
        mov $F2,#$47
        mov $F3,#FALL2
        mov $F2,#$57
        mov $F3,#FALL3
pushed: mov $F2,#$67
        mov $F3,#FALL4
        mov a,high+PERIOD       ; the next push: the period is in 1/16000 s
        mov due+1,#0
        mov y,low+PERIOD
        mov work,y
        asl work
        rol a
        rol due+1
        mov due,a
        jmp !loop
FALL1 = $80+27                  ; a straight fall to 0 in 10 ms
FALL2 = $80+28                  ; 8 ms
FALL3 = $80+29                  ; 6 ms
FALL4 = $80+30                  ; 4 ms

; Volumes and pitch of three voices from register X, and of voice 6.
shape:  mov $F2,x
        mov $F3,left
        inc $F2
        mov $F3,right
        inc $F2
        mov $F3,pitch
        inc $F2
        mov $F3,pitch+1
        mov a,x
        or a,#$10
        mov $F2,a
        mov $F3,left+1
        inc $F2
        mov $F3,right+1
        inc $F2
        mov $F3,pitch+2
        inc $F2
        mov $F3,pitch+3
        mov a,x
        clrc
        adc a,#$20
        mov $F2,a
        mov $F3,left+2
        inc $F2
        mov $F3,right+2
        inc $F2
        mov $F3,pitch+4
        inc $F2
        mov $F3,pitch+5
        mov $F2,#$60
        mov $F3,left+3
        inc $F2
        mov $F3,right+3
        inc $F2
        mov $F3,pitch4
        inc $F2
        mov $F3,pitch4+1
        ret

tasks:  .word move, move, move, move, move, move, move, move, move
        .word tune, tune, tune, level, level, level, level, level, step

; Parameter X/2 goes (target - value) * rate / 256 nearer.
move:   mov a,x
        lsr a
        mov x,a
        mov a,target+x
        setc
        sbc a,high+x
        beq near
        bcc down
        mov y,a
        mov a,rate+x
        mul ya
        clrc
        adc a,low+x
        mov low+x,a
        mov a,y
        adc a,high+x
        mov high+x,a
        jmp !loop
down:   eor a,#$FF
        inc a
        mov y,a
        mov a,rate+x
        mul ya
        movw work,ya
        mov a,low+x
        setc
        sbc a,work
        mov low+x,a
        mov a,high+x
        sbc a,work+1
        mov high+x,a
near:   jmp !loop

; Resonance X/2-9: a sine of 16 samples needs pitch = value / 8, for a value in 1/256 of 15.6 Hz.
tune:   mov a,x
        lsr a
        setc
        sbc a,#9
        mov x,a
        mov a,high+x
        mov work+1,a
        mov a,low+x
        lsr work+1
        ror a
        lsr work+1
        ror a
        lsr work+1
        ror a
        mov work,a
        mov a,x
        asl a
        mov x,a
        mov a,work
        mov pitch+x,a
        mov a,work+1
        mov pitch+1+x,a
        jmp !loop

; Volume X/2-12 on both sides. Every second resonance is turned over, as in a real throat.
level:  mov a,x
        lsr a
        setc
        sbc a,#12
        mov x,a
        mov a,!signs+x
        mov sign,a
        mov a,high+A1+x
        mov y,panl
        mul ya
        mov a,y
        eor a,sign
        setc
        sbc a,sign
        mov left+x,a
        mov a,high+A1+x
        mov y,panr
        mul ya
        mov a,y
        eor a,sign
        setc
        sbc a,sign
        mov right+x,a
        cmp x,#4
        bne done
        mov $F2,#$70
        mov $F3,left+4
        mov $F2,#$71
        mov $F3,right+4
        mov $F5,high+A1
done:   jmp !loop
signs:  .byte 0, $FF, 0, $FF, 0

step:   dec time
        beq fetch
        jmp !loop
fetch:  mov y,#0
        mov a,[next]+y
        bmi command
        mov y,#14
        mul ya
        addw ya,table
        movw source,ya
        mov y,#1
        mov a,[next]+y
        mov time,a
        inc y
        mov a,[next]+y
        mov target+PERIOD,a
        mov a,#3
        call !skip
        mov y,#7                ; F1 F2 F3 A1 A2 A3 A4 noise
aims:   mov a,[source]+y
        mov !target+y,a
        dec y
        bpl aims
        call !count
        mov y,#8
        mov a,[source]+y
        mov rate,a
        mov rate+1,a
        mov rate+2,a
        inc y
        mov a,[source]+y
        mov rate+3,a
        mov rate+4,a
        mov rate+5,a
        mov rate+6,a
        inc y
        mov a,[source]+y
        mov rate+7,a
        inc y
        mov a,[source]+y        ; the noise's pitch, high byte first
        mov $F2,#$73
        mov $F3,a
        inc y
        mov a,[source]+y
        mov $F2,#$72
        mov $F3,a
        inc y
        mov a,[source]+y        ; which noise
        cmp a,#$FF
        beq fetched
        cmp a,sample
        beq fetched
        mov sample,a
        mov $F2,#$74
        mov $F3,a
        mov $F2,#$4C
        mov $F3,#$80
fetched: jmp !loop

command: cmp a,#$FF
        beq finish
        cmp a,#$FE
        beq newline
        and a,#1
        call !speaker
        mov a,#1
        call !skip
        jmp !fetch
newline: inc line
        mov $F4,line
        mov a,#1
        call !skip
        jmp !fetch
finish: mov $F2,#$6C
        mov $F3,#$60
        mov $F7,#$FF
        mov $F5,#0
stop:   bra stop

skip:   mov y,#0
        addw ya,next
        movw next,ya
        ret

speaker: mov $F6,a
        asl a
        asl a
        asl a
        mov x,a
        mov a,!speakers+x
        mov table,a
        mov a,!speakers+1+x
        mov table+1,a
        mov a,!speakers+2+x
        mov panl,a
        mov a,!speakers+3+x
        mov panr,a
        mov a,!speakers+4+x
        mov pitch4,a
        mov a,!speakers+5+x
        mov pitch4+1,a
        ret

registers: .byte $6C,$20, $5C,$00, $4C,$00, $5D,>directory, $0C,$7F, $1C,$7F, $2C,$00, $3C,$00
        .byte $3D,$00, $4D,$00, $2D,$00, $7D,$00
        .byte $04,0, $14,0, $24,0, $34,0, $44,0, $54,0, $64,0, $74,1
        .byte $05,0, $15,0, $25,0, $35,0, $45,0, $55,0, $65,0, $75,0
        .byte $07,0, $17,0, $27,0, $37,0, $47,0, $57,0, $67,0, $77,$7F, $FF
