#!/usr/bin/env bash
# Every test that needs no cartridge: tests/all.sh BUILD ROMS
# BUILD holds the executables, as Bazel or `make` leaves them. ROMS holds checkouts of
# SingleStepTests/65816 and SingleStepTests/spc700. Needs python3 with Pillow, and cc65.
set -uo pipefail
build=$(realpath "$1") roms=$(realpath "$2")
cd "$(dirname "$0")/.."
tool() { if [[ -x $build/tools/$1/$1 ]]; then echo "$build/tools/$1/$1"; else echo "$build/$1"; fi; }
export SNESBREAKER=$build/snesbreaker
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
traces() {
    python3 -I tests/traces.py cpu "$roms/65816/v1" "$logs/traces/cpu" &&
        python3 -I tests/traces.py spc "$roms/spc700/v1" "$logs/traces/spc" &&
        python3 -I tests/test_cpu.py "$(tool cpucheck)" "$(tool spccheck)" "$logs/traces"
}
names=(traces timing picture sound search state leap bound)
mkdir -p "$logs/traces/cpu" "$logs/traces/spc"
traces > "$logs/traces.log" 2>&1 & pids=($!)
python3 -I tests/test_timing.py > "$logs/timing.log" 2>&1 & pids+=($!)
python3 -I tests/test_picture.py > "$logs/picture.log" 2>&1 & pids+=($!)
python3 -I tests/test_sound.py "$SNESBREAKER" > "$logs/sound.log" 2>&1 & pids+=($!)
python3 -I tests/test_search.py "$SNESBREAKER" > "$logs/search.log" 2>&1 & pids+=($!)
python3 -I tests/test_state.py "$(tool statecheck)" > "$logs/state.log" 2>&1 & pids+=($!)
python3 -I tests/test_leap.py "$SNESBREAKER" > "$logs/leap.log" 2>&1 & pids+=($!)
python3 -I tests/test_bound.py "$SNESBREAKER" > "$logs/bound.log" 2>&1 & pids+=($!)
bad=0
for i in "${!pids[@]}"; do
    if wait "${pids[$i]}"; then echo "pass  ${names[$i]}"; else echo "FAIL  ${names[$i]}"; bad=1; fi
    tail -n 6 "$logs/${names[$i]}.log" | sed 's/^/      /'
done
exit $bad
