#!/usr/bin/env bash
# The examples' gate: each docs/examples/<name>.cyr builds warning-free and prints docs/examples/<name>.expected
# (scripts/oracle/gen.py, from the reference models) exactly, on x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine), one
# target at a time. basic.cyr (M7 part 1) is rust-old/examples/basic.rs ported, on the [lib] bundle; dual.cyr (M8) is
# its leg in both tiers in one program, on the [lib.dual] bundle.
#
#     bash scripts/example.sh
#
# wine sometimes cuts a program's output short under load while it exits 0 (scripts/gates.sh's PE note): a PE run that
# exits 0 with fewer lines than expected runs once more, and says so.
set -u
cd "$(dirname "$0")/.."
OUT=build/example
mkdir -p "$OUT"
FAILED=()

for ex in basic dual; do
    SRC=docs/examples/$ex.cyr
    WANT=docs/examples/$ex.expected
    for t in elf aarch64 pe; do
        case $t in elf) flag=""; bin="$OUT/$ex"; cmd=("$bin") ;;
            aarch64) flag="--aarch64"; bin="$OUT/$ex-a64"; cmd=(qemu-aarch64 "$bin") ;;
            pe) flag="--win"; bin="$OUT/$ex.exe"; cmd=(wine "$bin") ;; esac
        log="$OUT/$ex-$t"
        if ! cyrius build $flag "$SRC" "$bin" > "$log.build" 2>&1; then
            FAILED+=("$ex: build ($t)")
            grep -vE '^note' "$log.build" | head -3
            continue
        fi
        w=$(grep -c 'warning' "$log.build")
        [ "$w" -eq 0 ] || FAILED+=("$ex: build ($t): $w warning lines")
        "${cmd[@]}" > "$log.out" 2> "$log.err"
        rc=$?
        tr -d '\r' < "$log.out" > "$log.txt"
        if [ "$t" = pe ] && [ "$rc" -eq 0 ] && [ "$(wc -l < "$log.txt")" -lt "$(wc -l < "$WANT")" ]; then
            echo "example $ex (pe): the output was cut short (exit 0): running it once more"
            "${cmd[@]}" > "$log.out" 2> "$log.err"
            rc=$?
            tr -d '\r' < "$log.out" > "$log.txt"
        fi
        if [ "$rc" -eq 0 ] && cmp -s "$log.txt" "$WANT"; then
            echo "example $ex ($t): identical to $WANT ($(wc -l < "$WANT") lines)"
        else
            echo "example $ex ($t): exit $rc; first difference:"
            diff "$log.txt" "$WANT" | head -4
            FAILED+=("$ex: run ($t)")
        fi
    done
done

if [ "${#FAILED[@]}" -gt 0 ]; then
    echo "example: FAILED: ${FAILED[*]}"
    exit 1
fi
echo "example: ok"
