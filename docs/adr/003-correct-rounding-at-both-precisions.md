# 003 — Correct rounding at both precisions

**Status**: Accepted
**Date**: 2026-12-02

## Context

sharira 1.2.0 calls Rust std's float functions, which go to the host's glibc, directly and through glam 0.29.3:

- `exp` (f32) at 6 sites: the muscle force-length and tendon curves;
- `cos` (f32) at 1: pennation;
- `acos` (f32) at 2: IK's `rotation_between` and the joint violation;
- `ln` (f32) at 1: the fatigue endurance closed form;
- `powf` (f64) at 5: the bridges (4) and allometry's `scale`; (f32) at 1: allometry's limb offset `mass_f.powf(0.33)`;
- inside glam: `sin_cos` (`Quat::from_axis_angle`, `from_euler`) and `atan2` (`to_euler`, three per call);
- `sqrt` in glam's lengths and normalizations, `to_euler` and `from_mat3`.

None of them is correctly rounded everywhere: soorat measured glibc's `cosf` misrounding about 1 argument in 75.
The Cyrius 6.7.18 builtins are within 1 ulp but not correctly rounded, and `exp` / `ln` / `atan` give different bits
on x86 (x87) and aarch64 (a polyfill). The stdlib has no `fmod` / `rem_euclid`, `is_nan` or `is_finite`, and its
`f64_min` / `f64_max` ignore a NaN only as the first operand, where Rust ignores it in either position. sharira has 38
`min` / `max` / `clamp` sites and the 1.2.0 audit's NaN guards throughout.

The maintainer's standing policy, shared by kimiya, ushma, rasayan, pramana, mastishk and jantu, is to be better than
glibc. Under ADR 001 the golden values are correctly rounded at each precision, so the port's primitives must be too.

## Decision

1. **Every transcendental sharira calls is correctly rounded and target-independent, in both tiers.**
   - **binary64**: `exp`, `ln`, `pow`, `sin`, `cos`, `sincos`, `acos` and `atan2`, vendored from kimiya 2.0.1 (2.0.2
     since sharira 2.1.2, which writes its tables as `const` string literals) by `scripts/vendor_crmath.py` (pramana's
     tool): the dependency closure of those roots, renamed `_km_` → `_shar_km_`, in `src/crmath.cyr` and
     `src/crmath_data.cyr`. `--check` re-derives both from the tag. The f64 tier calls them as `_shar64_cr_*`. The
     f64 `pow` of allometry and the bridges uses them in both tiers.
   - **binary32**: `_shar_cr_expf`, `_shar_cr_logf`, `_shar_cr_sinf`, `_shar_cr_cosf`, `_shar_cr_sincosf`,
     `_shar_cr_acosf`, `_shar_cr_atan2f` and `_shar_cr_powf` in `src/crf32.cyr`, by soorat's method. Evaluate the
     correctly rounded binary64 function on the widened argument and narrow it. The narrowing is the correctly rounded
     binary32 unless the binary64 result is exactly an f32 midpoint; then the function's accurate path settles the tie.
     *(Amended 2026-12-02, M0 part 2b: `_shar_cr_powf` added for allometry's binary32 `mass_f.powf(0.33)`, which the
     first list missed; `atan2f`'s tie-break fixed for exact tiny quotients at a subnormal midpoint, which
     `scripts/oracle/cr_verify.py` found.)*
     - Probe P3 enumerates every such argument over all 2³² inputs for the one-argument functions, and each becomes a
       golden row.
     - `atan2f` and `powf` get dense MPFR sweeps (two arguments: no exhaustive run).
   - *(Amended 2026-12-24, sharira 2.2.0 on cyrius 6.7.24: both sets are the stdlib's now. ganita's correctly rounded
     tier has the eight functions at both precisions; it took the binary64 ones from kimiya and the binary32 narrowing
     from sharira 2.1.1. `src/crf32.cyr` keeps sharira's names and calls ganita's functions; the vendored files and
     `scripts/vendor_crmath.py` are gone. No golden row moved. `scripts/oracle/cr_verify.py` checks what sharira calls
     against MPFR on x86_64, aarch64 and Windows: 0 misrounded of its 11.9 million arguments, and the same bits on the
     three. One result changed that no row held: `powf` with a signaling NaN, at an exponent of ±0 or a base of 1, is a
     quiet NaN, as `pow` gives since 2.1.2; it was 1.)*
   - `sqrt`, `floor` and `ceil` go through f64 (`f32_from(f64_sqrt(f32_to(x)))`), which is correctly rounded in
     binary32 too, since 53 ≥ 2·24 + 2.
   - `UPSTREAM(L1)` until ganita's correctly rounded tier lands, with a binary32 tier. *(It has: closed 2026-12-24.)*
2. **Rust's semantics where they are load-bearing**, in sharira's own `src/mathx.cyr`, at both precisions:
   - `_shar_min`, `_shar_max` and `_shar_clamp` follow Rust's NaN rules;
   - `_shar_is_finite` and `_shar_is_nan` are bit tests;
   - `_shar_rem_euclid` is exact (`UPSTREAM(L2)`, after mastishk's stand-in; since 2.2.0 `lib/math.cyr`'s exact
     `f32_rem_euclid` and `f64_rem_euclid`, closed);
   - `_shar_powi` follows `__powisf2` / `__powidf2`'s multiplication order;
   - the float → integer casts saturate as Rust's do, with NaN → 0 (`as u16` through `lib/math.cyr` since 2.2.0);
   - `to_radians` / `to_degrees` use core's constants.
3. **Class C compares at 0 ulp against the MPFR-evaluated reference at the operand's precision.** There is no
   "accepted where glibc misrounds" category. A port value that matches glibc's misrounding on a row is a failure.
   1.2.0's glibc bits are measured as class F, not gated.
4. **Functional parity is unchanged.** Results, error codes, check order and branches follow the spec. If a correctly
   rounded primitive changes a branch (a reachability verdict, a gait phase), the reference takes the other branch,
   and so must the port.

## Consequences

- **Positive**
  - Results are the best each precision can hold, and identical on x86_64 ELF, PE and aarch64. Together with glam's
    scalar order (ADR 006), FK, IK and every quaternion give the same bits everywhere, which 1.2.0 could not.
- **Negative**
  - sharira carries another private copy of the primitives, plus a binary32 narrowing layer, about the size of
    sharira itself, until ganita's correctly rounded tier lands. It joins that issue as a consumer and adds `acos`,
    `atan2` and `sincos` to the set the tier must cover. *(Gone in 2.2.0. ganita's tables are module variables, so a
    program that calls one of the functions holds 37,256 bytes of static data on x86_64 where 2.1.2's literals gave
    22,376; two libraries that call them share one copy.)*
  - A correctly rounded primitive costs several times glibc's. Joint clamping (three `atan2f` and three `sincosf` per
    call) and IK (`acosf` and `sincosf` per joint) pay the most. This is measured (probe P9), not gated.
- **Neutral**
  - Bit-identical speedups stay in scope: `sincos` for one angle instead of separate `sin` and `cos`, or later a
    dedicated binary32 algorithm per function, checked against the narrowing over all 2³² inputs.

## Alternatives considered

- **The stdlib builtins or ganita's f32 functions (≤ 1 ulp).** Rejected: not correctly rounded, and not the same bits
  on every target.
- **hisab 3.5's quaternion constructors.** Rejected: they call the stdlib's `f64_sin` / `f64_cos` (ADR 006).
- **Matching glibc's bits.** Rejected: it defines correct as one implementation's output, which ADR 001 rules out.
- **Narrowing the binary64 result without the midpoint test.** Rejected: double rounding gives the wrong binary32 at
  every argument whose binary64 result is an exact midpoint.
