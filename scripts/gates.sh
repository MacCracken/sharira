#!/usr/bin/env bash
# sharira — the full gate run (port plan §5 step 8, §7): the reference side, the build and bundle, the parity corpus on
# three targets, benchmarks, hygiene, the lock and the audit, and the probes. Adapted from mastishk's scripts/gates.sh
# (rasayan 2.0.1's, ushma's and kimiya's before it). A step whose tooling doesn't exist yet is reported as SKIP with
# the milestone that brings it, never silently passed.
#
#   bash scripts/gates.sh                                   # logs in build/gates/ (gitignored)
#   bash scripts/gates.sh > build/gates/gates.log 2>&1      # the whole run in one file
#
# Rules (CLAUDE.md, port plan §5 step 8):
# - everything is written under the repo (build/ is gitignored), never /tmp;
# - steps run one at a time: never two wine or qemu processes at once;
# - a wine run can be truncated under load and still exit 0, so every test log must carry its summary lines, and the
#   parity summary must be the same line on every target;
# - nothing is staged: the maintainer does all git;
# - no Rust is compiled or run anywhere (ADR 001).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${OUT:-$ROOT/build/gates}"
case "$OUT" in
    /*) ;;
    *) OUT="$ROOT/$OUT" ;;
esac
case "$OUT" in
    "$ROOT"/*) ;;
    *) echo "gates.sh: OUT must be under the repo ($ROOT), not $OUT"; exit 2 ;;
esac
mkdir -p "$OUT"
cd "$ROOT" || exit 2

# Diagnostics that come from vendored lib/ (none at the pin so far). Anything else is sharira's and fails the count.
KNOWN='^warning:lib/'
# The compiler's whole-program advisory past 131,072 bytes of static data. sharira's [lib] stays under it, and its build
# below must not print it. Since 2.1.2 its vendored tables (kimiya's and pravash's, 67.7 KB) are const string literals,
# which the advisory does not count, so [lib] holds about 22 KB (88.7 KB before). rasayan 2.0.1's bundle still
# carries its own copy of kimiya's exp and ln tables as vars (61.5 KB in all), so a compile that takes both can cross
# it: [lib.bio]'s suites and benches, the layout tests and the parity harness. Before 2.1.2 all five of rasayan's
# suites did, by an amount that depended on the target (at M4 part 3 the layout tests were 132,168 bytes on ELF,
# 131,672 on aarch64 and under the line on PE); at 2.1.2 only the parity harness does, with both tiers, rasayan and
# its own data (176,568 bytes on ELF, from 244,328). So the rule is by suite, not by count: every advisory must come
# from a suite or bench on rasayan's bundle, at most one per suite, and the line is left out of the cross-target diff
# (M4 part 3; port plan §10, "Also filed").
ADVISORY='^warning: large static data \('
# The suites and benches on rasayan's bundle, by name (a tier's pair shares one).
RY_SUITES=$(grep -l 'include "lib/rasayan.cyr"' tests/*.tcyr tests/f64/*.tcyr tests/*.bcyr tests/f64/*.bcyr \
    2>/dev/null | sed -E 's#^tests/(f64/)?##; s#\.[tb]cyr$##' | sort -u)
# The suite each advisory in a log belongs to, one per line, "?" when it cannot be told. `cyrius test` prints a
# suite's compile diagnostics (its "unreachable fns" note first) before the suite's first section header,
# `=== <suite>: …`; `cyrius bench` prints the bench's file before its compile diagnostics.
adv_suites() { # adv_suites test|bench <log>
    awk -v kind="$1" '
        kind == "bench" && /^ +tests\/.*\.bcyr$/ { f = $1; sub(/^tests\/(f64\/)?/, "", f); sub(/\.bcyr$/, "", f) }
        kind == "bench" && /^warning: large static data \(/ { print (f == "" ? "?" : f); next }
        kind == "test" && /unreachable fns/ { if (p) print "?"; p = 0 }
        kind == "test" && /^warning: large static data \(/ { if (p) print "?"; p = 1; next }
        kind == "test" && p && /^=== / { s = $0; sub(/^=== /, "", s); sub(/[: ].*/, "", s); print s; p = 0 }
        END { if (p) print "?" }' "$2"
}

FAILED=()
TIMES=()
T0=$(date +%s)
now() { date +%s.%N; }
elapsed() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", b - a }'; }
run() { # PAT=<grep -E> [TAILN=n] run <cmd...>
    echo "=== $*"
    local s e rc
    s=$(now)
    "$@" > "$OUT/step.out" 2>&1
    rc=$?
    e=$(now)
    grep -v '^note:' "$OUT/step.out" | grep -iE "${PAT:-.}" | tail -"${TAILN:-4}"
    echo "--- exit $rc ($(elapsed "$s" "$e") s)"
    TIMES+=("$(elapsed "$s" "$e") s  $*")
    [ "$rc" -eq 0 ] || FAILED+=("$* (exit $rc)")
}
skip() { echo "=== SKIP: $*"; }
# A cross-check against a sibling checkout (kimiya, pravash, selah, rasayan): run, and fail on "unverified" too, which
# the checks print with exit 0 when the sibling is missing (they stay usable alone; the gates verify, P(-1) part 2b).
xrun() {
    run "$@"
    if grep -qi 'unverified' "$OUT/step.out"; then
        echo "--- unverified: a sibling checkout is missing"
        FAILED+=("$* (unverified)")
    fi
}

# ── 1. The reference: the golden corpus against its accurate models (Python + MPFR; ADR 001; no Rust is run) ─────
PAT='self-checks|Error|assert' run python3 -I -B scripts/oracle/mpfr_ref.py
PAT='differ|not current|gen --check|Traceback' run python3 -I -B scripts/oracle/gen.py --check .
PAT='wrote|Traceback' run python3 -I -B scripts/oracle/gen.py --write .
PAT='FAILED|mpfr_ref --check|Traceback' run python3 -I -B scripts/oracle/mpfr_ref.py --check .
PAT='ok|stale|unverified' xrun python3 -I -B scripts/vendor_crmath.py . --check
PAT='ok|stale|unverified' xrun python3 -I -B scripts/vendor_str_debug.py . --check
PAT='ok|stale|unverified' xrun python3 -I -B scripts/vendor_fmtf.py . --check
PAT='MISMATCH|DIFFER|cr_verify:|special values' TAILN=6 run python3 -I -B scripts/oracle/cr_verify.py --quick \
    --targets elf,aarch64,pe
PAT='self-checks|Error|assert' run python3 -I -B scripts/oracle/glam.py
PAT='self-checks|Error|assert' run python3 -I -B scripts/oracle/glam_sse2.py
PAT='logging_xcheck' xrun python3 -I -B scripts/oracle/logging_xcheck.py .
PAT='json_xcheck' xrun python3 -I -B scripts/oracle/json_xcheck.py .
PAT='debug_xcheck' xrun python3 -I -B scripts/oracle/debug_xcheck.py .
PAT='layout' run python3 -I -B scripts/oracle/layout.py --check .
PAT='passed|layout' run python3 -I -B scripts/oracle/layout.py --self-test .
PAT='gen_f64' run python3 -I -B scripts/gen_f64.py . --self-test
PAT='gen_f64' run python3 -I -B scripts/gen_f64.py . --check
# The f64 tier compiles, warning-free, as [lib.f64] will take it (port plan §0.3: the gate from M1).
PAT='gen_f64|warn|error' run python3 -I -B scripts/gen_f64.py . --build
# Class F, measured and never gated: where Rust 1.2.0's glibc bits differ from the reference.
PAT='misrounded' TAILN=10 run python3 -I -B scripts/oracle/libm_model.py --report .
# Class F (1), measured and never gated: every row of 1.2.0's in the corpus under glibc and glam's SSE2 order
# (ADR 005); the check is that scripts/oracle/class_f.expected's record is reproduced.
PAT='class_f|Traceback' run python3 -I -B scripts/oracle/class_f.py --check .
# Class F (2) (M8, ADR 005): the f64 tier replays the f32 tier's rows of the corpus (the parity harness's dump mode over
# a cross corpus, inputs widened exactly); the check is that scripts/oracle/class_f2.expected's record is reproduced.
PAT='class_f2|Traceback' run python3 -I -B scripts/oracle/class_f2.py --check .
# Class F: glam's SSE2 order (1.2.0 on x86_64) against the scalar path, P4's first 2·10⁴ inputs per operation
# reproduce scripts/probes/p4_sse2.expected's counts (the full run: --check without --blocks, about 3 minutes).
PAT='p4_sse2|differ|Traceback' run python3 -I -B scripts/probes/p4_sse2.py --check --blocks 2

# ── 2. Build and bundle ──────────────────────────────────────────────────────────────────────────────────────────
PAT='OK|error|warn|FAIL' run cyrius build src/main.cyr build/sharira
bw=$(grep -i warning "$OUT/step.out" | grep -viE "$KNOWN" | wc -l)
echo "sharira warning lines (build): $bw"
[ "$bw" -eq 0 ] || FAILED+=("cyrius build ($bw warning lines)")
PAT='current|stale|differ|error|checked' TAILN=6 run cyrius distlib --check
# The examples: rust-old/examples/basic.rs ported (M7 part 1) and its leg in both tiers through [lib.dual] (M8), each
# output against the reference models' on every target.
PAT='example' TAILN=7 run bash scripts/example.sh

# ── 3. The parity corpus on every target, one at a time: ELF, ELF --bounds, PE (wine), aarch64 (qemu) ─────────────
for t in '' --bounds --win --aarch64; do
    log="$OUT/test${t:-_elf}.log"
    echo "=== cyrius test $t"
    s=$(now)
    cyrius test $t > "$log" 2>&1
    rc=$?
    # The --win runner sometimes drops the tail of one test's output while the test exits 0 and is counted passed
    # (cyrius:docs/development/issues/2026-12-03-test-win-drops-the-tail-of-a-test-output.md; port-parity.md §19):
    # rerun the PE step once, and say so, when every test exited 0 but the log lacks its summary. A second loss
    # fails below; a real failure fails both runs.
    if [ "$t" = "--win" ] && [ "$rc" -eq 0 ] && ! grep -qE 'parity summary: .* 0 failing' "$log"; then
        echo "--- the PE output was cut short (exit 0): rerunning the PE step once (cyrius issue 2026-12-03)"
        mv "$log" "$OUT/test--win.cut.log"
        cyrius test $t > "$log" 2>&1
        rc=$?
    fi
    e=$(now)
    echo "--- exit $rc ($(elapsed "$s" "$e") s)"
    TIMES+=("$(elapsed "$s" "$e") s  cyrius test $t")
    grep -E 'parity summary' "$log"
    grep -E '^[0-9]+ passed, [0-9]+ failed' "$log" | tail -1
    warns=$(grep -i warning "$log" | grep -viE "$KNOWN" | grep -vE "$ADVISORY" | wc -l)
    adv=$(grep -cE "$ADVISORY" "$log")
    want=$(grep -l 'include "lib/rasayan.cyr"' tests/*.tcyr tests/f64/*.tcyr 2>/dev/null | wc -l)
    from=$(adv_suites test "$log" | tr '\n' ' ')
    bad=$(adv_suites test "$log" | grep -vxF "$RY_SUITES" | wc -l)
    echo "sharira warning lines: $warns; static-data advisories: $adv (${from:-none}), at most $want"
    [ "$bad" -eq 0 ] || FAILED+=("cyrius test $t ($bad static-data advisories outside rasayan's suites)")
    [ "$adv" -le "$want" ] || FAILED+=("cyrius test $t ($adv static-data advisories, at most $want)")
    [ "$rc" -eq 0 ] || FAILED+=("cyrius test $t (exit $rc)")
    grep -qE 'parity summary: .* 0 failing' "$log" || FAILED+=("cyrius test $t (no clean parity summary)")
    grep -qE '^[1-9][0-9]* passed, 0 failed$' "$log" || FAILED+=("cyrius test $t (no clean file summary)")
    # Every suite on disk ran: a suite that stopped being picked up would otherwise pass unseen.
    nsuites=$(ls tests/*.tcyr tests/f64/*.tcyr 2>/dev/null | wc -l)
    grep -qE "^$nsuites passed, 0 failed\$" "$log" || FAILED+=("cyrius test $t (not all $nsuites suites passed)")
    [ "$warns" -eq 0 ] || FAILED+=("cyrius test $t ($warns sharira warning lines)")
done
# The same corpus result on every target: one summary line, and the same per-function lines apart from the ungated
# builtin shadow lines (x87 on x86_64, the polyfills on aarch64: port-parity.md §2).
echo "=== three targets: parity summaries and per-function lines"
sums=$(for t in _elf --bounds --win --aarch64; do grep -E 'parity summary' "$OUT/test$t.log"; done | sort -u | wc -l)
echo "distinct parity summary lines across ELF, --bounds, PE, aarch64: $sums"
[ "$sums" -eq 1 ] || FAILED+=("parity summaries differ across targets ($sums distinct)")
gated() { grep -vE "^note:|^ +note: CYRIUS_TARGET_WIN|^warning:lib/|~ f64_(exp|ln|sin|cos) builtin|$ADVISORY" "$1"; }
for t in --bounds --win --aarch64; do
    if ! diff <(gated "$OUT/test_elf.log") <(gated "$OUT/test$t.log") > "$OUT/diff$t.out"; then
        echo "test $t differs from ELF beyond the builtin shadow lines:"
        head -10 "$OUT/diff$t.out"
        FAILED+=("cyrius test $t output differs from ELF")
    fi
done

# ── 4. Benchmarks, fuzzing, coverage, hygiene, lock, audit ───────────────────────────────────────────────────────
PAT='passed|failed|ns avg' TAILN=6 run cyrius bench
grep -qE '^=== [1-9][0-9]* passed, 0 failed ===$' "$OUT/step.out" || FAILED+=("cyrius bench (no clean summary)")
nbenches=$(ls tests/*.bcyr tests/f64/*.bcyr 2>/dev/null | wc -l)
grep -qE "^=== $nbenches passed, 0 failed ===\$" "$OUT/step.out" || FAILED+=("cyrius bench (not all $nbenches benches)")
# The benches compile warning-free too (a float sink in tests/kinematics.bcyr warned in the f64 tier until M4 part 3).
bw=$(grep -i warning "$OUT/step.out" | grep -viE "$KNOWN" | grep -vE "$ADVISORY" | wc -l)
bbad=$(adv_suites bench "$OUT/step.out" | grep -vxF "$RY_SUITES" | wc -l)
echo "bench: sharira warning lines: $bw; static-data advisories: $(adv_suites bench "$OUT/step.out" | tr '\n' ' ')"
[ "$bw" -eq 0 ] || FAILED+=("cyrius bench ($bw sharira warning lines)")
[ "$bbad" -eq 0 ] || FAILED+=("cyrius bench ($bbad static-data advisories outside rasayan's suites)")
PAT='passed|failed|FAIL|fuzz:' run cyrius fuzz --poison --bounds
if grep -qE '^fn shar_' src/*.cyr; then
    PAT='Functions executed|failed|below' run cyrius coverage --exec --min 80
else
    skip "cyrius coverage --exec --min 80 (no public shar_ fn in src/ until M1: nothing to measure)"
fi
echo "=== fmt/lint/doc per file"
s=$(now)
fails=0
for f in src/*.cyr src/f64/*.cyr tests/*.tcyr tests/f64/*.tcyr tests/*.bcyr tests/f64/*.bcyr tests/*.fcyr tests/*.cyr \
    scripts/probes/*.cyr scripts/probes/*.bcyr docs/examples/*.cyr; do
    [ -f "$f" ] || continue
    cyrius fmt --check "$f" > /dev/null 2>&1 || { echo "fmt FAIL $f"; fails=$((fails + 1)); }
    cyrius lint "$f" 2>&1 | grep -E '^[1-9][0-9]* warnings?$|: warning' && { echo "  ^ lint $f"; fails=$((fails + 1)); }
done
# Every file's functions are documented: the library's, the examples', and the suites' and benches' (cyrius audit
# checks them too, but this loop names the file).
for f in src/*.cyr src/f64/*.cyr docs/examples/*.cyr tests/*.tcyr tests/f64/*.tcyr tests/*.bcyr tests/f64/*.bcyr \
    tests/*.fcyr tests/*.cyr; do
    [ -f "$f" ] || continue
    cyrius doc --check "$f" 2>&1 | grep -E '[1-9][0-9]* undocumented' && { echo "  ^ doc $f"; fails=$((fails + 1)); }
done
e=$(now)
echo "--- fmt/lint/doc failures $fails ($(elapsed "$s" "$e") s)"
TIMES+=("$(elapsed "$s" "$e") s  fmt/lint/doc per file")
[ "$fails" -eq 0 ] || FAILED+=("fmt/lint/doc ($fails)")
# Every freelist block in src/ goes through the allocation hook (src/owned.cyr's _shar_alloc and _shar_free, P(-1)
# part 4b), so the suites' out-of-memory sweeps (tests/oom_sweep.cyr) reach each one: the hook's three calls (an
# fl_alloc with the hook off and one with it on, and an fl_free) are the freelist's only callers.
alloc_hook() {
    local direct n
    direct=$(grep -nE '\bfl_(alloc|free|calloc|realloc)\(' src/*.cyr src/f64/*.cyr | grep -v '^src/owned\.cyr:')
    n=$(grep -cE '\bfl_(alloc|free|calloc|realloc)\(' src/owned.cyr)
    [ -n "$direct" ] && echo "$direct"
    echo "the freelist's callers in src/: $n in src/owned.cyr (the hook's three)${direct:+, and the lines above}"
    [ -z "$direct" ] && [ "$n" -eq 3 ]
}
PAT='.' run alloc_hook
PAT='.' run cyrius vet src/main.cyr
PAT='.' TAILN=2 run cyrius deps --locked
# [lib.bio]'s optional rasayan 2.0.1 (D17): resolved at its locked commit; probe P12 builds against it.
PAT='.' TAILN=2 run cyrius deps --locked --features bioenergetics
# Read by its own exit status: never piped (a pipe would report the last command's status).
PAT='ok:|FAIL|error|passed|failed' TAILN=8 run cyrius audit

# ── 5. The probes (M0 step 9): every one builds warning-free, and each agrees with its reference on three targets ──
if [ -x scripts/probes/run.sh ]; then
    PAT='probe|FAIL|refused|ok' TAILN=30 run bash scripts/probes/run.sh --gate
else
    skip "scripts/probes/run.sh"
fi

# ── 6. Bookkeeping: the upstream ledger (port plan §10); from M1 every Rust public item has its Cyrius name, and by
# M7 every Rust test is ported ──
PAT='FAIL|ledger rows|note:' run python3 -I -B scripts/upstream_ledger.py --check
if [ -f scripts/surface_parity.py ]; then
    PAT='MISSING|STALE|UNKNOWN|surface parity' run python3 -I -B scripts/surface_parity.py .
else
    skip "scripts/surface_parity.py (M1, with the first public fn)"
fi
if [ -f scripts/rust_test_ledger.py ]; then
    PAT='LEDGER|STALE|rust-test ledger' run python3 -I -B scripts/rust_test_ledger.py . --check
else
    skip "scripts/rust_test_ledger.py (M1)"
fi

echo "=== staged (must be empty: the maintainer does all git)"
git diff --cached --name-only
[ -z "$(git diff --cached --name-only)" ] || FAILED+=("staged files (the maintainer does all git)")

echo "=== step times"
printf '  %s\n' "${TIMES[@]}"
echo "=== total $(( $(date +%s) - T0 )) s"
if [ "${#FAILED[@]}" -gt 0 ]; then
    echo "=== FAILED: ${#FAILED[@]} step(s)"
    printf '  %s\n' "${FAILED[@]}"
    exit 1
fi
echo "=== all steps exited 0"
