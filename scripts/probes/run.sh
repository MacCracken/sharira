#!/usr/bin/env bash
# sharira — the M0 step 9 probes (port plan §5 step 9; write-ups in docs/development/port-parity.md §6).
#
#   bash scripts/probes/run.sh            # build every probe, run each on every target, compare with its reference
#   bash scripts/probes/run.sh --gate     # what scripts/gates.sh runs (the same, quieter)
#
# - Every probe builds on x86_64 with no warning line.
# - Compile-time facts (-D): p0's P0_FIELD_ADDR, P0_F32_RET and P0_F32_CONST must stay compile errors with their
#   messages; P0_F32_TRAP must build with exactly one warning (the f64 literal right of an f32); p8's P8_EXPONENT must
#   stay a compile error.
# - p0 (the language facts), p1 (the math check) and p8 (float hygiene) must reproduce their pinned output
#   (scripts/probes/p<N>_*.expected, recorded 2026-12-02 on x86_64 ELF) on x86_64 ELF, aarch64 (qemu) and x86_64 PE
#   (wine); p0 and p8 also check their own claims and exit 1 if one fails. p1 prints the raw bits of default NaNs,
#   whose sign the hardware chooses (negative on x86_64, positive on aarch64; Rust leaves it unspecified and class A
#   matches any NaN), so aarch64 has its own pin, scripts/probes/p1_math.expected-aarch64: those 9 lines only.
# - p2 (rem_euclid) must print exactly what its Python reference prints (scripts/probes/p2_rem_euclid.py: Rust's
#   rem_euclid on the exact math.fmod, nothing run in Rust) on all three targets.
# - p10 (platforms) also builds warning-free for AGNOS userspace (--agnos) and for the bare-metal kernel target
#   (--target=x86_64-bare-metal-elf, -D P10_BARE); neither runs here. Its hosted builds reproduce
#   scripts/probes/p10_platform.expected on the three targets.
# - p12 (rasayan 2.0.1) needs lib/rasayan.cyr (`cyrius deps --features bioenergetics`; gates.sh runs it first), must
#   reproduce scripts/probes/p12_rasayan.expected on the three targets, and scripts/probes/p12_names.py must find no
#   top-level name shared by rasayan's bundle and sharira's src/.
# - p4 (glam, M1b part 3) must print the b0 and b1 lines of scripts/probes/p4_glam.expected (the digests of the first
#   2·10⁴ seeded inputs of each of 88 vector operations, from scripts/probes/p4_glam.py) on the three targets. Its
#   -D P4_FULL variant (10⁶ inputs each) and the acos_approx sweep (p4_acos.cyr, every f32 in [−1, 1]) must build
#   warning-free; they are milestone runs (port-parity.md §15), not run here.
# - p9 (cost) is a measurement, never a gate: it must build warning-free and report every bench (`cyrius bench`), and
#   its numbers are recorded by hand (port-parity.md §6). Its part two, p9_f32v4.bcyr (M1b part 4), must also find
#   glam's Mat4 product identical in its four forms (port-parity.md §17). p3 (midpoints) is not run here: it scans all
#   2^32 arguments (its list is pinned in the golden corpus, scripts/oracle/midpoints32.tsv).
# - p6 (drift, M8 part 2b) runs P6's cases on the library, both tiers on [lib.dual], and must print exactly what
#   scripts/probes/p6_drift.py --lib prints from its models (every step's state in digests) on the three targets. The
#   models take about 45 s, so they run in the background while the probes build.
# - Targets run one at a time, and each run's line count must match its reference: wine can truncate output under load
#   and still exit 0.
# The probes that need ported modules join at their milestones: P5 (memory) at M2c/M3, P12's tick rows at M4. P4
# (glam against src/vecmath.cyr) joined at M1b, P7 (JSON) at M1a and P11 (the f64 transform) with src/vecmath.cyr.
# Everything is written under build/probes/ (gitignored), never /tmp.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 2
OUT=build/probes
mkdir -p "$OUT"
FAILED=()

python3 -I -B scripts/probes/p6_drift.py --lib > "$OUT/p6.ref" 2> "$OUT/p6-ref.err" &
P6_REF=$!
python3 -I -B scripts/probes/p2_rem_euclid.py > "$OUT/p2.ref" || FAILED+=("reference p2")
cp scripts/probes/p0_lang.expected "$OUT/p0.ref"
cp scripts/probes/p1_math.expected "$OUT/p1.ref"
cp scripts/probes/p8_hygiene.expected "$OUT/p8.ref"
cp scripts/probes/p10_platform.expected "$OUT/p10.ref"
cp scripts/probes/p12_rasayan.expected "$OUT/p12.ref"
grep -v ' all ' scripts/probes/p4_glam.expected > "$OUT/p4.ref"
if [ ! -f lib/rasayan.cyr ]; then
    echo "probe p12: no lib/rasayan.cyr (run: cyrius deps --features bioenergetics)"
    FAILED+=("p12: lib/rasayan.cyr missing")
fi

# Every probe builds warning-free, for each target.
PROBES="p0:p0_lang p1:p1_math p2:p2_rem_euclid p4:p4_glam p6:p6_drift p8:p8_hygiene p10:p10_platform p12:p12_rasayan"
for e in $PROBES; do
    id=${e%%:*}
    src=scripts/probes/${e##*:}.cyr
    for t in elf aarch64 pe; do
        case $t in elf) flag=""; bin="$OUT/$id" ;; aarch64) flag="--aarch64"; bin="$OUT/$id-a64" ;;
            pe) flag="--win"; bin="$OUT/$id.exe" ;; esac
        if ! cyrius build $flag "$src" "$bin" > "$OUT/$id-$t.build" 2>&1; then
            FAILED+=("build $id ($t)")
            grep -vE '^note' "$OUT/$id-$t.build" | head -3
            continue
        fi
        w=$(grep -c 'warning' "$OUT/$id-$t.build")
        [ "$w" -eq 0 ] || FAILED+=("build $id ($t): $w warning lines")
    done
    echo "probe build $id: elf, aarch64, pe"
done

# P10's two unhosted targets: each must build, warning-free (nothing runs).
p10_extra() { # <label> <flags...>
    local label=$1
    shift
    if cyrius build "$@" scripts/probes/p10_platform.cyr "$OUT/$label" > "$OUT/$label.build" 2>&1; then
        w=$(grep -c 'warning' "$OUT/$label.build")
        echo "probe $label: builds ($(wc -c < "$OUT/$label") bytes, $w warning lines)"
        [ "$w" -eq 0 ] || FAILED+=("build $label: $w warning lines")
    else
        FAILED+=("build $label")
        grep -vE '^note' "$OUT/$label.build" | head -3
    fi
}
p10_extra p10-agnos --agnos
p10_extra p10-bare --target=x86_64-bare-metal-elf -D P10_BARE

# P4's milestone runs: each must build, warning-free (nothing runs).
for e in "p4-full:-D P4_FULL scripts/probes/p4_glam.cyr" "p4-acos:scripts/probes/p4_acos.cyr"; do
    label=${e%%:*}
    if cyrius build ${e#*:} "$OUT/$label" > "$OUT/$label.build" 2>&1; then
        w=$(grep -c 'warning' "$OUT/$label.build")
        echo "probe $label: builds ($w warning lines)"
        [ "$w" -eq 0 ] || FAILED+=("build $label: $w warning lines")
    else
        FAILED+=("build $label")
        grep -vE '^note' "$OUT/$label.build" | head -3
    fi
done

# P12's name check.
if python3 -I -B scripts/probes/p12_names.py > "$OUT/p12-names.out" 2>&1; then
    cat "$OUT/p12-names.out"
else
    cat "$OUT/p12-names.out"
    FAILED+=("p12_names")
fi

# P9: builds warning-free and reports every bench (its numbers are not compared).
cyrius bench scripts/probes/p9_cost.bcyr > "$OUT/p9.out" 2>&1
rc=$?
w=$(grep -c 'warning' "$OUT/p9.out")
nb=$(grep -cE '[0-9.]+(ns|us|ms|s) avg' "$OUT/p9.out")
want=$(grep -c 'bench_new(' scripts/probes/p9_cost.bcyr)
echo "probe p9: exit $rc, $nb of $want benches reported, $w warning lines"
[ "$rc" -eq 0 ] && [ "$w" -eq 0 ] && [ "$nb" -eq "$want" ] || FAILED+=("p9 (exit $rc, $nb of $want, $w warnings)")

# P9, part two (M1b part 4): glam's Mat4 product on f32v4 lanes against the scalar form. All four forms must give the
# same bits on every product, and every bench must report (the timings are recorded by hand, port-parity.md §17).
cyrius bench scripts/probes/p9_f32v4.bcyr > "$OUT/p9-f32v4.out" 2>&1
rc=$?
w=$(grep -c 'warning' "$OUT/p9-f32v4.out")
nb=$(grep -cE '[0-9.]+(ns|us|ms|s) avg' "$OUT/p9-f32v4.out")
want=$(grep -c 'bench_new(' scripts/probes/p9_f32v4.bcyr)
same=$(grep -c ' 0 differ between the four forms' "$OUT/p9-f32v4.out")
echo "probe p9-f32v4: exit $rc, $nb of $want benches reported, identical $same, $w warning lines"
[ "$rc" -eq 0 ] && [ "$w" -eq 0 ] && [ "$nb" -eq "$want" ] && [ "$same" -eq 1 ] ||
    FAILED+=("p9-f32v4 (exit $rc, $nb of $want, identical $same, $w warnings)")

# compile_fails <label> <-D name> <src> <message>: the variant must not build, and must say <message>.
compile_fails() {
    if cyrius build -D "$2" "$3" "$OUT/$1" > "$OUT/$1.build" 2>&1; then
        FAILED+=("$1: compiled (it must be refused)")
    elif grep -qF "$4" "$OUT/$1.build"; then
        echo "probe $1: refused, as expected ($4)"
    else
        FAILED+=("$1: refused with another message")
        grep -E 'error' "$OUT/$1.build" | head -2
    fi
}
compile_fails p0-field-addr P0_FIELD_ADDR scripts/probes/p0_lang.cyr "the address of a field is not taken"
compile_fails p0-f32-ret P0_F32_RET scripts/probes/p0_lang.cyr "type 'f32' cannot be a fn return type"
compile_fails p0-f32-const P0_F32_CONST scripts/probes/p0_lang.cyr "a const takes no type annotation"
compile_fails p8-exponent P8_EXPONENT scripts/probes/p8_hygiene.cyr "expected ';', got identifier 'e'"
if cyrius build -D P0_F32_TRAP scripts/probes/p0_lang.cyr "$OUT/p0-trap" > "$OUT/p0-trap.build" 2>&1; then
    w=$(grep -c 'f32 arithmetic with a non-f32 right operand' "$OUT/p0-trap.build")
    all=$(grep -c 'warning' "$OUT/p0-trap.build")
    echo "probe p0-trap: $w warning (expected 1 of 1)"
    [ "$w" -eq 1 ] && [ "$all" -eq 1 ] || FAILED+=("p0-trap: $all warning lines, $w of the f32 trap; expected 1 of 1")
else
    FAILED+=("p0-trap: did not build")
fi

# P6's models, started at the top.
if ! wait "$P6_REF"; then
    FAILED+=("reference p6")
    head -3 "$OUT/p6-ref.err"
fi

# Each probe on each target, against its reference, one run at a time.
for e in $PROBES; do
    id=${e%%:*}
    for t in elf aarch64 pe; do
        case $t in elf) cmd=("$OUT/$id") ;; aarch64) cmd=(qemu-aarch64 "$OUT/$id-a64") ;;
            pe) cmd=(wine "$OUT/$id.exe") ;; esac
        [ -e "${cmd[-1]}" ] || continue
        ref="$OUT/$id.ref"
        [ "$id-$t" = p1-aarch64 ] && ref=scripts/probes/p1_math.expected-aarch64
        "${cmd[@]}" > "$OUT/$id-$t.out" 2> "$OUT/$id-$t.err"
        rc=$?
        tr -d '\r' < "$OUT/$id-$t.out" > "$OUT/$id-$t.txt"
        if [ "$rc" -eq 0 ] && cmp -s "$OUT/$id-$t.txt" "$ref"; then
            echo "probe $id ($t): identical to its reference ($(wc -l < "$ref") lines)"
        else
            echo "probe $id ($t): exit $rc, $(wc -l < "$OUT/$id-$t.txt") of $(wc -l < "$ref") lines; first difference:"
            diff "$OUT/$id-$t.txt" "$ref" | head -4
            FAILED+=("probe $id ($t)")
        fi
    done
done

if [ "${#FAILED[@]}" -gt 0 ]; then
    echo "probes: FAILED: ${#FAILED[@]}"
    printf '  %s\n' "${FAILED[@]}"
    exit 1
fi
echo "probes: all ok"
