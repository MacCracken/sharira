#!/usr/bin/env bash
# The example's gate (M7 part 1): docs/examples/basic.cyr, rust-old/examples/basic.rs ported, builds warning-free and
# prints docs/examples/basic.expected (scripts/oracle/gen.py, from the reference models) exactly, on x86_64 ELF,
# aarch64 (qemu) and x86_64 PE (wine), one target at a time.
#
#     bash scripts/example.sh
#
# wine sometimes cuts a program's output short under load while it exits 0 (scripts/gates.sh's PE note): a PE run that
# exits 0 with fewer lines than expected runs once more, and says so.
set -u
cd "$(dirname "$0")/.."
OUT=build/example
mkdir -p "$OUT"
SRC=docs/examples/basic.cyr
WANT=docs/examples/basic.expected
FAILED=()

for t in elf aarch64 pe; do
    case $t in elf) flag=""; bin="$OUT/basic"; cmd=("$bin") ;;
        aarch64) flag="--aarch64"; bin="$OUT/basic-a64"; cmd=(qemu-aarch64 "$bin") ;;
        pe) flag="--win"; bin="$OUT/basic.exe"; cmd=(wine "$bin") ;; esac
    if ! cyrius build $flag "$SRC" "$bin" > "$OUT/$t.build" 2>&1; then
        FAILED+=("build ($t)")
        grep -vE '^note' "$OUT/$t.build" | head -3
        continue
    fi
    w=$(grep -c 'warning' "$OUT/$t.build")
    [ "$w" -eq 0 ] || FAILED+=("build ($t): $w warning lines")
    "${cmd[@]}" > "$OUT/$t.out" 2> "$OUT/$t.err"
    rc=$?
    tr -d '\r' < "$OUT/$t.out" > "$OUT/$t.txt"
    if [ "$t" = pe ] && [ "$rc" -eq 0 ] && [ "$(wc -l < "$OUT/$t.txt")" -lt "$(wc -l < "$WANT")" ]; then
        echo "example (pe): the output was cut short (exit 0): running it once more"
        "${cmd[@]}" > "$OUT/$t.out" 2> "$OUT/$t.err"
        rc=$?
        tr -d '\r' < "$OUT/$t.out" > "$OUT/$t.txt"
    fi
    if [ "$rc" -eq 0 ] && cmp -s "$OUT/$t.txt" "$WANT"; then
        echo "example ($t): identical to docs/examples/basic.expected ($(wc -l < "$WANT") lines)"
    else
        echo "example ($t): exit $rc; first difference:"
        diff "$OUT/$t.txt" "$WANT" | head -4
        FAILED+=("run ($t)")
    fi
done

if [ "${#FAILED[@]}" -gt 0 ]; then
    echo "example: FAILED: ${FAILED[*]}"
    exit 1
fi
echo "example: ok"
