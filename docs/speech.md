# A podcast that the console speaks

`tools/speech` is a program for the console, not a part of the model: seven minutes of two plumbers on the
merits of Super Mario Bros., with faces and captions. There is no recording in it. The sound unit makes each voice
while it runs.

    pip install cmudict                 # the CMU Pronouncing Dictionary
    python3 tools/speech/make.py build/podcast        # needs ca65 and ld65
    snesbreaker run build/podcast/podcast.sfc --frames 24600 --wav podcast.wav

| File | What it is |
|---|---|
| `podcast.txt` | the script |
| `voice.py` | words to speech sounds, lengths and pitches, by a dictionary and rules; tables of resonances |
| `driver.asm` | the synthesiser, for the SPC700; its first lines say how it works |
| `player.s` | the main processor's half: hands over the driver, then draws |
| `cart.s` | a cartridge that only copies `payload.bin` to $7F0000 and enters it |

What is worked out ahead of time is what a reader would bring: which sounds a word has, how long each lasts and
how high it is said. Three bytes a sound, about 17 KB. The waves are made on the console.

## Out of another game

`payload.bin` (about 30 KB, less than 32 KB) can be entered at $7F0000 in native mode with the console in any state.
If the sound unit is not in its boot program, it is taken for Super Mario World's: $FF in $2141 makes that
program receive data, and the player sends a jump over the end of its receiver ($1338 in sound RAM), then goes
through the boot program at $FFC0.

Tested by putting the payload and the program counter into a savestate of Yoshi's Island 2: the console goes over
to the podcast. That is a forced start.

It has also been reached from power on by a movie of controller input alone, made with `tools/smw/ace.py` and played
on branch `claude/project-thread-g2l66g`, whose `docs/ace.md` says what that rests on. The podcast begins after 7889
frames and runs to its end. This was on the model only, never on a console.

## How well it speaks

Nobody has scored it by ear. As a rough measure, an old recogniser for human speech (pocketsphinx, with its
general language model) gets three to four words in ten, a few sentences whole. That number served to compare
settings of the tables with each other and says little else.
