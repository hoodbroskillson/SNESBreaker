# `make dev` compiles without proofs, in seconds: use it to iterate, never as evidence.
# `bazel build //:snesbreaker` checks every proof; tools/trial.py checks one crate quickly.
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
          cpu=crates/cpu/src/lib.rt,core,std,codec \
          spc=crates/spc/src/lib.rt,core,std,codec \
          apu=crates/apu/src/lib.rt,core,std,codec,spc \
          ppu=crates/ppu/src/lib.rt,core,std,codec \
          cart=crates/cart/src/lib.rt,core,std,codec \
          snes=crates/snes/src/lib.rt,core,std,codec,cpu,apu,ppu,cart \
          search=crates/search/src/lib.rt,core,std,codec,snes \
          bound=crates/bound/src/lib.rt,core,std

# The harnesses that tests drive: see each one's first lines under tools.
.PHONY: dev cpucheck spccheck statecheck
dev cpucheck spccheck statecheck: flags = -O3 --whole-program
dev:
	mkdir -p $(OUT)
	$(build) --crate-name snesbreaker --output $(OUT)/snesbreaker $(library) $(crates) \
		snesbreaker=src/main.rt,core,std,cart,snes,search,bound

cpucheck:
	mkdir -p $(OUT)
	$(build) --crate-name cpucheck --output $(OUT)/cpucheck $(library) $(crates) \
		cpucheck=tools/cpucheck/src/main.rt,core,std,cpu

spccheck:
	mkdir -p $(OUT)
	$(build) --crate-name spccheck --output $(OUT)/spccheck $(library) $(crates) \
		spccheck=tools/spccheck/src/main.rt,core,std,spc

statecheck:
	mkdir -p $(OUT)
	$(build) --crate-name statecheck --output $(OUT)/statecheck $(library) $(crates) \
		statecheck=tools/statecheck/src/main.rt,core,std,cart,snes
