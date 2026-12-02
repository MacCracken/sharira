# sharira port parity — measured baselines and probe results

The record of what the port's checks measured, milestone by milestone:
- the math check;
- the primitives and the generated data;
- the harness baselines on three targets;
- the probes;
- then each module's parity.

The port plan ([`sharira-port-plan.md`](sharira-port-plan.md)) says what to measure, and this file says what was
found.

## 0. Math check: the stdlib against Rust's float and integer semantics (M0 step 4, 2026-12-02)

**Probe:** `scripts/probes/p1_math.cyr`, P1 (`cyrius build scripts/probes/p1_math.cyr build/p1 && ./build/p1`,
Cyrius 6.7.18, x86_64 Linux). It is jantu's probe 0 (mastishk's and rasayan 2.0.1's before it) with three changes:
- mastishk's `powi` section is back;
- `as u16` replaces jantu's `as usize`;
- sharira adds `floor`, the degree constants and the integer operations.

**126 of jantu's 130 output lines are byte-identical here**; the other 4 are its `as usize` section. jantu's lines
were byte-identical to mastishk's, and mastishk's to rasayan's, so their findings
([jantu §0](../../../jantu/docs/development/port-parity.md), [rasayan §0](../../../rasayan/docs/development/port-parity.md))
hold for sharira exactly.

**The reference side** is the golden `math` rows (`tests/golden/math.tsv`, M0 part 2a), which
`scripts/oracle/gen.py` writes from the rules below. Where Rust's own definition matters, it is read from Rust 1.100.0's
core source as text: `library/core/src/num/f32.rs` and `f64.rs` at tag `1.100.0`, fetched from GitHub; no Rust is run.

### 0.1 What carries over from jantu's, mastishk's and rasayan's §0

- **`min` / `max`.** Rust ignores a NaN operand in either position, and on (±0, ∓0) returns the second operand. The
  stdlib's `f64_min` / `f64_max` (`a < b ? a : b`) agree except for a NaN in the **second** slot, which they return.
  The same holds for Rust's `f32::min` / `f32::max`.
- **`clamp`.** Rust's `x < lo → lo`, then `x > hi → hi`. NaN passes through, and −0 stays −0. `f64_clamp` is the same.
  Every one of sharira's `f32::clamp` calls has literal bounds with lo ≤ hi (0..1, −1..1, 0..0.5, 0..0.1), so Rust's
  panic branch is unreachable. `AxisLimit::clamp` is sharira's own function, with its own NaN rules.
- **Comparisons.** Typed float comparisons are IEEE: NaN compares false, and `+0 == −0`.
- **`is_nan` / `is_finite`.** Neither is in the stdlib. They are bit tests, or `x != x` and `(x − x) == 0`.
- **`round`.** Cyrius's `f64_round` rounds ties to even, unlike Rust's `round`. sharira's library calls no `round`.
- **`ceil`** is IEEE: `ceil(−0.5)` is −0.
- **Signed zeros.** `+ − × ÷` are IEEE. The trap is negation: Rust's `-z` for z = +0 is −0, and so is Cyrius's unary
  minus on a typed float, but `0.0 - z` is +0. The port writes unary minus wherever Rust writes `-x`.
- **`%` on float values compiles silently, at both precisions:** the integer remainder of the bit patterns
  (`7.5 % 2.0` is 8444249301319680). sharira's one float remainder (gait's `rem_euclid`) is ported on the exact
  `_shar_fmod`.
- **f32.** The binary32 table of jantu's §0.2 reproduces line for line: arithmetic, NaN and signed zeros, literals,
  the exact widening `f32_to`, the silent bit copy `var y: f64 = <f32>`, integer → f32 with one rounding, and the
  double-rounded literal `1.0000000596046448` (`0x3f800000`, where rustc gives `0x3f800001`), which is why D9 checks
  every f32 literal (none of sharira's 388 double-rounds).

### 0.2 sharira's additions

**`as u16` from a float** (allometry's spine count, `(bone_count as f32 * 0.4).max(1.0) as u16`). `f64_to` truncates,
so `f64_to(65535.9)` is 65535 as in Rust. It does not saturate: `f64_to(70000.0)` is 70000 and `f64_to(-3.5)` is −3,
where Rust gives 65535 and 0. `_shar_to_u16` / `_shar64_to_u16` transcribe Rust's cast: NaN and negatives give 0, and
65535 and past give 65535 (ADR 002 row 8).

**`floor`** is IEEE: `f64_floor(−0.5)` is −1, `f64_floor(−0)` is −0, `f64_floor(0.5)` is +0. gait's circular wrap
(`x − x.floor()`) and shortest arc (`d − (d − 0.5).ceil()`) take it at binary64 and narrow exactly.

**`powi`'s order.** compiler-rt's `__powisf2` / `__powidf2` multiply r by a per set bit, then square a. That gives
`x·x` for n = 2 and `x·(x·x)` for n = 3, which equals `(x·x)·x` exactly, since multiplication commutes. LLVM's
constant-exponent expansion is the same products for n = 2, 3, 4. `_shar_powi` / `_shar64_powi` transcribe it.

**`to_radians` / `to_degrees`**, from Rust 1.100.0's core source:

| Rust | Definition | Folded constant |
|---|---|---|
| `f32::to_radians` | `self * (consts::PI / 180.0)`, the division folded in binary32 | `0x3C8EFA35` |
| `f32::to_degrees` | `self * 57.2957795130823208767981548141051703_f32` | `0x42652EE1` |
| `f64::to_radians` | `self * (consts::PI / 180.0)` | `0x3F91DF46A2529D39` |
| `f64::to_degrees` | `self * (180.0 / consts::PI)` | `0x404CA5DC1A63C1F8` |

The probe's `30f32 * RADS_PER_DEG` is `0x3f060a92` and `0.7f32 * PIS_IN_180` is `0x42206d9d`. These are each one
binary32 multiplication, as Rust's are.

**`rem_euclid`** is core's `let r = x % rhs; if r < 0.0 { r + rhs.abs() } else { r }`. The port takes the exact `fmod`
(`_shar_fmod_core`, hisab 3.5.0's, through mastishk and jantu; `UPSTREAM(L2)`), then the one rounded addition.

**Integers: `>>` is the logical shift and `>>>` the arithmetic one.** This is the reverse of the convention in Java
and JavaScript:

| Expression | Result | Meaning |
|---|---|---|
| `-9 >> 1` | `9223372036854775803` | zero-filled: Rust's `u64 >>` |
| `-9 >>> 1` | `-5` | sign-filled: Rust's `i64 >>` |

- morphology's hash (`((x >> 33) ^ x) as u32` on a u64) must use `>>`. With `>>>` it gives `2958147785` instead of
  `810664137`, silently.
- kimiya's vendored code uses `>>>` exactly where it means the arithmetic shift (`ln`'s exponent of a possibly
  negative difference).
- Wrapping `+` and `*` on i64 are the low 64 bits, as Rust's `wrapping_add` / `wrapping_mul` on u64; the probe's two
  checks match Python's `mod 2^64`.
- `/` truncates toward zero (`-9 / 2` is −4), as C's int division in `__powisf2` does.

The `CLAUDE.md` rule follows from this.

## 1. The correctly rounded primitives (M0 step 6, 2026-12-02)

- **`scripts/vendor_crmath.py`** copies the dependency closure of eight kimiya 2.0.1 roots into `src/crmath.cyr` and
  `src/crmath_data.cyr`: 72 functions, 50 tables and 1 constant from tag `2.0.1` (`9cb3936`). The roots are `exp`,
  `ln`, `pow`, `sin`, `cos`, `sincos`, `acos` and `atan2`, with their fast and accurate paths and the accurate-path
  internals. `--check` re-derives both files from the tag.
- **`src/crf32.cyr`** gives the f32 tier's `expf`, `logf`, `sinf`, `cosf`, `sincosf`, `acosf` and `atan2f` by soorat's
  method: narrow the correctly rounded binary64 value, and settle a binary32 midpoint by the sign of the accurate
  triple-double minus it.
  - `logf`, `acosf` and `atan2f` are new to the family. Their sides read `_km_ln_acc_td`, `_km_acos_acc_td` and
    `_km_atan_acc_td` (after atan2's octant reduction).
  - atan2's tiny-quotient case (|y/x| < 2⁻⁵⁹), which f32 Euler extraction can reach, takes the sign of Dekker's exact
    remainder.
  - The f64 tier's `_shar64_cr_*` are the vendored functions under the f64 tier's names; the f32 tier's f64 islands
    call them too.
- **First check, 2026-12-02:** 14 values against Python's correctly rounded binary64 narrowed to binary32 (exact away
  from midpoints) agreed bit for bit, the tiny-quotient atan2 included.

### 1.1 The dense sweep (M0 part 2b, 2026-12-02)

`scripts/oracle/cr_verify.py` (mastishk's method, kimiya 2.0.1's argument families, sharira's call-site families)
runs every vendored primitive on about 10⁶ arguments, and each binary32 function on about 2·10⁵, against MPFR:
- on x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine), one target at a time;
- binary64: with the accurate path forced on about 10⁵ arguments each, and the fast path checked against the full
  result wherever its rounding test passes;
- binary32: with the binary64 value each narrows checked at 53 bits, and its midpoint flag against the script's own
  test.

The full run took 345 s; `--quick` (ELF + aarch64) takes about 40 s. **Every row is identical on all three targets:
the same bits and the same fast-path flags.**

| Function | Arguments | Accurate path forced | Mismatches | Fast/full differ |
|---|---|---|---|---|
| exp | 1,321,281 | 100,870 | 0 | 0 |
| ln | 1,201,725 | 100,563 | 0 | 0 |
| pow | 1,517,081 | 101,519 | 0 | 0 |
| sin | 1,271,952 | 100,649 | 0 | 0 |
| cos | 1,271,952 | 100,649 | 0 | 0 |
| sincos (both outputs) | 1,271,952 | 100,649 | 0 | 0 |
| acos | 1,176,731 | 100,615 | 0 | 0 |
| atan2 | 1,177,126 | 101,340 | 0 | 0 |

| binary32 | Arguments | Mismatches | Narrowed binary64: mismatches | Midpoints tie-broken |
|---|---|---|---|---|
| expf | 242,811 | 0 | 0 | 0 |
| logf | 231,674 | 0 | 0 | 0 |
| sinf | 204,276 | 0 | 0 | 4 |
| cosf | 204,184 | 0 | 0 | 8 |
| sincosf | 206,213 | 0 | 0 | 12 |
| acosf | 231,436 | 0 | 0 | 0 |
| atan2f | 216,202 | 0 (1,650 before the fix below) | 0 | 3,338 |
| powf | 197,165 | 0 | 0 | 99 |

The one-argument functions' samples include a screened near-midpoint section, and the 12 sin / cos midpoint arguments
from jantu's all-2³² scan (all handled). The special values and published hard cases agree with MPFR everywhere.
glibc differs from MPFR on some of them (reported, not gated): exp 1, pow 2, sin 2, cos 3, sinf 2, cosf 8.

**A defect the sweep found, and its fix.** `_shar_atan2_side` mishandled exact tiny quotients. In octant 0, when y/x
is exact and lands on a binary32 subnormal midpoint (2K+1)·2⁻¹⁵⁰, Dekker's remainder is 0, and the side function
returned 0 (a tie), so `f32_from` rounded to even. The true value atan(q) is just below q, so the result must go
toward zero: for example `atan2f(3·2⁻¹⁴⁹, 2)` is `0x00000001`, where the port gave `0x00000002`.
- **Scope.** All 1,650 mismatches of the first full run were this case, with |x| ≥ 2. sharira's own call sites
  (glam's Euler extraction, |x| ≤ 1) cannot reach it, but any `f32::atan2` caller can.
- **The wrong premise.** The comment claimed an exact quotient "is no midpoint", which is false in the subnormal
  range. kimiya's binary64 `_km_atan2_tiny` handles the same case by lowering an exact quotient by q0·2⁻¹⁰⁰.
- **The fix:** an exact quotient's side is −1 before the flip for y's sign. With it, 0 mismatches on all three
  targets.

**A gap the sweep found.** `allometry.rs:286` calls `mass_f.powf(0.33)` on a binary32 `mass_f`: 1.2.0 has one binary32
`powf`, which the plan had listed as f64. Part 2b added `_shar_cr_powf` (jantu's method, on kimiya's `_km_pow_exact`
and accurate ln and exp cores), its golden rows, its parity dispatch and its sweep. The plan and ADR 003 are amended.

**Still to come (M0 part 3, probe P3):** the exhaustive enumeration over all 2³² inputs of the one-argument binary32
functions, listing every argument whose binary64 result is a binary32 midpoint.

## 2. The golden corpus and the harness (M0 steps 5–7, 2026-12-02)

`python3 -I -B scripts/oracle/gen.py --write .` writes 18,111 rows (17,346 at part 2a; part 2b added the 765
binary32 `powf` rows):
- `constants`: 21, class A;
- `math`: 18,090, both tiers (A 6,077, B 2,080, C 9,933).

`gen.py --check` reproduces them against `scripts/oracle/digests.txt`. `mpfr_ref.py --check` re-evaluates all 9,933
class-C rows against MPFR 4.2.2, with 0 failed.

`cyrius test tests/parity.tcyr` on x86_64 ELF:

```
=== parity summary: 2 modules, 0 failing | rows: 18111 ok, 0 failed, 0 measured, 0 pending, 0 accepted (ADR 3: 0), 0 glibc-matching (failed) ===
```

The same holds under `cyrius test --bounds`.

**The stdlib's f64 builtins, as ungated shadow lines,** show what the vendored primitives replace:

| Builtin | Rows | Off by 1 ulp |
|---|---|---|
| `f64_exp` | 825 | 4 |
| `f64_sin` | 424 | 10 |
| `f64_cos` | 424 | 15 |
| `f64_ln` | 524 | 0 |

`f64_max` / `f64_min` differ from Rust on 45 of their 624 rows each: the rows with a NaN second operand. `f64_clamp`
agrees on all 272. The three-target baselines (x86_64 PE, aarch64) are M0 part 3.

## 3. glam's scalar path, transcribed (M0 step 5, part 2b, 2026-12-02)

`scripts/oracle/glam.py` transcribes the glam 0.29.3 operations sharira 1.2.0 calls, from the scalar path's files
(`src/f32/vec3.rs`, `vec2.rs`, `scalar/vec4.rs`, `scalar/quat.rs`, `mat3.rs`, `scalar/mat4.rs`, `euler.rs`,
`math.rs`), each cited by file and line, at binary32 or binary64. Points the transcription settled:
- **`normalize` is `v · (1 / √(v·v))`**, not `v / |v|`; `try_normalize` and `normalize_or_zero` accept the reciprocal
  only when it is finite and positive.
- **`Quat * Vec3`** is `v·(w² − b·b) + b·(2(v·b)) + (b × v)·(2w)`; **`Quat * Quat`** is the four four-term sums in
  glam's order; **`-q`** is `q · −1`.
- **Euler XYZ.** `from_euler` negates the y angle and multiplies one component by −1 (parity even); `to_euler` goes
  through `Mat3::from_quat`, switches branch at `cy > 16·ε`, and negates all three angles, so
  `to_euler(IDENTITY)` is (−0, +0, −0), and the degenerate branch's third angle is −0.
- **`slerp`** lerps above `dot > 1 − ε` and otherwise takes three separate `sin` calls around `acos_approx`. **glam's
  f32 `acos_approx` is DirectXMath's 7-degree polynomial, but its f64 one is `acos(clamp(x, −1, 1))`**
  (`src/f64/math.rs:116`): the f64 tier's `slerp` with the correctly rounded `acos` is glam's own `DQuat::slerp`, not a
  divergence (D15 and ADR 006 amended). The polynomial's literals round to the nearest binary32 as rustc rounds them
  (`1.5707963` is `0x3fc90fda`, one ulp below f32 π/2).
- **`transform_point3` and `mul_vec4`** accumulate in different textual orders; IEEE addition commutes, so each
  `a + res` is `res + a` exactly.

Its self-checks (both precisions): unit-norm quaternions, a quarter turn about Z, Euler round trips, `from_mat3`
inverting `Mat3::from_quat` up to sign, q·q⁻¹ = 1, `transform_point3` as rotate-then-translate, `Mat4` products,
`slerp`'s ends and lerp branch, `acos_approx` within 2·10⁻⁶ of `acos` in binary32 and equal to it in binary64, and
`to_euler(IDENTITY)`'s signed zeros. The bit-for-bit check against `src/vecmath.cyr` is probe P4 (M1b). glam's SSE2
orders, for class F's x86_64 model, join there too.

## 4. Field layouts (M0 step 5, part 2b, 2026-12-02)

`scripts/oracle/layout.py` computes every struct's layout from its declaration, with the guide's rules: fields
**packed** (no padding), the widths of "Field types (v6.6.10)", nested structs inline. Its `--self-test` compiled a
sample with the project's toolchain:
- probe 0's bone record, `SharVec3`, `SharQuat` and a mixed-width struct `{ a: u8; b: i64; c: f32; d: u16; e:
  SharVec3; f: f64; }` (35 bytes);
- their f64 twins (`Shar64Bone` 88 bytes, `Shar64Mixed` 51).

**74 of 74 checks pass**, warning-free: every `sizeof`, every scalar field (nested ones by path, `b.local_rotation.x`)
written through the field and read back at the model's offset, and every generated helper's address. The helpers'
form — an untyped parameter and a `*T` return, `fn _shar_bone_local_rotation_at(p): *SharQuat { return p + 36; }` —
compiles without the typed-pointer warning. The f64 tier's helpers go to `src/f64/layout_data.cyr`, because they name
`Shar64*` types the f32 bundle does not have.

## 5. Class F: Rust 1.2.0's own bits (M0 step 5, part 2b, 2026-12-02)

`scripts/oracle/libm_model.py --report .` recomputes every class-C golden row with glibc 2.44's functions (x86_64),
which is what sharira 1.2.0's float methods call, and compares them with the reference (measured, never gated):

| Function | Rows | Misrounded by glibc | Max |
|---|---|---|---|
| `f32::cos` | 424 | 9 | 1 ulp |
| `f32::sin_cos` | 424 | 9 (the cos half) | 1 ulp |
| `f32::sin` | 424 | 2 | 1 ulp |
| `f32::ln` | 524 | 2 | 1 ulp |
| `f32::exp`, `f32::acos`, `f32::atan2`, `f32::powf` | 825, 536, 929, 765 | 0 | — |
| `f64::powf` | 982 | 0 | — |

glibc's `cosf` misrounds about 1 row in 47 here (soorat measured about 1 in 75 over its own arguments). Every such row
is one where the port's f32 tier and Rust 1.2.0 differ in the last bit, by design (ADR 003). The model's other half,
glam's SSE2 order, joins at M1b.

## 6. The probes (M0 step 9, part 3a, 2026-12-02)

`bash scripts/probes/run.sh` builds each probe warning-free for x86_64 ELF, aarch64 and PE, runs it on each target
(one at a time), and compares its output with its reference. Results on Cyrius 6.7.18:

| Probe | What it pins | Result |
|---|---|---|
| **P0** `p0_lang.cyr` | the language facts the port rests on (below) | its 16 lines identical on all three targets; its claims hold |
| **P1** `p1_math.cyr` | the math check of §0 (numbered P0 at part 2a) | its 151 lines identical on ELF and PE; aarch64 differs only in the sign of 9 default NaNs (below) |
| **P2** `p2_rem_euclid.cyr` | `_shar_rem_euclid` / `_shar64_rem_euclid` on 10⁶ seeded arguments each | identical to `p2_rem_euclid.py` (Rust's `rem_euclid` on Python's exact `math.fmod`) on all three targets: the same digest and first results |
| **P8** `p8_hygiene.cyr` | float hygiene: no FMA contraction, long positional literals, negation's sign | all 11 checks pass, identical on all three targets |

**P0's facts:**
- f32 fields pack: a vector is 12 bytes, a quaternion 16, the bone record 52. A nested `b.rot.y` lands at the record's
  byte 40.
- A typed `*P0Bone` plus 2 is two records on (156 bytes from the base, with `b` at record 1), not two bytes.
- **The struct-call-into-field miscompile still reproduces on sharira's shape:** `l.u = p0_half(l.v)` with f32
  vectors stores 4.0, the argument, instead of 2.0, the result (I/2026-11-09-field-store-of-struct-call-copies-a-
  field-argument). Binding the call to a local first stores 2.0. The `CLAUDE.md` rule, and the vector layer's
  out-pointer form, stay mandatory.
- Compile-time facts, checked with `-D`:
  - `&b.rot` is refused ("the address of a field is not taken");
  - `fn f(): f32` is refused ("type 'f32' cannot be a fn return type");
  - `const K: f32` is refused ("a const takes no type annotation");
  - an f64 literal to the right of an f32 builds with exactly one warning.

**P1 on aarch64.** The 9 lines that differ all print a default NaN, from `0/0`, `sqrt(−1)`, the NaN-returning `min` /
`max` / `clamp` / `ceil`, and the f32 `0/0`. x86_64's default NaN has the sign bit set (`0xfff8000000000000`,
`0xffc00000`) and aarch64's has it clear (`0x7ff8…`, `0x7fc00000`). Rust leaves a NaN's sign and payload unspecified,
and class A matches any NaN, so this is no divergence. P1 has its own aarch64 pin (`p1_math.expected-aarch64`), so any
other change still shows.

**P8:**
- `(1 + 2⁻²⁷)² − (1 + 2⁻²⁶)` is 0 in binary64 (fused it would be 2⁻⁵⁴), and the binary32 analogue is 0: Cyrius
  contracts no `a·b + c`, as neither Rust nor the Python model does.
- `0.00000005670374419` (the Stefan–Boltzmann constant as `src/constants.cyr` writes it) and `0.039999999999999994`
  (`C_ECC`'s binary64) parse to the nearest binary64.
- An exponent literal is still a compile error.

**Moved to their milestones** (they need ported modules):
- P4 (glam.py against `src/vecmath.cyr` bit for bit, and `acos_approx` against `acosf` over every f32 in [−1, 1]):
  M1b;
- P5 (memory soaks): M2c and M3;
- P7 (JSON): M1a;
- P11 (the f64 transform on a real module): with the first f32 module, M1;
- P12's `MetabolicCoupling` rows: M4.

P3, P6, P9, P10 and P12's resolution are M0 part 3b.

## 7. The gates on three targets (M0 step 8, part 3a, 2026-12-02)

`bash scripts/gates.sh` (mastishk's, adapted) runs every gate one step at a time, with logs in `build/gates/`.
**First clean run, 2026-12-02: every step exits 0, 138 s.**

| Gate | Result |
|---|---|
| The reference | `mpfr_ref.py` self-checks; `gen.py --check`, then `--write`; `mpfr_ref.py --check` (9,933 class-C rows); `vendor_crmath.py --check`; `glam.py`; `layout.py --check` and `--self-test`; `gen_f64.py --self-test` and `--check`; `libm_model.py --report` (measured) |
| The sweep | `cr_verify.py --quick` on ELF, aarch64 and PE: all correctly rounded, identical on every target (120 s, most of the run) |
| Build and bundle | `cyrius build` warning-free; `distlib --check` current |
| The corpus | `cyrius test` on ELF, ELF `--bounds`, PE (wine) and aarch64 (qemu): **one parity summary line on all four**, 18,111 rows ok; the per-function lines identical to ELF's apart from the ungated builtin shadow lines |
| Bench, fuzz | run clean (the scaffold's) |
| Hygiene | fmt, lint and doc per file clean; `vet`; `deps --locked`; `cyrius audit` |
| The probes | `scripts/probes/run.sh`: P0, P1, P2 and P8 against their references on all three targets, the five compile-time facts (§6) |
| Skipped, with their milestone | coverage (M1: no public `shar_` fn yet), `surface_parity.py` and `rust_test_ledger.py` (M1), the example (M7), `deps --locked --features bioenergetics` (part 3b, probe P12) |

The first full run failed one step, the per-file lint: a comment line of `p2_rem_euclid.cyr` over 120 characters. That
is the kind of thing the gate is for. It was fixed, and the run repeated clean.
