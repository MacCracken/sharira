<!-- Draft for ganita: appended to docs/development/issues/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md (after jantu's section, which is drafted and not yet filed) -->

## A ninth consumer: sharira (2026-12-02), and binary32 at ln, acos, atan2, sincos and pow

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; `sharira/docs/development/sharira-port-plan.md` §8.1, ledger L1)
computes in f32, with f64 islands, and 2.1.0 adds a generated f64 tier. Its call sites:
- `exp` 6 (muscle force-length, tendon), `ln` 1 (fatigue endurance), `cos` 1 (pennation);
- `acos` 2 (IK's `rotation_between`, the joint-violation angle);
- glam's `sin_cos` (`Quat::from_axis_angle`, `from_euler`) and `atan2` (`to_euler`, three per call);
- `powf` once at f32 (allometry's limb offset) and 5 times at f64 (the bridges, allometry's `scale`).

So it needs eight functions correctly rounded at both precisions: `exp`, `ln`, `sin`, `cos`, `sincos`, `acos`,
`atan2` and `pow`. Meanwhile it vendors kimiya 2.0.1's eight roots (72 functions and 50 tables,
`sharira/scripts/vendor_crmath.py`). It builds binary32 from them by soorat's and jantu's narrowing method
(`sharira/src/crf32.cyr`). Its `logf`, `acosf` and `atan2f` are new to the family: their tie-breaks read kimiya's
accurate-path triple-doubles (`_km_ln_acc_td`, `_km_acos_acc_td`, and `_km_atan_acc_td` after atan2's octant
reduction).

**The midpoints** (probe P3, `sharira/docs/development/port-parity.md` §6; all 2³² binary32 inputs per function):

| Function | Arguments whose correctly rounded binary64 is a binary32 midpoint | Plain narrowing misrounds | glibc 2.44 misrounds |
|---|---|---|---|
| `expf` | 0 | — | — |
| `logf` | 8: 3.08·10⁻²⁰, 0.01179, 9.473, 5.80·10⁷, 2.35·10⁸, 1.28·10²³, 3.99·10²³, 5.50·10²⁸ | 5 | 3 |
| `sinf` | 4: ±9,830.398, ±1.30·10³¹ | 2 | 2 |
| `cosf` | 8: ±3.45·10¹⁵, ±1.10·10¹⁹, ±1.73·10²⁰, ±2.64·10³⁵ | 4 | 4 |
| `acosf` | 2: 1.59·10⁻⁸, 2.49·10⁻⁴ | 2 | 0 |

- The `exp`, `sin` and `cos` lists match jantu's scan argument for argument (two independent enumerations), and
  the `ln` and `acos` lists are new.
- Four of the 22 fall inside the ranges sharira's call sites reach: `logf` at 0.01179 and 9.473, and `acosf` at
  1.6·10⁻⁸ and 2.5·10⁻⁴ (a dot product near 0 in `rotation_between`).
- Each is a golden row, plus a `sincos` row for each sin or cos argument: 34 rows, all at 0 ulp on x86_64 ELF, aarch64
  and PE. The list, with each binary64 value checked against MPFR, is `sharira/scripts/oracle/midpoints32.tsv`.

**`atan2f` has a tie case that no one-argument function has.** When y/x is exact and lands on a binary32 subnormal
midpoint (2K+1)·2⁻¹⁵⁰, the exact remainder is 0. A tie-break that reads that as a tie rounds to even, but atan(q) is
just below q, so the result must go toward zero. For example, `atan2f(3·2⁻¹⁴⁹, 2)` is `0x00000001`, not
`0x00000002`. sharira's dense MPFR sweep found it: 216,202 `atan2f` arguments, 3,338 tie-broken, and all 1,650 first-run
mismatches were this case, with |x| ≥ 2. kimiya's binary64 `_km_atan2_tiny` handles the same case by lowering an
exact quotient by q0·2⁻¹⁰⁰. It belongs in the tier's tests.

**What it costs** (probe P9, `taskset -c 3`, x86_64, 1,024 varied arguments a call; the loop floor of 2–3 ns is not
subtracted):

| | binary32 (narrowed, tie-broken) | binary64 | stdlib builtin (not correctly rounded) |
|---|---|---|---|
| exp | 72 ns | 45 ns | 20 ns |
| ln | 88 ns | 53 ns | 22 ns |
| sin / cos | 110 ns | 83 / 87 ns | 35 / 37 ns |
| sincos (both) | 158 ns | 116 ns | — |
| acos | 162 ns | 141 ns | — |
| atan2 | 140 ns | 119 ns | — |
| pow | 154 ns | 133 ns | — |

sharira's binary32 layer adds 21–35 ns to each binary64 call: the widening, the midpoint test and the narrowing.
jantu's adds about 6 ns, because a two-test fast path on the result's bits rules out a midpoint first. These are two
implementations of the same method with different costs, and every further f32 port would add another. One tier
would carry the fast one.

**Ask.** The binary32 tier jantu asked for, extended to `ln`, `acos`, `atan2`, `sincos` and `pow`: narrowing plus the
accurate-path tie-break. Its test rows would be the 22 midpoint arguments above, jantu's lists, and the `atan2f`
tiny-quotient case. The binary64 tier would add `acos`, `atan2` and `sincos`, seeded from kimiya's. sharira would then
drop its private copy (72 functions, 50 tables) and `crf32.cyr`, with every class C row re-run at 0 ulp.
