# `make dev` compiles without proofs, in seconds: use it to iterate, never as evidence.
# `make prove` checks the proofs of every crate marked #![total].
RATTLE ?= ../rattle/rattle
OUT ?= build
COMPILER = $(RATTLE)/build/rattle
build = $(COMPILER) build --unproved $(flags) --library-crates core,os,access,heap,global,alloc,std

libs := $(RATTLE)/library
library := core=$(libs)/core/src/lib.rt \
           os=$(libs)/os/src/lib.rt,core \
           access=$(libs)/access/src/lib.rt,core,os \
           heap=$(libs)/heap/src/lib.rt,core,access,os \
           global=$(libs)/global/src/lib.rt,core \
           alloc=$(libs)/alloc/src/lib.rt,core,global \
           std=$(libs)/std/src/lib.rt,core,access,alloc,global,heap,os
crates := codec=crates/codec/src/lib.rt,core,std \
          cpu=crates/cpu/src/lib.rt,core,std,codec

.PHONY: dev cpucheck
cpucheck: flags = -O3 --whole-program
cpucheck:
	mkdir -p $(OUT)
	$(build) --crate-name cpucheck --output $(OUT)/cpucheck $(library) $(crates) \
		cpucheck=tools/cpucheck/src/main.rt,core,std,cpu
