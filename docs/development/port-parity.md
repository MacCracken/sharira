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
  every f32 literal (none of sharira's 406 double-rounds; 388 before M1a part 2, when the library-part cut still
  dropped ik.rs).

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

`python3 -I -B scripts/oracle/gen.py --write .` writes 18,145 rows (17,346 at part 2a; part 2b added the 765
binary32 `powf` rows, and part 3b probe P3's 34 midpoint rows, §6):
- `constants`: 21, class A;
- `math`: 18,124, both tiers (A 6,077, B 2,080, C 9,967).

`gen.py --check` reproduces them against `scripts/oracle/digests.txt`. `mpfr_ref.py --check` re-evaluates all 9,967
class-C rows against MPFR 4.2.2, with 0 failed.

`cyrius test tests/parity.tcyr` on x86_64 ELF:

```
=== parity summary: 2 modules, 0 failing | rows: 18145 ok, 0 failed, 0 measured, 0 pending, 0 accepted (ADR 3: 0), 0 glibc-matching (failed) ===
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
| `f32::cos` | 432 | 13 | 1 ulp |
| `f32::sin_cos` | 436 | 15 | 1 ulp |
| `f32::sin` | 428 | 4 | 1 ulp |
| `f32::ln` | 532 | 5 | 1 ulp |
| `f32::exp`, `f32::acos`, `f32::atan2`, `f32::powf` | 825, 538, 929, 765 | 0 | — |
| `f64::powf` | 982 | 0 | — |

On the drawn rows (part 2b) glibc's `cosf` misrounds about 1 in 47; soorat measured about 1 in 75 over its own
arguments. Every such row is one where the port's f32 tier and Rust 1.2.0 differ in the last bit, by design (ADR 003).
The model's other half, glam's SSE2 order, joins at M1b.

**On P3's midpoint rows (part 3b)**, the hardest arguments there are, glibc misrounds half: 4 of the 8 `cosf`, 3 of
the 8 `logf` and 2 of the 4 `sinf`, but neither `acosf` row. That is 9 more misrounded rows (the counts above include
them).

## 6. The probes (M0 step 9, parts 3a and 3b, 2026-12-02)

`bash scripts/probes/run.sh` builds each probe warning-free for x86_64 ELF, aarch64 and PE, runs it on each target
(one at a time), and compares its output with its reference. Results on Cyrius 6.7.18:

| Probe | What it pins | Result |
|---|---|---|
| **P0** `p0_lang.cyr` | the language facts the port rests on (below) | its 16 lines identical on all three targets; its claims hold |
| **P1** `p1_math.cyr` | the math check of §0 (numbered P0 at part 2a) | its 151 lines identical on ELF and PE; aarch64 differs only in the sign of 9 default NaNs (below) |
| **P2** `p2_rem_euclid.cyr` | `_shar_rem_euclid` / `_shar64_rem_euclid` on 10⁶ seeded arguments each | identical to `p2_rem_euclid.py` (Rust's `rem_euclid` on Python's exact `math.fmod`) on all three targets: the same digest and first results |
| **P8** `p8_hygiene.cyr` | float hygiene: no FMA contraction, long positional literals, negation's sign | all 11 checks pass, identical on all three targets |
| **P10** `p10_platform.cyr` | `[lib]`'s modules on the targets beyond the gated three (D10) | builds warning-free for AGNOS userspace (`--agnos`, 104,992 bytes) and the bare-metal kernel target (`--target=x86_64-bare-metal-elf`, 86,952 bytes, a multiboot2 image); neither runs here. Its hosted builds print the same 3 values on all three targets |
| **P12** `p12_rasayan.cyr`, `p12_names.py` | rasayan 2.0.1 as `[deps.rasayan]` (D17) | resolves at its tag and locks by commit; sharira's math layer and rasayan's bundle build into one program warning-free, and its 15 lines are identical on all three targets; no top-level name collides |
| **P3** `p3_midpoints.cyr` | every binary32 argument of `exp`, `ln`, `sin`, `cos`, `acos` whose correctly rounded binary64 value is a binary32 midpoint (all 2³² inputs, x86_64) | 22 arguments (exp 0, ln 8, sin 4, cos 8, acos 2), pinned in `scripts/oracle/midpoints32.tsv`; their 34 class-C rows pass at 0 ulp on all three targets |
| **P6** `p6_drift.py`, `p6_drift.cyr` | what binary32 costs 1.2.0 against binary64 (port plan §3.2), in Python and MPFR; from M8 part 2b also on the library, both tiers on `[lib.dual]`, with FABRIK (§45) | fatigue stalls on about half its 60 Hz steps; the gait phase is off 0.06 cycles at 10⁶ s; FK, activation and slerp negligible; FABRIK differs only below 10⁻⁷. The library's 38 lines are identical to the models' on all three targets. ADR 005 has the table |
| **P9** `p9_cost.bcyr` | what correct rounding, record copies, `#inline` and the FK and IK skeletons cost | measured, never gated (below); `run.sh` requires all 38 benches to report, warning-free |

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

**P3, the binary32 midpoints** (ADR 003). `crf32` narrows a correctly rounded binary64 value to binary32. That is
correct except where the binary64 value is exactly a binary32 midpoint; there the accurate path decides the side.
`p3_midpoints.cyr` walked every finite binary32 pattern per function (five scans in parallel, one per core) and listed
those arguments:

| Function | Midpoints | Scan |
|---|---|---|
| `expf` | 0 | 161 s |
| `logf` | 8: 3.08·10⁻²⁰, 0.01179, 9.473, 5.80·10⁷, 2.35·10⁸, 1.28·10²³, 3.99·10²³, 5.50·10²⁸ | 274 s |
| `sinf` | 4: ±9,830.398 and ±1.30·10³¹ | 1,563 s |
| `cosf` | 8: ±3.45·10¹⁵, ±1.10·10¹⁹, ±1.73·10²⁰, ±2.64·10³⁵ | 1,563 s |
| `acosf` | 2: 1.59·10⁻⁸ and 2.49·10⁻⁴ | 245 s |

- sin's come in ± pairs because sin is odd, and cos's because cos is even.
- The sin and cos scans take six times longer because their large arguments go through the Payne–Hanek reduction.
- `sincosf` narrows the same two values, so each sin or cos argument is also a `sin_cos` row.
- `gen.py` reads the list, checks each binary64 against MPFR, checks that it is a midpoint, and checks the counts. It
  writes 34 class-C rows; the corpus is now 18,145 rows.
- All 34 pass at 0 ulp on ELF, ELF `--bounds`, PE and aarch64, so the tie-break is gated at every argument that
  reaches it.
- Four lie inside the ranges the call sites reach and the corpus draws: `logf` at 0.01179 and 9.473, and `acosf` at
  1.6·10⁻⁸ and 2.5·10⁻⁴ (a dot product near 0 in IK's `rotation_between`). The other 18 are far outside: sin and
  cos only at |x| ≥ 9,830, and `logf` beyond 10⁷ or below 10⁻¹⁹.
- The rest of P3 ran at part 2b: `vendor_crmath.py --check`, and `cr_verify.py --quick` on three targets (in every
  gate run), with the dense sweeps for `atan2f` and the binary64 `pow`. The per-call cost is P9's.

**P6, binary32 against binary64** (`python3 -I -B scripts/probes/p6_drift.py`; ADR 005 has the full table):
- `FatigueState::update` at dt 1/60 s, demand 0.3 for an hour: 103,698 of 216,000 steps stall in binary32, the pools
  differ by up to 5.0·10⁻⁴, and MF settles at 0.817950 against binary64's 0.818048. At dt 1 s: 1,866 stalls,
  4.5·10⁻⁶.
- `limb_cycle_position`: the phase error is 9.7·10⁻⁴ cycles at 10⁴ s, 5.9·10⁻² at 10⁶ s (11.6 days) and 0.42 at
  10⁷ s, the time's ulp over the 0.6 s duration.
- FK tip error 2.5·10⁻⁶ m on 100 bones, 5.0·10⁻⁵ m on 500; activation ≤ 3.7·10⁻⁷; repeated `slerp` keeps the norm
  within 4.8·10⁻⁷ of 1.
- The f32 tier keeps all of it, as 1.2.0 has it (ADR 005); the f64 tier removes it.
- M8 part 2b took these cases again on the library itself, both tiers, and added FABRIK (§45).

**P9, cost** (`taskset -c 3 cyrius bench scripts/probes/p9_cost.bcyr`, two runs agreeing within 2 ns; the loop
floor is 2–3 ns, not subtracted). Correct rounding, per call, over 1,024 varied arguments:

| binary32 (`crf32`) | ns | binary64 (`crmath`) | ns | stdlib builtin (not correctly rounded) | ns |
|---|---|---|---|---|---|
| `expf` | 72 | `exp` | 45 | `f64_exp` | 20 |
| `logf` | 88 | `ln` | 53 | `f64_ln` | 22 |
| `sinf` / `cosf` | 110 | `sin` / `cos` | 83 / 87 | `f64_sin` / `f64_cos` | 35 / 37 |
| `sincosf` (both) | 158 | `sincos` (both) | 116 | — | — |
| `acosf` | 162 | `acos` | 141 | — | — |
| `atan2f` | 140 | `atan2` | 119 | — | — |
| `powf` | 154 | `pow` | 133 | — | — |

- binary32 costs 21–35 ns more than binary64: the widening, the midpoint test and the narrowing around the same
  binary64 call. That is a bit-identical speedup to try later (port plan §3.4).
- Correct rounding costs 2–2.5× the stdlib's x87 builtins.
- The helpers: `_shar_clamp` 7 ns, `_shar_rem_euclid` 20, `_shar_powi(x, 3)` 12.
- Record copies by struct assignment: 3 ns for a 52-byte bone, 8 ns for a 64-byte `Mat4`.

**The skeletons** have 1.2.0's operation counts in glam's scalar order, on out-pointer helpers over packed records;
the bit-exact forms are M1b's and M3's:

| Bench | Cyrius | Rust 1.2.0 | Ratio | Where the time goes |
|---|---|---|---|---|
| `fk_chain_100` | 17.3 µs | 1,431 ns | 12× | per bone: `Quat * Quat` 21 ns, `Mat4::from_rotation_translation` 25 ns, `Mat4 * Mat4` 111 ns |
| `ik_two_bone` | 1.10 µs | 444 ns | 2.5× | two `acosf` and two `sincosf`, about 640 ns; the rest is scalar vector work |

- The `Mat4` product costs the same in binary32 and binary64 (111 and 112 ns), and the same with `a`'s 16 entries
  read into locals once (115 ns). So the cost is scalar float arithmetic as the compiler emits it (about 1 ns per
  operation, 112 per product), not the precision, the loads or the calls. glam's SSE2 does the product in a few ns.
  soorat measured 115 ns for its straight-line form, so the vector layer's helpers land in this band whatever their
  shape.
- FK will be about 12× Rust until the compiler's float codegen improves; the f64 tier costs the same. This is
  upstream's to fix (I/2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops gets sharira's numbers as an
  addendum, part 3c). The port changes no formula to recover it, since only bit-identical speedups are allowed.
- **`#inline`** takes only a body that is one `return` expression, at most 32 tokens, with at most 2 parameters and no
  `*T` parameter. On `x * x + y` it saves 3 ns per call (5 → 2 ns, the loop floor). Every out-pointer vector helper
  has three parameters, two of them `*T`, so none qualifies; the scalar shims in `mathx` that are one expression can
  use it. These are the refusals of I/2026-11-11-inline-refuses-small-numeric-helpers, which gets sharira's numbers
  as an addendum.

**P10, platforms (D10).** The math layer (`constants`, `crmath_data`, `crmath`, `crf32`, `mathx`) needs no stdlib leaf
that the two extra targets lack. AGNOS userspace builds unchanged. The bare-metal kernel target builds with
`-D P10_BARE`, which writes the results to a global instead of stdout and calls `main()` as a statement; a kernel image
has no host output and no `sys_exit_group`. Nothing in `[lib]` reads the host either, so the same holds when the later
modules land, except `logging`, which writes through sakshi; it is checked at M1a. Neither image runs here (no AGNOS
host or bare-metal harness), so P10 records that they build, not that they compute.

**P12, rasayan 2.0.1 (D17).**
- `cyrius deps --features bioenergetics` resolves `[deps.rasayan]` at tag 2.0.1 and pins its commit
  (`f04fea29…`) in `cyrius.lock`, now 41 entries. It vendors `dist/rasayan.cyr` as `lib/rasayan.cyr`, plus the stdlib
  leaves rasayan's bundle needs and sharira's `[lib]` does not (`bayan`, `chrono`, `hashseed`, `log`, `sakshi`,
  `slice`, `unicode/`). `cyrius deps --locked --features bioenergetics` is now a gate step.
- The probe calls every rasayan function 1.2.0's `MetabolicCoupling` calls (`ry_met_from_power`, `_set_exertion`,
  `_tick`, `_energy_available`, `ry_fatigue_rate_from_energy`, `_is_anaerobic`, `ry_recovery_rate_modifier`,
  `ry_atp_demand_from_power`) for a resting step (50 W, 1/60 s) and a sprinting one (900 W, 1 s), plus one sharira
  primitive. Its 15 lines are pinned (`p12_rasayan.expected`) and identical on all three targets.
- `p12_names.py`: rasayan's bundle defines 1,480 top-level names (fns, globals, consts, structs, enums and enum
  members) and sharira's `src/` 214; they share none. A shared name would be a silent wrong call, since Cyrius keeps
  the last of two definitions (I/2026-11-11-duplicate-fn-across-bundles-last-wins). The check reruns in every gate.
- The tick rows against the Python model of rasayan 1.2.0's `energy.rs` are M4's, with the coupling.

**Moved to their milestones** (they need ported modules):
- P4 (glam.py against `src/vecmath.cyr` bit for bit, and `acos_approx` against `acosf` over every f32 in [−1, 1]):
  M1b;
- P5 (memory soaks): M2c and M3;
- P7 (JSON): M1a;
- P11 (the f64 transform on a real module): with the first f32 module, M1;
- P12's `MetabolicCoupling` rows: M4.


## 7. The gates on three targets (M0 step 8, parts 3a and 3b, 2026-12-02)

`bash scripts/gates.sh` (mastishk's, adapted) runs every gate one step at a time, with logs in `build/gates/`.
**First clean run, part 3a: every step exits 0, 138 s. Part 3b's: every step exits 0, 167 s** (the probe step grew
from about 10 s to 19 s with P9, P10 and P12).

| Gate | Result |
|---|---|
| The reference | `mpfr_ref.py` self-checks; `gen.py --check`, then `--write`; `mpfr_ref.py --check` (9,967 class-C rows); `vendor_crmath.py --check`; `glam.py`; `layout.py --check` and `--self-test`; `gen_f64.py --self-test` and `--check`; `libm_model.py --report` (measured) |
| The sweep | `cr_verify.py --quick` on ELF, aarch64 and PE: all correctly rounded, identical on every target (120–141 s, most of the run) |
| Build and bundle | `cyrius build` warning-free; `distlib --check` current |
| The corpus | `cyrius test` on ELF, ELF `--bounds`, PE (wine) and aarch64 (qemu): **one parity summary line on all four**, 18,145 rows ok; the per-function lines identical to ELF's apart from the ungated builtin shadow lines |
| Bench, fuzz | run clean (the scaffold's) |
| Hygiene | fmt, lint and doc per file clean (probes and the P9 bench included); `vet`; `deps --locked`, and `deps --locked --features bioenergetics` (from part 3b); `cyrius audit` |
| The probes | `scripts/probes/run.sh`: P0, P1, P2, P8, P10 and P12 against their references on all three targets, the five compile-time facts, P10's two extra builds, P12's name check, and P9's 38 benches reporting (§6) |
| Skipped, with their milestone | coverage (M1: no public `shar_` fn yet), `surface_parity.py` and `rust_test_ledger.py` (M1), the example (M7) |

Part 3a's first full run failed one step, the per-file lint: a comment line of `p2_rem_euclid.cyr` over 120 characters.
That is the kind of thing the gate is for. It was fixed, and the run repeated clean. Part 3b's first run failed the
probe step on a bug in the check itself: it counted P9's benches by their `ns avg` lines, and the three skeletons
report in µs. The count now takes any unit.

## 8. M1a part 1: errors and the parity bookkeeping (2026-12-02)

**`src/error.cyr`** (ADR 002 row 3, amended): the `SHAR_ERR_*` codes in `ShariraError`'s variant order, then the four
Cyrius-only codes (`ALREADY_INITIALIZED` is new, for `logging::InitError` at part 2). `ShariraError` itself is a
public value in 1.2.0 (Display, Debug, Clone, PartialEq, Eq), so it ports as jantu's `JntError` does: the record
`SharError`, a code and a text borrowed from the caller, with `shar_error_new`, `_eq`, `_display` and `_debug`, writing
into caller buffers and never growing them.

**Rust's `{:?}` of a str is rustc's own escape set**, not a rule. jantu's port rebuilds it from the general category
and Grapheme_Extend. mastishk measured that rule against pravash's recording of rustc 1.99.1 (all 1,112,064
non-surrogate code points) and found it wrong on six:
- rustc escapes the four Hangul fillers U+115F, U+1160, U+3164 and U+FFA0 (Lo, printable by category);
- rustc writes U+FF9E and U+FF9F as they are (Lm, Grapheme_Extend in Unicode 17.0.0).

So sharira vendors that recording as mastishk does: `src/str_debug_data.cyr`, 910 ranges, from pravash's tag 2.0.1
(`e3f614c`) by `scripts/vendor_str_debug.py` (`--check` in the gates and CI, "unverified" without `../pravash`). Its
ranges are identical to mastishk's copy. No Rust runs: the table is data at a tag. This needs no Unicode leaf and no
upstream request (mastishk dropped its Grapheme_Extend draft for the same reason). Printable ASCII skips the lookup,
as core's fast path does, and a test checks that the table escapes none of it.

**Rows** (`tests/golden/error.tsv`, class A, 1,004):

| Function | Rows | What |
|---|---|---|
| `error::ShariraError::message` | 6 | each variant's message, read from its `#[error]` text |
| `error::ShariraError::display` | 276 | thiserror's text, every variant over 46 texts |
| `error::ShariraError::debug` / `debug_alt` | 276 / 276 | the derived `{:?}` and `{:#?}` |
| `error::str::debug` | 170 | every branch of `impl Debug for str`, the six code points, ill-formed UTF-8, 120 seeded strings |

The 46 texts are the Rust test's `femur`, the kinds of message the library builds, and one per escaping branch. All
1,004 pass on the first run; the corpus is now 19,149 rows.

**`tests/error.tcyr`** (73 assertions): `error_display` as written (`# rust src/error.rs: error_display`), the codes'
values, names and messages, the record's equality, the exact texts, the writers' contract on a buffer too small, and
the escape set's two directions (U+3164 escaped, U+FF9E written).

**The bookkeeping**, which the gates skipped until M1:
- `scripts/surface_parity.py` (jantu's, with sharira's modules, milestones and names). error's 11 public items all
  have their Cyrius names, and logging's 3 are listed as due at part 2. Its source cut is at `#[cfg(test)] mod tests`:
  ik.rs has a `#[cfg(test)] use` at line 11, above its items, which cutting at the first `#[cfg(test)]` would drop.
  The same mistake had cut ik.rs out of part 3c's call counts; the cyrius sections filed then were corrected
  (`max` 8 and `clamp` 13 on f32, `is_finite` 15; 32 functions return `f32`, 21 of them public).
- `scripts/rust_test_ledger.py` (jantu's) writes `docs/development/rust-test-ledger.md`: 244 Rust tests (236 unit, 6
  integration, 2 doc), 1 ported, logging's 2 at part 2. Two changes from jantu's: a ` ```text ` fence is no doc test
  (rustdoc doesn't run it; 1.2.0 has 5), and integration.rs's crate-root imports (`use sharira::{BodyPlan, …}`) map to
  their modules through lib.rs's `pub use` lines.
- `cyrius coverage --exec --min 80` now runs: 7 of 7 public functions executed.
- **The first struct** (`SharError`) brings `layout.py`'s output: `src/layout_data.cyr` (`_shar_error_at`, in `[lib]`)
  and `tests/layout.tcyr` (its size, every field's offset written through the field and read at the offset, and the
  record address), in every gate run. The generated test's `main` now carries a doc comment, which `cyrius audit`
  requires of every function in `tests/`.

**The gates:** every step exits 0 in 191 s, with one parity summary line on ELF, ELF `--bounds`, PE and aarch64
(19,149 rows). The first run failed three steps, each fixed: `layout.py --check` (the first struct's helpers were not
yet generated), a comment line of `error.cyr` over 120 characters, and `cyrius audit` (the generated layout test's
undocumented `main`).

## 9. M1a part 2: logging (2026-12-02)

**`src/logging.cyr`** (D12, ADR 002 row 14): mastishk's module (rasayan 2.0.1's before it) with sharira's names,
jantu's `init` / `try_init` pair and 1.2.0's `warn` default.
- **`SHARIRA_LOG`.** sharira emits events under its own targets, so a `sharira=<level>` item sets its level, as in
  mastishk. jantu emits none, so there that item reaches no event. The grammar takes a comma-separated list of level
  words and `sharira` / `sharira=` / `sharira=<word>` items: the last `sharira` item wins over the last word, and no
  item at all gives OFF. Anything else is refused with one warning, and `warn` applies.
- **One subscriber.** `shar_log_try_init` returns `Err(SHAR_ERR_ALREADY_INITIALIZED)` after the first install, and
  `shar_log_init` ignores that.
- **Events.** The level gates (`_shar_trace_on`, `_debug_on`, `_warn_on`, each a single `#inline` return) and the
  builders: an event's text built in a stack buffer, never grown, `<target>: <message> <key>=<value> …`, with integer,
  bool and text fields. Float fields (`activation`, `dist_to_goal`) need `fmtf`'s Display text and join at part 3.
  The 11 events themselves land with their modules. The 5 `#[instrument]` spans are not carried: sakshi's span calls
  never test the level.
- **The failure site.** `_shar_fail_text(code, text, len)` emits the error's Display text (`bone not found: femur`)
  as one DEBUG event when DEBUG is on, and returns the code, so the detail of 1.2.0's String costs nothing unless
  asked for (D7).

**Rows** (`tests/golden/logging.tsv`, class A, 140): `logging::init` with the variable unset (`warn`) and over 139
forms, all ok. The forms are rasayan's, in rasayan's row order, taken from mastishk's list with the crate, its prefixes
and its modules renamed. 80 of them the port refuses. `gen.py` also checks the spec's events: 11 (10 `trace!`,
1 `warn!`) in 5 modules (bioenergetics, fatigue, ik, muscle, skeleton).

**Against Rust's own filter** (`scripts/oracle/logging_xcheck.py`, mastishk's, in the gates and CI). rasayan 2.0.1
committed, for the same 140 forms under its own crate name, the level Rust's filter gave every rasayan target; its
generator compiled the same `EnvFilter` statement. No Rust runs here.

| Form | Count |
|---|---|
| read by the grammar, and giving exactly Rust's level | 59 |
| unset or refused, where Rust falls back to its default too | 28 |
| refused, where Rust reads directives the port doesn't carry (ADR 002 row 14) | 53 |
| not the same form under both names, or a read form whose level differs | 0 |

Two kinds of divergence fall in the 53:
- a misspelled level (`deb`, `warning`, ` debug`) is a target to Rust, so the crate goes silent (OFF), where the port
  warns and applies `warn`;
- a prefix of the crate's name (`sharir=debug`, `s=trace`) matches its targets in Rust.

**`tests/logging.tcyr`** (94 assertions): `try_init`'s doc example and `repeated_init_does_not_panic` as written, every
read form by name and every refused one, the level each install gives `lib/log.cyr` and sakshi, the refusal's single
warning (through sakshi's emit hook), the gates at each level, two events' exact text and level, and the failure-site
event at DEBUG and its silence at WARN.

**Fuzz** (`tests/sharira.fcyr`, `cyrius fuzz --poison --bounds`): 50,000 seeded inputs, a quarter random bytes and the
rest mutated seeds, run through `shar_log_parse` / `shar_log_level_of` and every text writer (a str's `{:?}` and
Display, ShariraError's Display and Debug). Each writer goes into a buffer of random capacity with guard bytes past it.
All pass in 0.34 s: 7,372 inputs read as `SHARIRA_LOG` values, and 4,764 Debug texts cut at their buffer with nothing
written past it.

**A corpus gap closed.** `rustsrc.library_part` cut each Rust file at its first `#[cfg(test)]`, the bug part 1 fixed
in the surface script. Here it hid ik.rs's library code from the generators. Fixed, it adds:
- the `clamp(-1.0, 1.0)` bound pair of ik.rs's law of cosines and `rotation_between`, 24 rows per tier that M0's
  corpus lacked (math is now 18,172 rows, A 6,125);
- 18 float literals for D9's check (406 in all, none double-rounding).

The corpus is now 19,337 rows. The cyrius section that quoted 388 literals was corrected.

**The gates:** every step exits 0 on the first run, in 152 s: one parity summary line on ELF, ELF `--bounds`, PE and
aarch64 (19,337 rows); coverage 11 of 11 public functions; surface parity complete for error and logging; the Rust-test
ledger at M1a's 3 of 3.

## 10. M1a part 3a: float text and the JSON writers (2026-12-02)

**`src/fmtf.cyr`** (ledger L12): selah 1.0.1's shortest-digit printer (tag `1.0.1`, `7ed1908`). It is impetus's Burger
& Dybvig printer, generalised over the format as pravash's is. `scripts/vendor_fmtf.py` copies it from the tag as
jantu does, renaming `_sl_` to `_shar_` (`--check` in the gates and CI, "unverified" without `../selah`). It writes
three forms at both precisions:
- Rust's Display: always positional, no `.0`;
- serde_json's form: positional for decimal exponents −5 … 15 at f64 and −6 … 12 at f32, with `.0` on an integer,
  else `d.ddde±x`, and `null` for NaN and ±∞;
- an f32's Debug.

**`src/json.cyr`, the writing half:** jantu's writers with sharira's names. Each writes into a builder on the caller's
buffer, never grows it, and returns the whole text's length:
- the number pair `_shar_jw_num` (f32) / `_shar64_jw_num` (f64), so `gen_f64.py`'s rename carries a codec across;
- Strings, every byte read as `from_utf8_lossy` reads it;
- u64, bool, and the array, struct-field and unit-variant helpers.

The readers join at part 3b.

**Rows** (`tests/golden/json.tsv`, class A, 25,514, all ok):

| Function | Rows | What |
|---|---|---|
| `json::f32::to_json` | 10,294 | the spec's 406 literals, specials and NaN payloads, every binade's first value and the binary32 nearest every power of ten with their neighbours, integers about 2²⁴, 3,000 draws in [0, 1) and 5,000 random patterns; both signs |
| `json::f64::to_json` | 15,130 | the same at binary64, every binade's first value, binary32 values widened, integers about 2⁵³ |
| `json::String::to_json` | 79 | every escape (`"`, `\`, the C0 controls), DEL and U+2028 raw, the text branches, ill-formed UTF-8 |
| `json::u64::to_json` / `bool` | 9 / 2 | 0 … 2⁶⁴ − 1; `true` / `false` |

The model is `rustsrc.json_float` (jantu's): exact shortest digits, zmij's ties to even, serde_json's layout. Each
candidate's round trip is read back through `rustsrc.decimal_to`. Probe P7 (part 3b) checks the model against the
Rust text selah recorded.

**A reference bug, found by these rows.** Four rows failed on the first run, all subnormal powers of two (2⁻¹²⁹ at
binary32, 2⁻¹⁰²³ at binary64). There `fmtf` wrote `1.1125369292536007e-308`, and the model wanted the shorter
`1.112536929253601e-308`. That shorter text doesn't read back to 2⁻¹⁰²³, so `fmtf` was right. The cause was in
`decimal_to`: it passed `mpfr_set_str`'s return value to `mpfr_subnormalize` as the ternary value, but
`mpfr_set_str` returns only success or failure. So a subnormal text was rounded twice. It now calls `mpfr_strtofr`,
which returns the ternary value, as jantu's does. 20,000 random small and subnormal texts then read exactly as Python's
correctly rounded `float()` reads them. M0's literals and constants are all normal: every earlier digest is unchanged.

**The float event fields** (`src/logging.cyr`):
- `_shar_ev_f` writes an f64 field in Display form;
- `_shar_ev_f32` writes an f32 field as tracing records it, its f64 widening (`activation=0.10000000149011612`).

`tests/logging.tcyr` pins both.

**The gates:** every step exits 0 in 185 s, with one parity summary line on ELF, ELF `--bounds`, PE and aarch64 (44,851
rows). The first run failed `cyrius fmt --check` on one continuation line of `tests/logging.tcyr`, which `cyrius fmt`
rewrote. sharira's section in the cyrius printer issue (ledger L12) was filed after this run, with its three-target
result.

## 11. M1a part 3b: the JSON readers (2026-12-02)

**`src/json.cyr`, the reading half** (D6, ADR 004): jantu's readers, with sharira's names. jantu's came from
pramana 2.0.1's pre-pass and document, mastishk's and rasayan's readers, and pravash's f32 reader. A codec reads a
document as serde's derive reads it from serde_json:
1. **The pre-pass** (`_shar_json_lift`) rewrites the text so that bayan's tree reads every number as serde_json does.
2. **The document** is parsed by bayan into an arena: first inside the caller's stack storage, then, for a larger tree,
   a freelist block that grows. Everything is released at close, and the global heap never moves.
3. **The readers:**
   - an f32 or f64 is the value nearest its decimal text, a number past binary64 refused, an f32 past binary32 ±∞;
   - unsigned integers in range, bools, and UTF-8 Strings;
   - fixed arrays, structs by field name or as a sequence, and unit and newtype variants.

Four gaps get ledger rows, each pointing at its open upstream issue. sharira uses jantu's code for them unchanged, so
it files no sections of its own:
- **L13:** bayan's integer, `-0`, control-byte and range gaps, which the pre-pass works around;
- **L14:** the stdlib's f64 parse drops exponent digits past six;
- **L15:** no decimal → binary32 parse, and bayan keeps no number's source text;
- **L16:** `vec_push_a` aborts.

**Rows** (`tests/golden/json.tsv`, class A, now 42,571; all ok on the first run):

| Function | Rows | What |
|---|---|---|
| `json::f32::from_json` | 9,235 | every layout of the written values' text, and texts on and beside binary32 midpoints of every kind (on, just above, just below, past 800 digits), each signed; malformed numbers, range edges, integers |
| `json::f64::from_json` | 7,509 | the same at binary64 |
| `json::u32::from_json` / `u64` | 98 / 98 | integers, floats (refused), range edges, malformed |
| `json::bool::from_json` | 12 | the two words, cases and other shapes |
| `json::String::from_json` | 105 | every escape, surrogate pairs and lone halves, raw controls and bytes that are not UTF-8 (refused), BOMs |

The corpus is now 61,908 rows.

**Against serde_json itself** (`scripts/oracle/json_xcheck.py`, jantu's, in the gates and CI). It runs sharira's
models over what three siblings recorded serde_json writing and deciding, when they still ran Rust, and finds 0
differences:
- selah 1.0.1's 12,030 f32 and f64 texts;
- rasayan 2.0.1's 19,922 rows: f64, String, u32, usize and `[f64; 5]` both ways, an all-f64 struct by serde's derive,
  and Rust's Display of 9,262 f64s;
- pravash's 20 unit-variant rows.

Five of rasayan's rows map to bayan's known refusals in members serde skips: a lone surrogate escape, a repeated key,
and nesting too deep.

**Probe P7.** jantu's P7 checked the float model against selah's recorded Rust text, and printed bayan's tree for each
document shape a 1.x reader meets, which informed these readers' design. sharira inherits the readers unchanged. P7's
checks are covered here:
- `json_xcheck.py` covers the model against recorded text, over more records;
- the golden rows cover every reader on every target;
- `tests/json.tcyr` covers the shapes.

**`tests/json.tcyr`** (135 assertions, jantu's with sharira's names; the struct shape is a joint's,
`{joint_type, stiffness, damping}` over `JointType`'s six variants):
- the writers, and the writers on a buffer too small;
- the pre-pass's rewrites;
- the struct and variant readers on every shape 1.x meets;
- the scalar readers;
- a midpoint text found by its place;
- a million-digit mantissa;
- the document's memory: a soak where the global heap does not move.

**Fuzz** (`tests/sharira.fcyr`): each input is also opened as a document and read as every kind. The readers'
verdicts must be exclusive, and a number read as an f32 or f64 must write back to text that reads to the same bits.
50,000 inputs pass under `--poison --bounds` in 0.89 s, with 3,298 numbers read, written and read back.

**The gates:** every step exits 0 in 303 s, with one parity summary line on ELF, ELF `--bounds`, PE and aarch64 (61,908
rows). The corpus is 3.2× part 2's, and wine and qemu replay it in full, so the run is longer. The first run failed
the lint on one comment line of `tests/parity.tcyr`, rewrapped.

## 12. M1a part 4: Debug's primitives (2026-12-02)

**`src/debug.cyr`** (ADR 004 point 5): jantu's primitives (mastishk's before them), with sharira's names. Every
`shar_<type>_debug(sb, p, alt, depth)` writer from M1b on is built from them:
- **the floats:** `_shar_dbg_num` (an f32's `{:?}`, `fmtf`'s form) and `_shar64_dbg_num` (an f64's, through
  `_shar_fmt_f64_debug`, which the vendored printer lacks; ledger L12);
- **the layout:** core::fmt's struct, tuple and list builders, each value writing its own indentation from its depth,
  which gives the same text as Rust's PadAdapter;
- **composites:** float arrays and one-float newtypes, at each precision.

Each helper writes into the caller's buffer, never grows it, and returns the whole length.

**Rows** (`tests/golden/debug.tsv`, class A, 25,482, all ok on the first run):
- `f32::debug` and `f64::debug`: 10,294 and 15,130 values (the JSON rows' sets).
- 58 layout rows, each giving `{:?}` then `{:#?}`, on shapes sharira 1.2.0's types are made of:

| Shape | Rows |
|---|---|
| glam's `Vec3` | 10 |
| glam's `Quat` | 8 |
| the `BoneId` newtype over an integer | 5 |
| `[f32; 3]` | 6 |
| `Vec<f32>` | 5 |
| `Vec<Vec3>` | 4 |
| the f64 tier's `DVec3` | 6 |
| the f64 tier's `Vec<f64>` | 4 |
| `Bone` itself | 10 |

`Bone`'s rows combine a newtype, a String with every escaping branch, an `Option<BoneId>` (`None` and
`Some(BoneId(n))`), two f32s, and a Vec3 and a Quat nested inside. The corpus is now 87,390 rows.

**Against rustc** (`scripts/oracle/debug_xcheck.py`, jantu's, in the gates and CI). It runs the models over pravash's
recordings of rustc's own `{:?}`: 2,565 f32s, 6,871 f64s, and 49 structs in both forms. It also runs them over selah's
Display text of 12,030 floats. 0 differences.

**`tests/debug.tcyr`** (34 assertions, jantu's; its synthetic shape is renamed with names of the same length, so every
length assertion holds as written):
- the f64 form's bounds at the bit patterns either side;
- the empty struct, tuple and list in both forms;
- a value nested three deep;
- every helper on a buffer too small.

The fuzz harness adds the two float Debug writers over random bit patterns and capacities.

**M1a is complete.** The defaults and field offsets it lists are generated with their structs, from M1b.

**The gates:** every step exits 0 in 319 s, with one parity summary line on ELF, ELF `--bounds`, PE and aarch64 (87,390
rows). The first run failed `gen_f64.py --check`: `src/debug.cyr` serves both tiers, as jantu's does, and had to join
the transform's shared set.

## 13. M1b part 1: the vector types and Vec2, Vec3, Vec4 (2026-12-02)

**`src/vecmath.cyr`**, the vector layer (D15, D16, ADR 006), the first f32-tier module:
- six types: `SharVec2`, `SharVec3`, `SharVec4`, `SharQuat` (packed f32 fields) and `SharMat3` / `SharMat4` (three
  `SharVec3` or four `SharVec4` columns, L9);
- glam 0.29.3's scalar Vec2, Vec3 and Vec4 operations 1.2.0 calls, each citing its glam file and line: `new`, `ZERO`,
  `+`, `−`, `-v`, `v · s`, `v · w`, `v / s`, `dot`, `cross`, `length`, `length_recip`, `normalize`, `try_normalize`,
  `normalize_or_zero`, `is_finite`, Vec2's `+ − ·`, `dot` and `length`, Vec4's `+`, `· s`, `is_finite` and `truncate`.

Every value is passed by pointer and every vector result written through an out pointer. Each function reads all its
inputs before it writes, so an out pointer may alias an input. Nothing allocates.

Two of glam's definitions are easy to get wrong, and the suite pins both. `normalize` multiplies by `1 / length` rather
than dividing by the length (they differ for (1, 7, 0) in both tiers). And `Sum` folds from `ZERO`, +0, where `f32`'s
`Sum` starts from −0.0.

**`acos_approx`** is the one glam function defined differently by precision: DirectXMath's polynomial at f32, and
`acos(clamp(x, −1, 1))` at f64. It is a hand-written pair in `src/mathx.cyr` (`_shar_acos_approx`,
`_shar64_acos_approx`). The transform renames one into the other, so `slerp` (part 2) needs no exception in
`gen_f64.py`. ADR 005, ADR 006 and ADR 002 row 10 record this as built. Its eight literals round to the same binary32
directly and through binary64, so they are decimal literals in typed globals.

**The f64 transform on a real module (P11's path).** `gen_f64.py` now has jantu's M1 form:
- a name a shared file defines without an f64 twin stays as it is (`shar_sb_on`, `SharError`);
- each module's suite and bench are transformed into `tests/f64/`, which `cyrius test` and `cyrius bench` search;
- `--build` compiles the f64 tier warning-free, in the gates and CI;
- in comments, file names and source paths keep "f32" (`no-f32-value-type…`, glam's `f32/vec3.rs`).

Two defects showed up while building it, and both were fixed before any gate run:
- the shared-name rule kept `_shar_vec3_at` unrenamed, because `SHARED` still listed `layout_data`. The self-test now
  requires every f32-tier layout helper to be renamed;
- `layout.py` would have given the shared `SharError` an f64 twin that doesn't exist. It now writes three files:
  `src/layout_data.cyr` (the f32 tier's structs), `src/f64/layout_data.cyr` (their twins, which the f64 bundle takes
  instead) and `src/layout_shared_data.cyr` (the shared files' structs, which both bundles take). It also writes a
  layout test per tier: 62 assertions for the f32 tier, 57 for the f64 tier.

**Rows:** 35,238 `vecmath` rows, half per tier (`Vec3::dot` at binary32, `DVec3::dot` at binary64), class A against
`scripts/oracle/glam.py`. All were ok on the first run. Their inputs:
- every special, and zero vectors with every mix of zero signs;
- the unit axes, and components whose squares overflow, underflow to zero or fall in the subnormal range;
- vectors with one NaN or infinite component;
- seeded draws over three magnitude ranges.

182 of the 821 `try_normalize` rows per tier are `None`, and 841 rows per tier pin `acos_approx`. Every operation
that writes a vector runs three times: with a separate out, with out = its first input, and with out = its second. A
row whose three results differ by a byte fails, so aliasing is checked on all 33,556 vector rows. The corpus is 122,628
rows.

**The harness bites.** A mutation that made `normalize` divide by the length fails 326 of 821 rows at 1 ulp.

**`tests/vecmath.tcyr`** (61 assertions, the same text in both tiers, through the transform):
- exact small cases: the 3-4-5 length, the axes' cross products;
- normalize as `· (1 / length)`;
- what `try_normalize` refuses (zero, −zero, squares underflowing or overflowing, NaN), leaving out as it was;
- `normalize_or_zero`'s +0;
- negation and the zero seed's signs;
- the unit-norm invariant, within 2 EPSILON (the suite finds EPSILON by halving, so each tier uses its own);
- aliasing for every operation;
- `acos_approx` within 32 EPSILON of the correctly rounded `acos` over [−1, 1]: the polynomial in one tier, `acos`
  itself in the other.

**Speed** (`tests/vecmath.bcyr`, transformed into `tests/f64/`; the record is `docs/benchmarks-rust-v-cyrius.md`).
The normalizations wrote out the nested calls to `length_recip`, `length` and `dot`, with the same bits:
`normalize` went from 79 to 53 ns, `try_normalize` from 88 to 62 ns and `length` from 48 to 42 ns (f32; the f64 tier
alike). The loop with no call costs 22 ns. *(Corrected at part 2: these figures include the loop and were taken at the
lower of the core's two clock rates; an A/B in one run gives `normalize` 38 → 23 ns a call. §14.)*

**Coverage** runs for the first time, now that `src/` has a public `shar_` function: 100% of functions executed.

**The gates:** every step exits 0 in 564 s. The parity summary is the same line on ELF, ELF `--bounds`, PE and
aarch64 (122,628 rows), and 10 test files pass on each, among them the f64 tier's suite and layout test. `gen_f64.py
--build` compiles the f64 tier in 1.3 s, warning-free.

The run before it failed one step: under wine, `tests/debug.tcyr` exited 0 with its output cut short and no summary.
That is the truncation under load the gates' rules describe, and they caught it. The suite is unchanged since part 4;
run alone it passed three times out of three, and the full rerun was clean.

## 14. M1b part 2: quaternions and matrices (2026-12-02)

**`src/vecmath.cyr`** gains the rest of the operations 1.2.0 calls, each citing its glam file and line:
- `Quat`: `new`, `IDENTITY`, `from_axis_angle`, `from_rotation_x/y/z`, `from_euler` and `to_euler` in
  `EulerRot::XYZ` (glam's general Euler code at XYZ's parameters, transcribed, gimbal-lock branch included),
  `from_mat3` (DirectXMath's four branches), `inverse`, `dot`, `normalize`, `is_finite`, `Quat * Quat`,
  `Quat * Vec3` and `slerp`;
- `Mat3`: `from_cols` and `from_quat`;
- `Mat4`: `from_rotation_translation`, `col`, `Mat4 * Mat4` and `transform_point3`.

`to_euler` writes its three angles into a `SharVec3` (the plan's §8.2 had three scalar out pointers). `Mat4 * Mat4`
reads all 32 entries first, so out may be either operand. `Mat4::col` with an index outside 0–3 returns 0 and leaves
out as it was, where glam panics (ADR 002 row 18); 1.2.0 passes 0–3 only.

**Rust core's constants per tier.** glam's `slerp` compares with `1 − EPSILON`, and `to_euler` with `16 · EPSILON`.
ik.rs takes `consts::PI`, and the spec's tests take `FRAC_PI_2` and `FRAC_PI_4`. Each has a different value in each
tier, so `gen.py` generates them as `SHAR_CORE_*` (binary32) and `SHAR64_CORE_*` (binary64), the nearest value of
core's own decimal text in each precision. The transform's constant rule then turns one into the other, and 8 golden
rows pin them. EPSILON is 2⁻²³ and 2⁻⁵², checked when generated.

**Rows:** 22,664 more `vecmath` rows, half per tier, class A against `glam.py`. All were ok on the first run, with the
out pointer aliasing each input wherever the types allow. `gen.py` refuses to write the module unless:
- at least 100 `to_euler` rows reach glam's gimbal-lock branch (`cy ≤ 16·EPSILON`; y within a few ulps of ±π/2);
- each of `from_mat3`'s four branches has at least 40 rows, its edges included (identity, half turns, the zero matrix);
- at least 150 `slerp` rows take the lerp branch. They come from pairs a tiny angle apart, 10⁻⁵ to 10⁻¹ rad at f32 and
  10⁻⁹ to 10⁻¹ at f64, so each tier's threshold is straddled.

The corpus is 145,300 rows.

**The harness bites.** Reassociating one sum, an algebraically equal rewrite, fails 80 `Quat * Quat` rows when it is
in `x`'s sum, and 133 `Mat4 * Mat4` rows (up to 128 ulp) when it is in the first entry's.

**`tests/vecmath.tcyr`** reaches 92 assertions, the same text in both tiers:
- exact identities: a zero angle is the identity; `from_axis_angle(X, a)` and `from_euler(a, 0, 0)` equal
  `from_rotation_x(a)`; the identity's Euler angles are (−0, +0, −0);
- round trips within 256 EPSILON: Euler angles inside (−π/2, π/2), and `from_mat3 ∘ Mat3::from_quat` up to sign;
- composition: (a·b)v = a(bv), q·q⁻¹ = 1, a quarter turn about Z takes X to Y, a rotation keeps lengths;
- `slerp`'s ends, a unit result, the lerp branch, and the shorter arc bit for bit (`slerp(a, −b, s)` is
  `slerp(a, b, s)`);
- `Mat4`: col(3) = (t, 1); `transform_point3` is rotate then translate; (m·m)p = m(mp); col(4) and col(−1) refused;
- aliasing for every quaternion and matrix operation whose out has an input's type.

**Speed, and a measurement lesson.** The first figures for this part varied by up to 2× between runs. On this machine
the core's clock changes between bursts: the same `Mat4 * Mat4` loop read 118 ns and 250 ns minutes apart, at one
core. That fooled one comparison. Reaching the product's columns through the layout helpers looked faster (301 →
182 ns) but was slower in an A/B (167 against 118 ns), so it was not kept. Since then:
- a speedup is an A/B of both forms in one run, alternating over eight passes;
- a recorded figure is the minimum of three runs.

The part 1 claim survives the A/B: a flattened `normalize` costs 23 ns a call against 38 for the nested calls.

At full clock, with the loop included: `Quat * Quat` 57 ns, `Quat * Vec3` 66, `Mat4 * Mat4` 144 (113 above its floor,
as P9 measured at M0), `transform_point3` 50, `from_euler` 643 (three `sin_cos`), `to_euler` 583 (three `atan2`),
`slerp` 529. The f64 tier is within a few ns, except where its primitives are cheaper: `from_euler` 481,
`from_axis_angle` 175.


**The gates:** every step exits 0 in 289 s. The parity summary is the same line on ELF, ELF `--bounds`, PE and
aarch64 (145,300 rows), with 10 test files on each and no warning line. Coverage is 101 of 101 functions executed.

## 15. M1b part 3a: probe P4, glam.py against the vector layer at volume (2026-12-02)

**What P4 checks.** `scripts/oracle/glam.py` and `src/vecmath.cyr` (with its generated twin) agree bit for bit over 10⁶
seeded inputs for each of 88 operations: 44 per tier, `Vec2::add` through `Mat4::transform_point3`, `glam::f32::
acos_approx` and `glam::f64::acos_approx` among them. The golden rows pin about a thousand chosen inputs per operation;
P4 adds volume.

**How** (`scripts/probes/p4_glam.py` and `p4_glam.cyr`, two implementations of one generator):
- the stream is rasayan's xorshift64*, seeded per operation and per block of 10⁴ inputs, from the FNV-1a of the
  operation's name and the block number. Blocks are independent, so Python runs them on 16 cores;
- a component is:
  - 1 in 16, one of the tier's 18 specials;
  - 7 in 16, uniform in [−2, 2);
  - 4 in 16, uniform in [−100, 100);
  - 4 in 16, a random sign, exponent and mantissa over 2^±80 (f32 tier) or 2^±600 (f64 tier), so squares overflow,
    underflow and go subnormal.

  The uniform draws are exact binary64 arithmetic, rounded once for the f32 tier;
- unit axes and quaternions are drawn components normalized. Matrices are `Mat3::from_quat` or
  `Mat4::from_rotation_translation` of one, three times in four, and raw components otherwise;
- the digest is FNV-1a over each output's bits, every NaN as the default quiet NaN (class A matches any NaN), Rust's
  None as a fixed word. There is one per block, and one over all 100 blocks.

`scripts/probes/p4_glam.expected` (264 lines, committed) holds the Python half's digests: blocks 0 and 1 and the
all-blocks fold, for each operation.

**Result:** all 264 lines identical on x86_64 ELF (53 s), aarch64 under qemu (4 min 50 s) and PE under wine (24 s).
That is 88 × 10⁶ = 8.8·10⁷ evaluations per target, bit for bit with the Python model, and the same on every target.
The Python half takes 4 min 10 s on 16 cores.

**It bites.** Reassociating one sum in `Mat4 * Mat4` changes exactly that operation's two prefix digests, and no other
operation's.

**In every gate:** `scripts/probes/run.sh` runs the 2·10⁴-input prefix of each operation on all three targets against
the expected file's b0 and b1 lines (0.4 s on ELF). The full variant (`-D P4_FULL`) and the sweep below only have to
build there, warning-free.

**`acos_approx` against `acosf`, every binary32 in [−1, 1]** (`scripts/probes/p4_acos.cyr`, 2,130,706,434 arguments,
6 min 40 s on x86_64). This is D15's evidence for keeping glam's polynomial in the f32 tier's `slerp`:

| Distance from the correctly rounded acosf | Arguments | Share |
|---|---|---|
| 0 ulp | 88,574,556 | 4.2% |
| 1 ulp | 1,949,533,095 | 91.5% |
| 2 ulp | 92,365,176 | 4.3% |
| 3 ulp | 233,607 | 0.01% |
| 4 ulp or more | 0 | — |

- The largest distance is 3 ulp (first at −0.000488…, `0xb9fffc00`). The largest absolute error is 2⁻²¹ rad
  (4.8·10⁻⁷), first at −0.4165… (`0xbed51136`).
- The polynomial is within 3 ulp and half a microradian of the true arc cosine everywhere, which is f32 noise for a
  blend angle. D15 stands: the f32 tier keeps glam's definition, and only the f64 tier, where glam itself uses the true
  `acos`, takes the correctly rounded one.
- The `sample` lines (every 4,096th argument, 520,194 of them) are reproduced line for line by
  `scripts/probes/p4_acos.py` from glam.py's polynomial and MPFR's `acosf`.

**Still to come (part 3b):** the SSE2 order's disagreement rate per operation. glam's x86_64 build, which 1.2.0 runs,
uses SSE2 for `Quat`, `Vec4` and `Mat4`. The plan of record counts how often its order changes a result (class F's
model, measured and never gated), so glam's SSE2 paths need transcribing first. *(Done in part 3b, §16.)*

**The gates:** every step exits 0 in 349 s, with the same parity line on all four runs (145,300 rows). The probe step
now includes P4's prefix, identical to its 176 reference lines on ELF, aarch64 and PE, and the two milestone variants
building warning-free.

## 16. M1b part 3b: glam's SSE2 order, class F's model (2026-12-03)

**Why.** sharira 1.2.0 on x86_64 runs glam's SSE2 path for `Quat`, `Vec4` and `Mat4`, and the port follows glam's
scalar path (D15). Class F (1) has to say where 1.2.0's own x86_64 bits differ from the port's, so the SSE2 order is
modelled, and each operation's disagreement rate measured. Measured, never gated.

**The model:** `scripts/oracle/glam_sse2.py`, every SSE2 function 1.2.0's calls reach, transcribed lane by lane from
glam 0.29.3's `src/sse2.rs` and `src/f32/sse2/{vec4,vec3a,quat,mat4}.rs`. An `__m128` is four binary32 lanes, and
the shuffles, masks and bit operations are written as glam writes them. Reading the two paths side by side sorts the
operations sharira calls into three groups:

| Group | Operations |
|---|---|
| The SSE2 order differs | `Quat::dot` and `normalize` (Vec4's: (x·x′ + z·z′) + (y·y′ + w·w′), and `normalize` divides by the length where the scalar path multiplies by its reciprocal); `Quat * Quat` (rtm's `quat_mul`, the 16 products summed as two pairs of pairs); `slerp` (its far branch takes the three sines from glam's `m128_sin`, DirectXMath's 11-degree polynomial, and divides by sin θ) |
| Different code, the same arithmetic | `Quat * Vec3` (`mul_vec3a`: `dot3` and `Vec3A::cross` give each lane the scalar path's expression), `Quat::inverse` (a sign-bit xor), `Mat4 * Mat4` and `transform_point3` (column splats, in the scalar path's order) |
| The same text | `Vec2`, `Vec3`, `Mat3`; the `Quat` constructors, `to_euler`, `from_mat3`; `Mat4::from_rotation_translation`, `col`; Vec4's `+`, `× f32`, `truncate`, `is_finite` |

So 1.2.0's x86_64 `slerp` calls no glibc function: its sines are glam's polynomial. `Quat::lerp`'s SSE2 form (a
sign-mask bias) is never reached, since `slerp` calls `lerp_impl` directly.

The self-checks, in every gate:
- glam's own `m128_sin` test, transcribed: 16,386 angles from −π to π, each within 1e-6 of MPFR's `sinf`;
- `m128_round`'s ties to even and specials;
- hand-derived inputs where the orders give other bits: `(1, 1, −1, 1)·(1, 2⁻²⁴, 1, 2⁻²⁴)` is 2⁻²⁴ left to right and
  2⁻²³ in pairs, and lane x of `mul_quat` likewise;
- `mul_quat`'s lanes equal their closed forms, and the second group equals glam.py's bits, on 2,000 draws each.

**The measurement:** `scripts/probes/p4_sse2.py`. Both paths evaluate the same inputs, 10⁶ per operation and stratum,
and every input whose outputs differ is counted (NaN equals NaN, as in class A), with its largest distance in ulps and
its largest absolute difference. There are two strata:
- **p4**, P4's own inputs (special values, huge and tiny components, raw and unit quaternions, slerp's s over the
  whole range). Each run checks that the scalar side's block digests equal `p4_glam.expected`'s.
- **unit**, what FK, IK and pose blending pass: unit quaternions, components in [−2, 2), rotation-and-translation
  matrices, slerp's s in [0, 1]. Half of slerp's ends lie within 2⁻⁹ rad of its start, near-equal poses that straddle
  its 1 − EPSILON branch test.

| Operation | unit: inputs that differ | largest absolute difference | p4: inputs that differ |
|---|---|---|---|
| `Quat::dot` | 403,555 (40.4%) | 1.19·10⁻⁷ (2⁻²³) | 80,078 (8.0%) |
| `Quat::normalize` | 327,429 (32.7%), at most 2 ulp | 2⁻²³ | 372,928 (37.3%), at most 4 ulp |
| `Quat * Quat` | 765,605 (76.6%) | 2⁻²³ | 171,695 (17.2%); 1 NaN against a number |
| `Quat::slerp` | 698,472 (69.8%) | 2.98·10⁻⁷ (5·2⁻²⁴) | 592,958 (59.3%); 5,506 NaN against a number |
| `Quat * Vec3`, `inverse`, `Mat4 * Mat4`, `transform_point3` | 0 | — | 0 |

- **On unit inputs the paths stay close.** No component is more than 2⁻²³ apart, `slerp`'s 5·2⁻²⁴ apart. The ulp
  maxima are large (up to 196,608 for `dot`) only on components near zero, where a cancellation leaves a tiny value
  whose last bits both orders get differently.
- **`slerp`'s branches** (unit): 28% of the lerp branch's inputs differ (the division in `normalize`), and 78.8% of
  the sine branch's (`m128_sin` is not correctly rounded, and sin θ divides).
- **A discrete flip.** In 26,006 unit inputs (2.6%, all near-equal pairs, about one in twenty of them) the SSE2 and
  scalar dots fall on opposite sides of 1 − EPSILON. There x86_64 1.2.0 interpolates by the other formula, still within
  the 2.98·10⁻⁷ above. In the p4 stratum: 2 flips. This is the first entry of ADR 005's flip list.
- **NaN against a number** happens only in the p4 stratum, on inputs 1.2.0's callers never pass:
  - `slerp` with |s| above 10⁶ or s NaN: θ·s is far outside [−π, π], where `m128_sin`'s range reduction gives a NaN
    (glam documents its error growing there);
  - one `Quat * Quat` whose components are ±f32::MAX: one grouping meets ∞ − ∞ and the other does not.

The full run takes 3 min on 16 cores, and `scripts/probes/p4_sse2.expected` (32 lines) holds it, with each
operation's first two blocks. **In every gate** `p4_sse2.py --check --blocks 2` recomputes the prefix (2·10⁴ inputs
per operation and stratum) against those lines. That checks the model is unchanged and the inputs are still P4's.

**It bites.** With the SSE2 `dot4` summed left to right instead, exactly the six `dot`, `normalize` and `slerp` prefix
lines change (`normalize` then differs by its division alone, at most 1 ulp), and no other operation's.

**The gates:** every step exits 0 in 368 s, with the same parity line on all four runs (145,300 rows); the SSE2
self-checks take 1.8 s and the prefix 6.8 s.

## 17. M1b part 4: the vector types' text, and the `f32v4` product (2026-12-03)

**JSON** (`shar_<type>_to_json(sb, p)` / `shar_<type>_from_json(text, n, out)` for `Vec2`, `Vec3`, `Vec4`, `Quat`,
`Mat3`, `Mat4`, in both tiers). glam's serde (`features/impl_serde.rs`) writes each type with `serialize_tuple_struct`
of its floats in field order, which serde_json writes as a JSON array, matrices column by column. It reads one with
`deserialize_tuple_struct`, whose visitor takes a sequence only: exactly that many numbers. The packed fields are those
floats in that order, so a codec is `_shar_jw_nums` over the struct's memory. The reader is json.cyr's new
`_shar_nums_from_json` pair: it reads every element before it stores any, so a refused document leaves `*out` as it
was.

**Debug** (`shar_<type>_debug(sb, p, alt, depth)`): a `debug_tuple` for the vectors and the quaternion (`Vec3(1.0, 2.0,
3.0)`), and a `debug_struct` of the columns for the matrices (`Mat3 { x_axis: Vec3(…), … }`). glam names its f64 types
apart (`DVec3`, `DQuat`, `DMat4`), and gen_f64.py renames identifiers, not string contents. So the name is a
`src/debug.cyr` helper pair, `_shar_glam_name` / `_shar64_glam_name`, the same mechanism as `acos_approx`'s pair.

**Rows**, class A, both tiers, all ok on the first run:

| Rows | Count | Inputs |
|---|---|---|
| `json::<T>::to_json` | 132 | 11 per type and tier: 1, 2, …; two mixes of specials (NaN and ±∞ write `null`, −0, the smallest subnormal, the largest finite); 8 drawn from the json pools |
| `json::<T>::from_json` | 408 | each finite text written (the round trip), other layouts of the same numbers, integers and exponents, range edges as elements (`1e39` is ∞ in the f32 tier, `1e400` refuses), every length glam's own serde tests refuse (`[]` up to n − 1, n + 1), `{}`, an object of named fields, `null`, a string, a nested array, a trailing comma, trailing text, `NaN` |
| `Debug<T>` | 45 new | the nine glam types M1a had no rows for, 5 each; `Debug<Vec3>`, `Debug<Quat>`, `Debug<DVec3>`, `Debug<Bone>` and `Debug<Vec<Vec3>>` now go through the module's writers instead of the harness's model |

The harness also checks that a refused document leaves `*out` byte for byte as it was. **It bites:** a reader that
copies before it judges fails every f32 refusal row (128), and Mat3's Debug with its y and z columns swapped fails all
five `Debug<Mat3>` rows. The corpus is 145,885 rows. `tests/vecmath.tcyr` gains 57 assertions per tier (149): the
texts, the round trips, glam's own `test_vec3_serde` / `test_quat_serde` refusals with `*out` untouched, `null` for
NaN and ∞ refused on the way back, both Debug layouts, the nested matrix forms, and writers cut by a small buffer.

**The `f32v4` product** (`scripts/probes/p9_f32v4.bcyr`). glam's column-major product sums each lane as the scalar path
does, so packed lanes give the same bits. Four forms over the bench's 1,024 transforms, eight alternating windows of
10⁶ products each, one pinned core:

| Form | Per product |
|---|---|
| A: the scalar transcription (`shar_mat4_mul`) | **105–108 ns** |
| B: per column, four splats, four `f32v_mul` and three `f32v_add` of 4 lanes | 302–306 ns |
| C: B with the adds as `f32v_fmadd` (mulps then addps, two roundings) | 273–276 ns |
| D: all four columns at once, 16-lane `f32v_mul` / `f32v_add` | 714 ns |

- All four agree bit for bit on 1,052,672 products: every pair of the 1,024 transforms, plus 4,096 pairs of raw-bit
  matrices with NaN, infinities and subnormals.
- The packed arithmetic is not the cost; building the operands is. Each splat is four stores, and each builtin reads
  its operands from memory and writes its result back. D, with a quarter of the calls, is slowest of all.
- So the scalar form stays, as pravash's pair-loop finding predicted. The numbers went to the open cyrius issue
  (`2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.md`, sharira's section), with the ask: a broadcast that
  stays in a register, and `f32v4` locals that stay in XMM between builtins.
- In every gate, `run.sh` requires the probe to build warning-free, report all four rows and find the forms identical.
  The timings are recorded here, not compared.

**The gates:** every step exits 0 in 373 s, with the same parity line on all four runs (145,885 rows), P4's prefix
identical on ELF, aarch64 and PE, and execution coverage at 137 of 137 functions. The golden digests were rewritten
after a check that every earlier json and debug row is unchanged: HEAD's generator and this one agree on all 42,571
and 25,482 of them, and the new rows only append.

## 18. M2a part 1a: the skeleton, on the owned storage (2026-12-03)

**The storage** (ADR 007): `src/owned.cyr`, shared by both tiers, gives the record array `SharArray` (freelist-owned,
capacity from 8 doubling, a refused growth leaving it unchanged) and the name arena `SharArena` (freelist chunks of
1,024 bytes, or one name's size, whose bytes never move). `src/skeleton.cyr` builds `SharSkeleton` on them: it owns
its name, its bone records and their names until `shar_skeleton_drop`, and `shar_skeleton_clone` deep-copies.

**The model.** gen.py transcribes skeleton.rs line for line (`sk_get_bone` … `sk_validate`), the vector steps through
glam.py. It runs on the Rust tests' skeletons (their literals read at each tier's width, D9) and 300 seeded ones per
tier, in five modes: well formed, sparse ids, structural faults, bad values, anything. Coverage floors keep every
validation failure, the cycle guard and `get_bone`'s scan exercised.

**Rows**, class A, both tiers, all ok on the first run:

| Rows | f32 tier | f64 tier |
|---|---|---|
| `total_mass`, `roots`, `validate` | 313 each | 313 each |
| `get_bone`, `children`, `chain_to_root`, `bone_direction` | 2,537 each | 2,565 each |
| `find_bone` | 1,837 | 1,854 |

`validate` passes 342 skeletons and refuses 190 as `InvalidSkeleton` and 94 as `BoneNotFound`. Each row builds its
skeleton through the public API (`shar_bone_new`, both setters, `add_bone`), runs one query and drops it, so the
corpus also exercises every drop; a pointer result is checked to be a record of that skeleton. The corpus is 171,862
rows.

**It bites.** Four mutations at once, one per row family, both tiers:

| Mutation | Rows failing (f32 / f64) |
|---|---|
| `total_mass` seeded with +0 | 32 / 24 (`zero-sign`) |
| `get_bone` without its fast path | 8 / 2 (duplicate ids) |
| the cycle guard at `>=` | 130 / 126 |
| `bone_direction` without its parent fallback | 559 / 556 |

**Tests.** `tests/skeleton.tcyr` (86 assertions per tier) ports skeleton.rs's 12 tests and the integration test
`chain_to_root_traversal`. It also covers what the rows can't:

- a name copied out of the caller's buffer;
- 300 bones (five doublings) and a 3,000-byte name;
- a clone outliving its source;
- drop, drop again, rebuild;
- an empty skeleton weighing −0.0;
- buffers smaller than the result;
- saturated ids;
- the exact text of the three events and of all six failures, at their levels.

**Benches** (minimum of three runs, ns per call, f32 / f64; Rust 1.2.0 in brackets): `total_mass` 488 / 493 (45),
`find_bone` 782 / 787 (28), `chain_to_root` 1,497 / 1,514 (372), `children` 460 / 462 (66), `get_bone` 12 / 12 (0),
`validate` 6,249 / 6,338 (513), `bone_direction` 627 / 626 (55).

**Tooling.** layout.py now reads `src/` in `[lib]`'s order, so a struct follows the structs it embeds. Its f64
renaming keeps a shared struct's name (`SharArray` inside `Shar64Skeleton`), as gen_f64.py does.

**What the gates taught.** The generated layout helpers name every module's structs, so every hand-written file that
includes them (the vecmath suite and bench, P4's Cyrius half, the `f32v4` probe) had to take the new modules too; the
rule is now in CLAUDE.md. The parent-cycle guard's WARN event carries sakshi's timestamp, so the harness silences
sakshi around skeleton rows and the suite starts with sharira's level OFF: the gates compare each suite's output
across targets. One run's PE output was cut short by wine with no timeout (17 s; the harness passes whole under wine
alone), the truncation the gates' line counts exist to catch.

**The gates:** every step exits 0 in 392 s, with the same parity line on all four runs (171,862 rows), P4's prefix
identical on ELF, aarch64 and PE, and execution coverage at 173 of 173 functions.

## 19. M2a part 1b: the skeleton's text (2026-12-03)

**JSON**, as serde_json reads and writes 1.2.0's derives (ADR 004):

| Type | Writer | Reader |
|---|---|---|
| `BoneId` (shared) | a bare `u16` | a JSON integer 0 … 65535 (`shar_bone_id_from_json` gives `Ok(id)`) |
| `Bone` | `{"id":…,"name":…,"parent":…,"length":…,"mass":…,"local_position":[…],"local_rotation":[…]}` | the map form (`parent`, an `Option`, may be left out) or the sequence form; the name decoded into the caller's buffer |
| `Skeleton` | `{"name":…,"bones":[…]}` | a new owned skeleton, nothing validated (ADR 004 point 4) |

- json.cyr's `_shar_jr_struct_opt` takes a bit mask of `Option` fields, which serde's derive reads as `None` when the map
  form leaves them out (`_shar_jr_struct` is it with no mask); `_shar_jr_opt_uint` reads an `Option<u…>`.
- A standalone `Bone` read from a document has no owner for its name, so `shar_bone_from_json(text, n, out, buf, cap)`
  decodes it into the caller's buffer (`Err(SHAR_ERR_BUFFER_TOO_SMALL)` past `cap`).
- A `Skeleton` read fills its arena directly, with no `adding bone` event: 1.2.0's deserializer builds the `Vec`
  without `add_bone`. A refused document leaves `out` untouched and keeps nothing.

**Debug**: the derive's struct forms, `BoneId(3)`, `Some(BoneId(0))`, and glam's `Vec3(…)` / `Quat(…)` inside (`DVec3`
/ `DQuat` in the f64 tier); a skeleton's bones are a list nested two levels in. M1a's harness-built `Debug<Bone>` and
`Debug<BoneId>` rows now go through the module's writers.

**Rows**, class A, all ok on the first run (the corpus is 183,678):

| Rows | Count |
|---|---|
| `json::BoneId::to_json` / `from_json` | 6 / 17 |
| `json::Bone::to_json` / `from_json` (f32; f64 `Bone64`) | 353 / 5,005 (333 / 4,716) |
| `json::Skeleton::to_json` / `from_json` (f32; f64 `Skeleton64`) | 73 / 578 (73 / 570) |
| `Debug<Skeleton>`, `Debug<Skeleton64>`, `Debug<Bone64>` | 19, 19, 54 |

The readers' docs include each text written (the round trip), `parent` left out, the fields reversed, an unknown
member, the sequence form, extra whitespace, and the refusals:

- a missing field;
- an id or parent past `u16`, a float id, a negative parent;
- a name that is no string;
- a vector of the wrong length;
- a repeated key;
- a short sequence;
- a skeleton whose bones are no list, or hold an empty object.

All 43,111 earlier json rows and 25,527 debug rows are byte-identical (HEAD's generator against this one).

**It bites.** Four mutations at once fail 746 rows:

- `parent` made required: the bone readers;
- `parent`'s `null` written as `0`: the writers;
- the bones nested one level too shallow: `Debug<Skeleton>`, 35 of 38;
- a bad bone skipped instead of refused: the skeleton readers.

**Tests.** `tests/skeleton.tcyr` reaches 115 assertions per tier. The new ones cover:

- the exact texts;
- the bone and skeleton round trips (written again, byte for byte);
- `parent` left out, and the sequence form;
- a name buffer too small, leaving the bone untouched;
- a refused skeleton leaving `out` untouched;
- no event while reading at TRACE;
- both Debug layouts, nested, and an empty skeleton.

Surface parity: skeleton 28 of 28.

**The PE output loss, narrowed and filed.** The first gate run lost the tail of `tests/parity.tcyr`'s output under wine
again: the test exited 0, and the runner counted it passed. Where the loss happens:

| How it ran | Complete runs |
|---|---|
| the file alone through `cyrius test --win` | 3 of 3 |
| the same harness built as a PE binary and run directly with `wine` | 8 of 8 |
| the full `cyrius test --win` | 1 of 2 |

So the loss is in the runner's handling of many PE tests in a row, not in wine running one program, and not in the
program. It is filed in cyrius (`2026-12-03-test-win-drops-the-tail-of-a-test-output.md`).
`scripts/gates.sh` now reruns the PE step once, and says so, when every test exited 0 but a log lacks its summary; a
second loss fails the gate.

**The gates:** every step exits 0 in 429 s, with the same parity line on all four runs (183,678 rows), P4's prefix
identical on the three targets, and execution coverage at 188 of 188 functions; the PE step needed no rerun.

## 20. M2a part 2a: joints (2026-12-03)

**The port.** `src/joint_shared.cyr` (shared) holds `SharJointType`, Rust's append-only enum, and
`shar_joint_type_degrees_of_freedom`, which returns −1 for a value that is no member. `src/joint.cyr` holds the rest:

- `SharAxisLimit`, `SharJointLimits` (a presence flag beside each `Option<AxisLimit>`, ADR 002 row 6) and `SharJoint`;
- `AxisLimit`'s `new` (`to_radians`), `clamp` and `range_degrees`;
- `JointLimits`' `free`, `hinge`, `clamp_rotation` and `violation`, through glam's XYZ Euler path (D15);
- `Joint`'s presets, `clamp_rotation` and `violation`. A fixed joint gives the identity, and 2·acos(min(|w|, 1)) on
  the correctly rounded `acos`.

`clamp` keeps 1.2.0's never-panicking rule exactly: a NaN bound is open on its side, inverted bounds are swapped, a
NaN angle reads as 0, then Rust's `max` and `min`.

**The presets' data is generated.** gen.py's `module_data` reads joint.rs's text. For each preset constructor it
flattens the `Self { … }` literal, following a nested call by its own parameter names:
`JointLimits::hinge(0.0, 135.0)` gives `LIMITS_MIN_DEG` and `LIMITS_MAX_DEG`, and the shoulder's
`Some(AxisLimit::new(-60.0, 180.0))` gives `LIMITS_X_MIN_DEG` and its pair.

It writes `src/joint_data.cyr`:
- each float as an f32 / f64 pair, which gen_f64.py renames per tier;
- each enum variant as its member's value;
- each name as text and length.

The presets replay the same calls on that data. The rows' preset model reads the same flattening, so a literal changed
in joint.rs changes both sides.

**layout.py** names an array helper `_shar_<type>_item_at` when `_shar_<type>_at` is already a field helper's name:
`SharJoint.limits` takes `_shar_joint_limits_at`, so `SharJointLimits` arrays take `_shar_joint_limits_item_at`. Every
earlier name is unchanged.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 198,319):

| Rows | Per tier | Inputs |
|---|---|---|
| `JointType::degrees_of_freedom` | 9 (shared) | every member, and −1, 6 and 7 |
| `AxisLimit::new`, `JointLimits::hinge` | 104 each | degrees 0, −0, ±45, ±90, 135, ±180, 360, 720, 1e−30, 1e30 |
| `AxisLimit::clamp` / `range_degrees` | 3,000 / 500 | bounds NaN, ±∞, ±0, inverted, equal; angles NaN, at a bound, past one |
| `JointLimits::clamp_rotation` / `violation` | 900 each | rotations from Euler angles inside and past the ranges, near gimbal lock, ±identity, unnormalized, with NaN or ∞ |
| `Joint::clamp_rotation` / `violation` | 900 each | the same, every joint type and a value that is none |
| `Joint::human_knee` / `human_shoulder` | 4 each | ids in range and saturated |

Coverage floors keep NaN bounds, inverted bounds, fixed joints, gimbal lock and positive violations in the draw. Every
`clamp_rotation` row also runs with its out pointer aliasing the rotation.

**It bites.** Four mutations at once fail 4,856 rows in every family they touch:

- inverted bounds not swapped;
- a NaN angle passed through;
- the fixed joint's `abs` dropped;
- z left out of the violation.

**Tests.** `tests/joint.tcyr` (37 assertions per tier) ports joint.rs's 14 tests. It adds:
- a value that is no member;
- the presets' names and saturated ids;
- an absent axis's bounds never read;
- `free` writing zeros;
- out aliasing the rotation.

Surface parity: joint 22 of 34, the 12 text forms listed for part 2b. Rust tests: 30 of 244 ported.

**The gates:** every step exits 0 in 416 s, with the same parity line on all four runs (198,319 rows); the PE step
needed no rerun. The first run failed lint on two generated layout-test lines that the new `_item_at` names pushed past
120 characters, and the audit with it; layout.py now wraps a long generated line's message onto a continuation line.

## 21. M2a part 2b: the joint's text (2026-12-03)

**JSON**, as serde_json reads and writes 1.2.0's derives:

| Type | Writer | Reader |
|---|---|---|
| `JointType` (shared) | `"Hinge"` | `"Hinge"` or `{"Hinge":null}`; names case-sensitive |
| `AxisLimit` | `{"min_rad":…,"max_rad":…}` | map or sequence form; bounds read as written (`clamp` copes with any) |
| `JointLimits` | each axis an `AxisLimit` or `null` | an axis may be `null` or left out (`None`): `{}` is all three `None` |
| `Joint` | `{"name":…,"joint_type":"Hinge","parent_bone":0,"child_bone":1,"limits":{…},"stiffness":…,"damping":…}` | every field required; the name decoded into the caller's buffer, as a lone `Bone`'s |

The writer and Debug of a `Joint` whose `joint_type` is no member return −1 and write nothing (no Rust value has
one), as `JointType`'s own writers do.

**Debug**: the derives' forms. `JointLimits { x: Some(AxisLimit { min_rad: 0.5, max_rad: 2.0 }), y: None, z: None }`,
the limit nested two levels in the alternate form, and the `Joint` around it three.

**Rows**, class A, all ok on the first run (the corpus is 201,303):

| Rows | Count |
|---|---|
| `json::JointType::to_json` / `from_json` | 6 / 24 |
| `json::AxisLimit::…` (f32; f64 `AxisLimit64`) | 60 / 420 (60 / 420) |
| `json::JointLimits::…` (f32; f64) | 61 / 427 (61 / 427) |
| `json::Joint::…` (f32; f64) | 42 / 420 (42 / 420) |
| `Debug<JointType>`, `Debug<AxisLimit>`, `Debug<JointLimits>`, `Debug<Joint>` (and `…64`) | 6, 12, 16, 16 (12, 16, 16) |

Readers take each written text, and the variants serde reads the same way:

- an axis left out, and the sequence forms;
- reordered and unknown members;
- `{"Fixed":null}` for a joint type.

And they refuse:

- a wrong case and an unknown variant;
- a missing field, including a missing `limits`;
- a short sequence;
- a parent past `u16`;
- `null` where a float belongs.

Every earlier json and debug row is byte-identical.

**It bites.** Four mutations at once fail 490 rows:

- the axes required: the limits and joint readers;
- `{}` written for an absent axis: the writers;
- the `Some(AxisLimit …)` nested one level too shallow: `Debug<JointLimits>` and `Debug<Joint>`;
- stiffness and damping swapped: the joint writers.

**Tests.** `tests/joint.tcyr` reaches 64 assertions per tier. The new ones cover:

- the exact texts and round trips (the knee round-trips without a text check, since its 3π/4 bound prints
  differently at each width);
- `{}` read as all `None`;
- an axis missing a bound leaving the target untouched;
- the name buffer too small;
- a joint type that is no member writing nothing;
- the alternate nesting.

Surface parity: joint 34 of 34.

**The gates:** every step exits 0 in 420 s, with the same parity line on all four runs (201,303 rows).

## 22. M2a part 3: poses, and M2a complete (2026-12-03)

**The port.** `src/pose.cyr` holds `SharPose`, an owned array (ADR 007) of `SharPoseSlot`s, each a presence flag and
a quaternion, Rust's `Vec<Option<Quat>>`:

- `rest` (a negative count is no slots);
- `set_joint`, which grows the pose to reach its bone, the id saturated into `u16`, and reads its rotation before
  anything moves, so the rotation may lie in the pose itself;
- `get_joint` (the identity when unset, past the end or negative);
- `clear_joint`, `len`, `is_empty`, `clone` and `drop`;
- `blend` into fresh storage.

`blend` keeps a slot only when `(|x| + |y| + |z|) > 1e-6 || |w − 1| > 1e-6`, the sum left to right as 1.2.0 writes
it. So −identity is kept, and a NaN result fails both tests and is stored as `None`.

**Text.** pose.rs derives `Serialize` on a struct with one named field and no `#[serde(transparent)]`. So serde_json
writes `{"joint_rotations":[null,[x,y,z,w],…]}`, and reads that or the one-element sequence form; a bare array is no
`Pose`. ADR 004 had written "Pose is its `Vec<Option<Quat>>`", and its as-built note now gives the source's shape.
Debug: `Pose { joint_rotations: [None, Some(Quat(…))] }`.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 209,177):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `Pose::rest` | 5 | 5 |
| `Pose::ops` (scripts of `set_joint` / `clear_joint` from a rest pose; ids past the end, saturated, negative) | 250 | 250 |
| `Pose::get_joint` (every slot, one past, 99, −1) | 2,517 | 2,343 |
| `Pose::blend` (t at 0, 1, ½, ±0, past [0, 1], NaN; a quarter antipodal; results either side of 1e-6) | 700 | 700 |
| `json::Pose::to_json` / `from_json` | 60 / 480 | 60 / 480 |
| `Debug<Pose>` | 12 | 12 |

Coverage floors keep kept and dropped slots and antipodal pairs in the draw. Every pose a row builds is dropped.

**It bites.** Four mutations at once fail 1,244 rows:

| Mutation | Rows that fail |
|---|---|
| `blend` keeping only the |x| + |y| + |z| test (−identity lost) | blend |
| `blend` over the shorter pose | blend |
| `get_joint` saturating a negative id to slot 0 | get_joint |
| the writer writing every slot `null` | to_json |

**Tests.** `tests/pose.tcyr` (30 assertions per tier) ports pose.rs's 8 tests. It also covers:

- a saturated id growing the pose to 65,536 slots;
- a rotation read from the pose's own slot;
- a clone outliving its source, and a double drop;
- −identity kept by `blend`;
- the exact JSON and Debug texts;
- a refused document keeping nothing.

**Bench.** `pose_blend_20` takes 10.6 µs in the f32 tier and 12.5 µs in the f64 tier, against Rust's 422 ns. The cost
is twenty `slerp`s, each with three correctly rounded sines (`docs/benchmarks-rust-v-cyrius.md`).

**M2a complete:**
- skeleton, joint and pose ported in both tiers;
- surface parity 28, 34 and 11 of 11 items;
- the 34 module tests and `chain_to_root_traversal` ported, 38 of 244 Rust tests in all;
- all eight bench twins;
- ADR 007's owned storage in place for every later owner.

**The gates:** every step exits 0 in 411 s, with the same parity line on all four runs (209,177 rows); coverage 258
of 258. The PE step lost its output's tail once and passed on the rerun.

## 23. M2b part 1: body plans and allometric parameters (2026-12-03)

**The port.** Two modules, three files:

- `src/preset.cyr`, all of preset.rs. `BodyPlan` has no float, so the module is shared by both tiers (gen_f64.py's
  `SHARED`): its eight append-only members, `limb_count`, `can_fly`, `can_swim` and `typical_joint_count`, and its
  text (`"Avian"` or `{"Avian":null}`, Debug `Avian`). A value that is no member gives −1 or false, and its writers
  return −1, writing nothing. preset.rs has no bone tables, despite the plan's M2b row: allometric_skeleton builds
  its bones in code (part 2).
- `src/allometry.cyr`, allometry.rs's `AllometricParams`: the mammalian and avian presets, `Default` (the mammalian
  one), the eight predictors, `walking_speed`, and the text. `scale_skeleton` and `allometric_skeleton` are part 2.
- `src/allometry_data.cyr`, generated: the presets' 32 literals and the 16 field names.

**The first f64 island.** 1.2.0 declares `AllometricParams`' fields and its predictors f64, so the f32 tier keeps them
f64 (ADR 005 decision 1). The island calls the f64 tier's own names (`_shar64_cr_pow`, `_shar64_is_finite`, the
`SHAR64_*` data), which the transform never renames, so `src/f64/allometry.cyr` differs from its source only in the
`shar64_` / `Shar64` renaming: both tiers compute the same binary64 values, and the f64 tier's rows
(`AllometricParams64::…`) give the same outputs as the f32 tier's. Two generator changes support it:

- `gen.py`'s preset data gives a float in a field Rust declares `f64` only its `SHAR64_…` constant, the nearest
  binary64 of the literal, which both tiers read under that name;
- a field-name list too long for one source line (lint's 120 columns; Cyrius joins no adjacent string literals and
  has no line splice) is a generated `u8[N]` array in the data file, as rasayan's `name_blob` writes it
  (`MODULE_FIELDS`). `src/json.cyr`'s and `src/debug.cyr`'s f64 struct helpers take it as is.

**The predictors.** `scale` gives 0 for a mass that is not positive and finite, and otherwise `coeff × mass^exp`:
`_shar64_cr_pow` (correctly rounded) and then the product, each rounded once, the order of Rust's text. The model
(`al_scale`) is MPFR's pow at 53 bits and a binary64 product, and reads from allometry.rs both each predictor's two
fields and `Default`'s choice of preset, so a predictor that read the wrong field would fail its rows.

**Rows**, class A, all ok on the first run (the corpus is 215,087):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `BodyPlan::limb_count` / `can_fly` / `can_swim` / `typical_joint_count` (shared; −1 … 9) | 11 each | — |
| `AllometricParams::mammalian` / `avian` / `default` | 1 each | 1 each |
| each of the eight predictors: both presets' pairs over 50 masses, and 3 drawn and 10 edge pairs over 17 | 321 each | 321 each |
| `walking_speed` (two presets, two draws, 50 masses) | 200 | 200 |
| `json::BodyPlan::to_json` / `from_json` (shared) | 8 / 28 | — |
| `json::AllometricParams::to_json` / `from_json` | 12 / 120 | 12 / 120 |
| `Debug<BodyPlan>` (shared), `Debug<AllometricParams>` | 8, 8 | 8 |

The masses are the Rust tests' and the bench's, five f32 masses widened (bhava hands the bridge's Kleiber law an f32,
M6), 20 drawn over 10⁻³ … 10⁴ kg, and the edges ±0, −1, −5, ±NaN, ±∞, the least subnormal and normal, the largest
finite, 10³⁰⁰ and 10⁻³⁰⁰. The edge pairs take a zero, negative, NaN or infinite coefficient and a zero, NaN, ±1000
or ±∞ exponent. A predictor row sets only its own two fields and leaves the other fourteen NaN.

**It bites.** Seven mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| a centipede's limb count 3 | 1 |
| `can_swim` without the serpentine | 1 |
| `scale`'s guard `mass <= 0` as `< 0` (a zero mass reaches pow) | 32 |
| `heart_rate` reading the metabolic exponent | 494 |
| `walking_speed` squaring the stride length | 336 |
| `Default` returning the avian preset | 2 |
| the avian preset taking the mammalian bone-mass exponent | 2 |

**Tests.** `tests/preset.tcyr` (28 assertions; shared, so it has no f64 twin) ports preset.rs's 6 tests and covers a
value that is no member and the text's refusals. `tests/allometry.tcyr` (33 per tier) ports allometry.rs's 8
parameter tests. It also covers `Default`, each predictor reading only its own fields, every invalid mass giving 0
(never NaN), the exact JSON and Debug texts, and a refused document leaving its target untouched. The other six
allometry tests need part 2's skeletons; both ledgers list them under part 2.

**Bench.** `allometry_predict_8`, Cyrius only (1.2.0 has no predictor bench): the eight predictors of the mammalian
preset at 70 kg take 1.20 µs in either tier, about 150 ns a correctly rounded pow.

**The gates:** every step exits 0 in 430 s, with the same parity line on all four runs (215,087 rows); coverage 295
of 295.

## 24. M2b part 2: scaled and allometric skeletons, and Rust's `{:.N}` (2026-12-03)

**The port.** `src/allometry.cyr` gains the two builders, both tiers:

- `shar_scale_skeleton(out, s, factor)`: each bone in order, its length × factor, its mass × factor³ (`factor *
  factor * factor`, left to right), its position × factor (glam's `Vec3 * f32`), the rest kept; named
  `{name}_scaled_{factor:.2}x`.
- `shar_allometric_skeleton(out, mass_kg, plan, params)`: 1.2.0's text line by line, every literal its own at the
  tier's width, the masses and lengths crossing from the f64 island with `_shar_narrow` (Rust's `as f32`), the spine
  count through `_shar_to_u16` (Rust's saturating `as u16`), the limb offset's `mass_f.powf(0.33)` correctly rounded
  (`_shar_cr_powf`, `_shar64_cr_pow` in the f64 tier). Named `{plan:?}_{mass:.1}kg`. A plan that is no member is
  refused with `Err(SHAR_ERR_INVALID_SKELETON)`, out untouched (ADR 002 row 15).

Both add each bone through `shar_skeleton_add_bone`, so each logs `adding bone` as 1.2.0's add_bone does, build into
fresh storage, and on a refused growth drop what they built and leave out as it was. `src/skeleton.cyr`'s
`_shar_skeleton_new_cat` joins a name's four pieces through a freelist block freed before it returns.

**Rust's `{:.N}`.** Both names need Rust's fixed-precision text, which is exact: the float's value rounded to N
decimals, half to even, a `-` before every negative value (−0 and a value that rounds to zero included), `NaN`,
`inf`, `-inf`, and no point at 0 decimals. The stdlib's `fmt_float_buf` differs at the edges, measured: `2.0` for
`{:.0}` of 2.5, `-nan`, an exponent form from 1e20 (`3.40e+38` for the largest f32 at 2 decimals, a factor 1.2.0
prints), and zeros past 18 decimals. `src/logging.cyr`'s `_shar_text_fixed` / `_shar64_text_fixed` (ledger L17,
filed upstream) compute N = m × 2^e × 10^prec rounded to an integer on src/fmtf.cyr's bignum, plus a shift, an
increment and a division by 10⁹, then write its digits. The model is Python's `f` format, also exact and half to even.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 218,347):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `f32::fixed` / `f64::fixed` (specials, exact ties such as 0.125, 2.5 and 8388607.5 and their neighbours, 120 drawn; at 0, 1, 2, 3, 9, 30 decimals) | 1,074 | 1,074 |
| `allometry::scale_skeleton` (the Rust tests' 13 skeletons × 18 factors: ties, ±0, NaN, ±∞, the largest finite, a subnormal; 20 drawn skeletons × 4) | 314 | 314 |
| `allometry::allometric_skeleton` (8 plans × 23 masses under the mammalian preset, 4 under the avian, 2 under a negative length coefficient, 1 with lengths past binary32; 2 non-members) | 242 | 242 |

A skeleton row gives the whole skeleton: its name and every bone's id, name, parent, length, mass, position and
rotation. The masses include NaN, ±∞, ±0, −5, the least subnormal, 10³⁰⁰ and 3.5 × 10³⁸ (both past binary32: the
f32 tier's `as f32` gives ∞ lengths, as 1.2.0's does), 0.05 and 0.25 (their `{:.1}` near a tie).

**It bites.** Seven mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| the fixed printer rounding every tie up | 75 |
| the fixed printer dropping the sign of −0 | 46 |
| scale_skeleton scaling mass by factor² | 390 |
| allometric_skeleton with one more spine bone | 480 |
| the front limbs attached at a third of the spine, not half | 360 |
| the mass not floored at 0 | 32 |
| the limb offset without its `powf(0.33)` | 234 |

**Tests.** `tests/allometry.tcyr` (71 assertions per tier) now ports all 14 of allometry.rs's tests. It also covers the
names, a NaN and a −0 factor's text, a scaled skeleton outliving its source, a non-member plan refused with out
untouched, −0 kg floored to +0, and the printer's ties, signs and padding.

**Bench.** `allometric_skeleton_biped_70kg` takes 8.3 µs in the f32 tier and 10.6 µs in the f64 tier, against Rust's
804 ns (minimum of three). The name's printing takes 220 ns and the three pows 470 ns. Fifteen `add_bone`s take
5.4 µs, about 360 ns a bone, of which 244 ns is the two 68-byte record copies through the stdlib's byte-at-a-time
`memcpy` (30 ns as words). The f64 tier's 104-byte records explain its extra 2.3 µs. sharira's numbers went into
cyrius's open `memcpy` issue; no stand-in is carried.

**The hex-literal check.** `scripts/gen_f64.py` refused `0x` anywhere in a tier file's code, so a test's expected
name `"test_scaled_0.50x"` read as a hex literal. The check now needs a word boundary before the `0`, as every real
hex literal has; `--self-test` and every generated file are unchanged.

**The gates:** every step exits 0 in 467 s, with the same parity line on all four runs (218,347 rows); coverage 299
of 299.

## 25. M2b part 3: morphology, and M2b complete (2026-12-03)

**The port.** `src/morphology.cyr` holds morphology.rs in both tiers:

- `SharBoneScale` (a BoneId and three scales) with `uniform` (mass scale³, left to right) and `identity`, the id
  saturated into a BoneId;
- `SharMorphology`, an owner (ADR 007): its name in its own arena, its bone scales in an owned array, the two
  factors. Every constructor returns a Result, since the name is stored, and `shar_morphology_drop` releases it;
- the six presets (identity, average, heavy, lean, tall, compact), `with_bone_scale` (in place, the id saturated, a
  scale read from the morphology itself copied first), `clone`, `random`, the bone-scale accessors, and
  `apply_morphology`;
- their JSON both ways and Debug.

`src/morphology_shared.cyr` holds the field names and random's integer hash: `seed × 6364136223846793005 +
1442695040888963407`, wrapping, then `((x >> 33) ^ x) as u32`, Cyrius's `>>` being Rust's u64 shift (probe P1). The
float steps are per tier: `u32::MAX as f32` is 2³², `as f64` 2³² − 1, so `_shar_of_int(4294967295)` gives each tier's
own divisor. `height.powi(3)` is `_shar_powi`, compiler-rt's order. A bone's length scale is its first override's
`length_scale × height_factor` (the first wins when two name it), and its position scales by its parent's length
scale, 1 for a root (1.2.0's approximation). The width scale is carried and never applied, as in 1.2.0.

**Generated presets.** `src/morphology_data.cyr` holds the presets' names and factors and BoneScale::identity's ones.
`tall` writes its mass factor as `1.15 * 1.15 * 1.15`, which `gen.py` now evaluates at each width with
`rustsrc.eval_const` (every literal and product rounded there: 1.520875 in binary32, 1.5208749999999995 in binary64).
`gen.py` also skips `Vec::new()` fields, and `rustsrc.struct_fields` reads a shorthand field (`Self { bone_id, … }`).

**Rows**, class A, both tiers, all ok on the first run (the corpus is 221,974):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `BoneScale::identity` / `uniform` (ids 0, 2, 65535, 65536, −1, 70000; scales with ±0, NaN, ±∞, the extremes) | 6 / 84 | 6 / 84 |
| `Morphology::identity` … `compact` | 1 each | 1 each |
| `Morphology::random` (39 seeds: 0, 1, 42, 99, 7, the u64 edges 2⁶³ − 1, 2⁶³, 2⁶⁴ − 2, 2⁶⁴ − 1, 30 drawn; 11 variances inside, at and past [0, 0.5], ±0, NaN, ±∞) | 429 | 429 |
| `Morphology::apply` (the Rust tests' 13 skeletons × 39 morphologies: the presets, two random, 30 drawn with repeated overrides, the per-bone test's; 20 drawn skeletons × 4) | 587 | 587 |
| `json::BoneScale::to_json` / `from_json` | 40 / 280 | 40 / 280 |
| `json::Morphology::to_json` / `from_json` | 40 / 320 | 40 / 320 |
| `Debug<BoneScale>`, `Debug<Morphology>` | 9, 12 | 10, 12 |

**It bites.** Seven mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| the hash's `>>` as `>>>` (the arithmetic shift) | 310 |
| `h` dividing by 2³² in both tiers (fails only the f64 tier's rows) | 195 |
| random's mass from `h(seed)`, not `h(seed + 1)` | 390 |
| the length scale skipping the first override | 288 |
| a bone's position scaled by its own length scale, not its parent's | 534 |
| `uniform`'s mass scale squared, not cubed | 90 |
| random's variance with no floor at 0 | 234 |

**Tests.** `tests/morphology.tcyr` (48 assertions per tier) ports morphology.rs's 11 tests. It also covers the first
of two overrides winning, a child placed by its parent's length scale, `with_bone_scale` saturating an id and copying
a scale from inside the morphology, a u64 seed printed unsigned, a NaN variance passing through, `tall`'s factor at
the tier's width, a clone outliving its source, a double drop, the exact texts, and a refused document keeping
nothing.

**Bench.** `apply_morphology_20` takes 11.0 µs in the f32 tier and 14.9 µs in the f64 tier, against Rust's 764 ns
(minimum of three). It is the same cost as `allometric_skeleton`'s (§24): twenty `add_bone`s through the stdlib's
byte-at-a-time `memcpy`.

**M2b complete:**
- preset, allometry and morphology ported, the first f64 island among them;
- surface parity 16, 18 and 19 of 19 items;
- all 31 of M2b's Rust tests, 69 of 244 in all;
- both bench twins;
- Rust's exact `{:.N}` in `src/logging.cyr` (L17, filed upstream).

**The gates:** every step exits 0 in 527 s, with the same parity line on all four runs (221,974 rows); coverage 341
of 341.

## 26. M2c part 1: forward kinematics (2026-12-03)

**The port.** `src/kinematics.cyr` holds kinematics.rs in both tiers:

- `SharWorldTransforms`, Rust's two private fields as owned arrays (ADR 007): `matrices`, one `SharMat4` a bone in
  storage order, and `index`, a direct table from a bone id to its matrix's slot or `SHAR_KINEMATICS_NO_SLOT`
  (2³² − 1, generated), one word an entry. It is caller-owned and reused (D8): `init` once, compute into it as
  often as needed, `drop` at the end; `clone` copies it.
- `shar_forward_kinematics(wt, skeleton, pose, root_position, root_rotation)`, 1.2.0's loop transcribed: the root
  matrix from `from_rotation_translation`; per bone, its parent's world matrix when the parent's id has a slot
  already (else the root's), times `from_rotation_translation(local_rotation * pose rotation, local_position)`, in
  glam's scalar order. The index starts as `bones.len()` slots of NO_SLOT and grows as an id passes its end, exactly as
  Rust's `vec!` and `resize`, so a reused set ends byte for byte as a fresh one would, and Debug shows the same index.
  Both arrays are reserved before anything is written, so a refused growth leaves the transforms as they were. After
  the first call for a skeleton, FK allocates nothing.
- `position`, `rotation` (the normalized columns through `Mat3::from_cols` and `from_mat3`), `matrix`, `len`,
  `is_empty`; an id outside the index, below 0 or at NO_SLOT has none (`0`, out untouched), as the skeleton's lookups
  treat an id no bone has.
- `shar_world_center_of_mass(out, skeleton, wt)`: both sums from +0 in storage order, over the matrices directly when
  there are as many as bones, otherwise through position lookups (a bone with no transform skipped), and the zero
  vector when the total is not positive.
- WorldTransforms' derived Debug (`WorldTransforms { matrices: [Mat4 { … }], index: [0, 4294967295] }`); it derives no
  serde.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 223,786). The cases are kinematics.rs's test
skeletons, the Rust tests' set, 60 drawn ones of every mode (sparse ids to 65535, duplicates, missing parents, a
parent stored later, cycles, NaN and infinite values), the bench's chains of 1, 2, 5, 20 and 100 bones, and three
allometric skeletons, each under drawn poses and root placements (the origin, an offset, a quarter turn, drawn unit
and unnormalized rotations, a NaN):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `kinematics::forward_kinematics`: every matrix, the index's length and its occupied slots | 169 | 169 |
| `kinematics::position` / `rotation` / `matrix` over every bone id and ids with none | 168 each | 168 each |
| `kinematics::world_center_of_mass` (169 on their own transforms, 55 on another skeleton's: the lookup branch) | 224 | 224 |
| `Debug<WorldTransforms>` | 9 | 9 |

The parity harness computes every row's FK into one set of transforms reused across all rows, so anything a row left
behind would fail the next.

**It bites.** Seven mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| the pose rotation before the local one | 322 |
| local × parent, not parent × local | 1,389 |
| the parent looked up against the bone count, not the index's current length | 252 |
| the index sized to its final length up front | 17 |
| the center of mass counting bones, not weighing them | 257 |
| `rotation` leaving column 1 unnormalized | 208 |
| the center of mass always through lookups | 20 (a repeated id) |

**Tests.** `tests/kinematics.tcyr` (30 assertions per tier) ports kinematics.rs's 9 tests. It also covers one set of
transforms reused across skeletons of different sizes (no stale slot survives), a clone outliving its source, a double
drop, queries on empty transforms, and the Debug text's index.

**Benches.** `fk_biped_20` 4.2 µs, `fk_chain_100` 20.9 µs and `world_center_of_mass_100` 2.8 µs in the f32 tier (4.3,
21.1 and 2.9 µs in the f64 tier), against Rust's 317 ns, 1,431 ns and 80 ns. FK is about 210 ns a bone, the 12–15× P9
foresaw. Reading each matrix's `w_axis` in place, and the bone records directly, took the center of mass from 4.7 µs
to 3.0 µs and FK 6% down (`docs/benchmarks-rust-v-cyrius.md`).

**The gates:** every step exits 0 in 528 s, with the same parity line on all four runs (223,786 rows); coverage 363
of 363.

## 27. M2c part 2: the body, and M2c complete (2026-12-03)

**The port.** `src/body.cyr` holds body.rs in both tiers. A `SharBody` keeps Rust's fields in Rust's order:

- the skeleton and the pose, owned. `shar_body_new(out, skeleton)` and `shar_body_set_pose(b, pose)` move their
  argument in, as Rust's by-value parameters do: the body takes the record and its storage, and the caller's record is
  left empty, so dropping it again is harmless (ADR 002 row 19);
- the joints, an owned array, each joint's name copied into the body's arena and its bone ids saturated on the way in;
- the cached world transforms and center of mass, Rust's `Option`s, as a presence flag beside storage the body keeps.
  Invalidating clears the flag only, so `update` recomputes into the same transforms and allocates nothing after its
  first call (D8).

`update` (FK and the center of mass), `set_pose` and `pose_mut` (both invalidate), `add_joint`, the world-space
queries (0 until updated), `constrain_pose` (each joint in order clamps its child bone's pose rotation when its
violation passes 1e-6, a NaN not; any clamp invalidates; Ok(count)), `total_violation` (Rust's float sum from −0),
`is_updated`, `clone`, `drop`, the public fields' accessors, and the derived Debug.

**Muscles wait for M4.** Rust's `Body.muscles` is a `Vec<Muscle>`, and muscle.rs is M4. Until then a body has no
muscles: its Debug writes `muscles: []`, exact for every body that can exist before M4, and `add_muscle` with the one
test that calls it (`add_joint_and_muscle`) ports with muscles. Both ledgers list them under M4, so neither is passed
silently.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 224,143). A `Body::script` row builds a body on a
skeleton and replays a script of operations (update, a whole pose set, a joint set through `pose_mut`, add_joint,
constrain_pose, total_violation, a query), each giving what it leaves observable: whether the body is updated, the
center of mass, a query's position and rotation, a constraint's count, the violation. The plan had named these loops
class T; class T rows here are the MPFR-checked primitives', so the scripts are class A, exact.

| Rows | f32 tier | f64 tier |
|---|---|---|
| `Body::script`: two drawn scripts of 4–12 operations on each of 57 skeletons (body.rs's biped, kinematics.rs's chain, the Rust tests' set, chains of 5 and 20, drawn ones), and one aimed at `constrain_pose`: a knee bent backwards clamped once, then a NaN rotation, whose NaN violation clamps nothing | 171 | 171 |
| `Debug<Body>` (before and after updates, with joints) | 8 | 7 |

**It bites.** Seven mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| `constrain_pose` never invalidating | 120 |
| a NaN violation clamped | 114 |
| `total_violation` keeping only the last joint's | 8 |
| `pose_mut` not invalidating | 172 |
| `new` with an empty rest pose | 13 |
| `update` leaving no center of mass | 281 |
| `total_violation` seeded with +0 | 101 |

The aimed script was added after the first run of these: the drawn scripts never reached a NaN violation (the second
mutation failed no row) and reached an invalidating clamp in 6 rows.

**Tests.** `tests/body.tcyr` (35 assertions per tier) ports body.rs's tests but `add_joint_and_muscle`. It also covers
both moves (the caller's records left empty), a joint's name copied in, `−0` from no joints, a clone keeping the
transforms and joints after its source is dropped, a double drop, and the Debug text.

**Bench.** `body_update_20` takes 4.9 µs in the f32 tier and 5.0 µs in the f64 tier, against Rust's 354 ns: FK (4.3 µs)
plus the center of mass. Other builds were running, so `fk_biped_20` ran beside it as a control (4.30 µs against 4.25
quiet).

**M2c complete:**
- kinematics and the body ported in both tiers;
- surface parity 9 of 9 and 14 of 15 (`add_muscle` at M4);
- 18 of M2c's 19 Rust tests (the muscle one at M4), 87 of 244 in all;
- all four bench twins.

**The gates:** every step exits 0 in 506 s, with the same parity line on all four runs (224,143 rows); coverage
401 of 401.

## 28. M3 part 1: the IK chain, the target and the chain geometry (2026-12-03)

The plan splits M3 into geometry, two-bone and FABRIK parts. This is the first.

**The port.** `src/ik.cyr`, both tiers:

- `SharIKChain`, Rust's `bone_ids` and `joints` as owned arrays (joint names in the chain's arena): `new` (ids and
  joints copied, ids saturated), `from_skeleton` (the walk from the effector up, a free ball joint per bone, with
  1.2.0's cycle guard; Ok(1), or Ok(0) for Rust's None with out untouched), `total_length` (Rust's float sum from
  −0), `clone`, `drop`, the field accessors and Debug.
- `SharIKTarget`, its two `Option`s as presence flags, written by `shar_ik_target_new(out, position, orientation or 0,
  pole or 0)`, and Debug.
- 1.2.0's private `ChainGeometry` (`_shar_ik_geometry_new`: the contiguity check with its TRACE event, the parent
  frame from the root through the first bone's ancestry, each bone's rest origin, segment length and axis, the tip),
  `rest_direction`, `to_pose` (shortest arcs or the effector's rotation, clamped by each joint, written into a pose the
  caller reuses), `rotation_between` and `any_perpendicular`.

**Scratch from the work-table pool.** D8 put IK's per-call scratch in the shared pool of kimiya's ADR 0007. It is
now in `src/owned.cyr`: 8 grow-only freelist buffers claimed by an atomic compare-and-swap (the stdlib's `atomic`,
now in `[deps]`, already vendored), grown to at least twice their size and given back on every return path. Where
kimiya's overflow takes a bump block that is never freed, here it takes a freelist block and frees it on the way back.
The geometry holds one slot: a segment record per chain bone plus the tip, and room for the first bone's ancestry.
`_shar_pose_reset` makes a caller's pose the rest pose again without allocating once it is big enough, which
`to_pose` writes into. Every IK parity row checks that no slot is left claimed.

**Names.** `scripts/oracle/layout.py`'s `snake` now ends an acronym where a capitalized word starts (`SharIKChain` →
`ik_chain`), matching D4's `shar_ik_chain_`; every earlier helper name is unchanged.

**Rows**, class A, both tiers, all ok (the corpus is 229,605). Two first-run failures were the harness's and the
model's, not the library's: the model wrote a chain's joints in the input-token form, and the f32 dispatcher read an
f64 rotation row's inputs as a skeleton before checking its name. Every row passed once those were fixed, with no
change to `src/`.

| Rows | f32 tier | f64 tier |
|---|---|---|
| `IKChain::from_skeleton`: every leaf to its root, short spans, a bone with itself, missing ids, reversed pairs, on ik.rs's fixtures, the bench's arm and chain, the Rust tests' skeletons, allometric and drawn ones | 552 | 552 |
| `IKChain::total_length` (those chains, some reversed) | 552 | 552 |
| `ik::geometry` (those chains under drawn roots; empty, broken and missing-bone chains give None) | 552 | 552 |
| `ik::to_pose` (moved rest positions, a repeated position, with and without an effector rotation, joints with knee limits, one joint short) | 626 | 652 |
| `ik::rotation_between` (drawn unit pairs; equal, opposite, perpendicular; tilted either side of ±0.999999; zero; NaN) | 400 | 400 |
| `ik::any_perpendicular` (|x| at 0.9 and its neighbours) | 24 | 24 |
| `Debug<IKChain>`, `Debug<IKTarget>` | 4, 8 | 4, 8 |

**It bites.** Eight mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| the cycle guard stopping one bone early | 127 |
| a root's joint parented to bone 0, not itself | 195 |
| the ancestry applied leaf first | 35 |
| the last segment not scaled by the bone's length | 749 |
| `rotation_between`'s threshold 0.99999 | 53 |
| `any_perpendicular` taking X at \|x\| = 0.9 | 12 |
| `to_pose` not clamping | 816 |
| `to_pose` sending a zero direction through `rotation_between` | 415 |

A ninth, the cycle guard one bone later (`>` for `>=`), changes nothing and fails no row: a walk revisits a bone only
after it has seen every bone, and a root among them would have ended it.

**Tests.** `tests/ik.tcyr` (25 assertions per tier) ports ik.rs's four chain tests. It also covers the pool (eight slots,
then blocks of their own, all given back, a slot reused, nothing for no bytes), a geometry refused for an empty chain
and a chain skipping a bone, `to_pose` reusing a 40-slot pose, a double free of the geometry, a clone outliving its
source, a double drop, and the target's Debug. The solvers' 17 tests are listed for parts 2 and 3 in the test ledger,
and `solve_two_bone` and `solve_fabrik` in the surface ledger.

**Bench.** None: the three IK twins (`ik_two_bone`, `ik_fabrik_5_bone`, `ik_fabrik_5_bone_oriented`) time the solvers.

**The gates:** every step exits 0 in 507 s, with the same parity line on all four runs (229,605 rows); coverage 425
of 425.

## 29. M3 part 2: the two-bone solver (2026-12-03)

**The port.** `shar_solve_two_bone(out, chain, target, skeleton, root_position, root_rotation)`, both tiers, 1.2.0's
`solve_two_bone` line by line: the two-bone and finite-target checks, the geometry (part 1), the unreachable test
`dist > (a + b) − 1e-6` with its TRACE event, the target direction (the rest direction for a target at the root), the
bend direction (toward a finite pole off the target line, else away from the first bone's rest direction, else any
perpendicular), the law of cosines in Rust's operation order, and `to_pose` through root, elbow and target. Rust's
`Option` is Ok(1) or Ok(0); a refused solve leaves `out` untouched. `out` is a pose the caller set up and reuses, and
the geometry's scratch comes from the pool, so a solve allocates nothing once both have grown. `src/logging.cyr`
gains `_shar64_ev_f32`, the twin through which an f32 event field (`dist`, `total_len`) reads as the f64 tier's own
value.

**The FK round trip on every row.** Each solved row also gives the effector's tip after FK of the solved pose
(ik.rs's `tip_after`: the bone's world matrix applied to its direction times its length), which the Cyrius side
computes through `shar_forward_kinematics` too. The model asserts that the tip lands within 10⁻³ of the target on
the fixtures' rows with free joints, a unit root rotation, no pole, a target in the reachable shell and a bend plane
that exists. Three kinds of row fall outside that, and in each 1.2.0 does what the port does; the rows pin it:

- an unnormalized root rotation: glam's `inverse` is the conjugate, so the frames scale;
- a target nearer the root than |a − b|: ik.rs documents the best-effort fold toward it;
- a degenerate bend plane: a pole on the root → target line, or a target nearly (not exactly) along the first bone's rest
  direction. The perpendicular `v − d · (v · d)` is then a rounding residual of about 10⁻⁸, which glam's
  `try_normalize` accepts (its reciprocal length is finite), so 1.2.0 bends toward noise and the elbow leaves the
  circle: a miss of 0.13 m on body.rs's leg at 45°, of 1.1 m on ik.rs's three-bone skeleton with a collinear pole.
  ik.rs's own test aims exactly along the axis, where the residual is exactly zero and the fallback runs.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 233,070):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `ik::solve_two_bone`: parent → child chains on ik.rs's fixtures, the bench's arm, the Rust tests' skeletons, allometric and drawn ones (free joints, a human shoulder and knee, one joint short), under drawn roots; at drawn reachable targets, the reach's edge (its threshold's neighbours in ulps), past it, the root itself, along the rest axis, NaN and ∞; with poles absent, drawn, collinear, opposite, at the root and non-finite; and refused chains (one bone, three, not parent → child) | 1,609 (902 solved) | 1,856 (1,059 solved) |

**It bites.** Seven mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| the reach test without its 1e-6 | 383 |
| the pole ignored | 256 |
| bending toward the rest direction, not away | 1,093 |
| the law of cosines without its 2 | 1,310 |
| no guard for a target at the root | 107 |
| a target at the root not folding along the rest direction | 107 |
| no fallback perpendicular | 89 |

**Tests.** `tests/ik.tcyr` (34 assertions per tier) ports ik.rs's eight two-bone tests (the round trip at four goals,
the pole's bend side, the rotated leg, reaching, unreachable, the pole turning the root, the elbow within its hinge, a
three-bone chain refused). It also covers a refusal leaving the pose untouched, a NaN target, and the pool clean after
every solve.

**Bench.** `ik_two_bone` takes 4.9 µs in the f32 tier and 4.8 µs in the f64 tier, against Rust's 444 ns: the geometry,
two shortest arcs (`acos` and a `sin_cos` each) and two Euler clamps (two `atan2`, an `asin` and three `sin_cos`
each), every transcendental correctly rounded. `fk_biped_20` ran beside it as a control, 3% above its quiet figure.

**The gates:** every step exits 0 in 892 s (other builds held the load average near 15; 507 s at part 1), with the same
parity line on all four runs (233,070 rows); coverage 427 of 427.

## 30. M3 part 3: FABRIK, and M3 complete (2026-12-03)

**The port.** `shar_solve_fabrik(out, chain, target, skeleton, root_position, root_rotation, max_iterations,
tolerance)`, both tiers, 1.2.0's `solve_fabrik` line by line:
- the finite-target check and the geometry;
- a finite orientation, normalized, which moves the goal to where the effector's origin must be and drops the last
  segment;
- the reach, the remaining segments' sum from −0, with the refusal `dist > reach + max(tolerance, 1e-6)` unless
  nothing is left to move and the goal is at the root (TRACE);
- up to `max_iterations` rounds (read as a u32) while the end misses the goal by `tolerance` or more (TRACE on
  convergence): the forward pass from the goal to the root, then the backward pass from the root out;
- the tip set to the target under an orientation, and `to_pose` with the orientation as the effector's.

The iterated positions take a second pool slot beside the geometry's, both given back on every path, so a solve
allocates nothing once the pool and `out` have grown.

**The FK round trip.** As for the two-bone solver, each solved row also gives the effector's tip after FK of its pose.
The model asserts the tip lands within 2·tolerance + 10⁻³ on the fixtures' free chains under a unit root, with no
orientation, once converged and outside the radius a chain cannot fold to, max(0, 2·longest − total). A one-bone chain
aimed at its own root shows why that last condition is needed: FABRIK converges with every position on the root, and
`to_pose` leaves the bone at rest.

**An f64-tier divergence in a Rust test.** `fabrik_orientation_constraint` puts the effector's goal, (1, 1.5, 0) less its
bone turned by `rot_z(−π/2)`, on the straight three-bone chain's line, where FABRIK has no side to bend to. At binary32
the rotation's rounding leaves the goal 4·10⁻⁸ off the line, and a hundred rounds grow that into a bend, so 1.2.0's
test reaches. At binary64 the goal is 2·10⁻¹⁶ off, the hundred rounds leave the chain straight, and the tip ends at
(1, 2, 0). Both tiers' rows pin their own outcome. `tests/ik.tcyr` tells the tier by its epsilon, found by halving: the
f32 tier asserts 1.2.0's reach and the f64 tier the straight chain.

**Rows**, class A, both tiers, all ok on the first run (the corpus is 237,545):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `ik::solve_fabrik`: chains of one to six bones (free, knee or shoulder limits, a joint short) on ik.rs's fixtures, the bench's chain, an allometric biped, the Rust tests' and drawn skeletons, under drawn roots; reachable draws at 0, 1, 10 and 100 rounds and tolerances 0.001, 1e-4 and 0; the reach's edge in ulps; past it; the root; NaN; negative and NaN tolerances; orientations drawn, unnormalized and NaN; eight round-trip cases per fixture chain at ik.rs's settings; refused chains | 2,305 (1,387 solved) | 2,170 (1,231 solved) |

**It bites.** Eight mutations, one at a time:

| Mutation | Rows that fail |
|---|---|
| the reach's tolerance without its 1e-6 floor | 110 |
| a fixed effector never refused | 183 |
| converging at err = tolerance | 9 |
| the backward pass leaving the root where the forward pass put it | 1,498 |
| the forward pass pulling the wrong way | 949 |
| the orientation not normalized | 55 |
| one round too many | 654 |
| the tip not set to the target under an orientation | 0 |

The last is equivalent, in 1.2.0 as here. Under an orientation, `to_pose` gives the effector bone the orientation
itself and never reads the tip's position, so nothing observable changes.

**Tests.** `tests/ik.tcyr` (53 assertions per tier) ports ik.rs's nine FABRIK tests. Among them are the malformed chains
(no joints, bones out of order, a NaN target, for both solvers), the orientation constraint with its one-bone cases,
and the ±45° limits. It also covers a refusal leaving the pose untouched and the pool clean after every solve.

**Benches.** `ik_fabrik_5_bone` takes 8.9 µs and `ik_fabrik_5_bone_oriented` 11.7 µs in the f32 tier (9.0 and
11.4 µs in the f64 tier), against Rust's 945 ns and 1,100 ns. They were measured with `fk_biped_20` alongside as a
control, 2.4% above its quiet figure. Five `to_pose` aims and clamps (an `acos`, a `sin_cos`, two `atan2`, an `asin`
and three `sin_cos` each) make most of it; the ten rounds of passes are arithmetic.

**M3 complete:**
- ik.rs ported in both tiers: the chain, the target, the geometry, both solvers;
- surface parity 9 of 9;
- all 21 of ik.rs's tests, 108 of 244 in all;
- all three bench twins.

**The gates:** every step exits 0 in 533 s, with the same parity line on all four runs (237,545 rows); coverage 429
of 429.

## 31. M4 part 1: the muscle, and Body's muscles (2026-12-03)

**What.** muscle.rs in both tiers. `MuscleGroup` is shared (`src/muscle_shared.cyr`: the enum, the antagonist pairs,
its text); `SharMuscle` holds Rust's 17 fields in Rust's order (`src/muscle.cyr`, the f64 twin generated). Body gains
1.2.0's `muscles`: `shar_body_add_muscle`, `shar_body_muscle_count` and `shar_body_muscle_at`, each muscle's name copied
into the body's arena (renamed `names`, the joints' and the muscles' both) and its bone ids saturated on the way in, as
the joints' are; clone, drop and Debug carry them. Both ledgers' LATER lists, which held `add_muscle` and
`add_joint_and_muscle` since M2c part 2, are empty.

**The model** is muscle.rs's text in its operation order, every exp and cos correctly rounded:
- the force, F_max · (activation · fl_active · fv + fl_passive) · cos(pennation), left to right, 0 for a rest length
  that is not positive (a NaN one goes on, as in Rust);
- the active curve exp(−(x − 1)² / 0.45), `powi(2)` one product; the passive curve 0 at or below rest length or for a
  strain that is not positive, else (e^(4·(x − 1)/strain) − 1) / (e⁴ − 1), with e⁴ computed per call as Rust's
  `k_pe.exp()` is;
- the force-velocity factor 1 for a NaN or non-positive max velocity or a NaN ratio; shortening, (1 + v)/(1 − v/K)
  through `_shar_max` with 0, so the −∞ velocity's NaN quotient gives 0 as Rust's `max` does; lengthening,
  1 + (F_len − 1)·v/(v + C_ecc), with F_len − 1 computed at run time and C_ecc the const expression evaluated at each
  width (`rustsrc.eval_const`: 0.04 at binary32, 0.039999999999999994 at binary64);
- `unit_clamp`, NaN to 0, then Rust's `clamp`, which keeps −0;
- the implicit-Euler activation step, the tendon's toe and tangent line, and the moment arm's
  |((origin − joint) × dir) · axis| in glam's order.

`set_activation` emits `activation set` at TRACE with the name and the clamped activation (the f64 widening in Display
form, as tracing records an f32 field).

**Rows**, class A, both tiers, all ok at 0 ulp on the first parity run (the corpus is 241,580):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `Muscle::new`: names, groups, ids past the u16 range, zero, NaN and ∞ forces and lengths | 5 | 5 |
| `force_at`: 40 drawn muscles (fields from a pool with 0, −1, −0, NaN, ∞) at length ratios over both curves and velocities over both branches, past max velocity, ±∞, NaN | 600 | 600 |
| `current_force` | 40 | 40 |
| `set_activation`, `set_excitation` (levels below 0, past 1, NaN, ∞, −0) | 160 + 160 | 160 + 160 |
| `update_activation`: sessions of 1, 5 or 20 steps at dt from 1 ms to 100 s, 0, negative, NaN, ∞, every step's activation | 40 (343 values) | 40 (312 values) |
| `tendon_force`: slack, the toe, 3.3 % strain on both sides, the line, 10× slack, NaN | 400 | 400 |
| `with_attachments` | 40 | 40 |
| `moment_arm`: drawn, a zero-length muscle, a muscle along the axis, a NaN joint | 200 | 200 |
| `Muscle::is_antagonist` (shared): every pair of groups and two values that are none | 64 | |
| json: `MuscleGroup` (shared) 6 + 19; `Muscle` 30 written, 270 read (reordered, sequence, unknown member, a missing field, an unknown group, an id past u16, a short offset, a null) | 300 | 300 |
| debug: `MuscleGroup` (shared) 6; `Muscle` 8, both forms | 8 | 8 |
| body: scripts with muscles added among the other operations, and body.rs's `add_joint_and_muscle`; `Debug<Body>` with muscles, the first one's ids past the BoneId range | 13 + 4 | 13 + 4 |

**It bites.** Seventeen mutations, one at a time, replaying json, debug, body and muscle:

| Mutation | Rows that fail |
|---|---|
| the concentric factor not floored at 0 | 69 |
| the tendon's slope without e^(k·0.033) | 202 |
| `unit_clamp` passing NaN through | 172 |
| the moment arm without its `abs` | 119 |
| `new`'s tendon slack the whole rest length | 6 |
| the active curve's sign lost | 444 |
| the passive denominator e⁴ | 235 |
| a NaN τ keeping the activation | 7 |
| a zero rest length not refused | 113 |
| τ chosen the other way round | 39 |
| the force without fv | 427 |
| a NaN dt not a no-op | 10 |
| the tendon's normaliser guard removed | 70 |
| an antagonist pair dropped | 1 |
| the excitation missing from the JSON | 60 |
| Body not saturating a muscle's origin id | 5 |
| Body's Debug without its muscles | 8 |

The Body saturation mutation first survived: the script rows only report the muscle count, and no Debug row had drawn
an id outside the range. The Debug rows' first muscle now takes its ids from −5, −1, 0, 65535, 65536 and 70000, and
the mutation fails 5 rows.

**Tests.** `tests/muscle.tcyr` (79 assertions per tier) ports muscle.rs's 22 tests and integration.rs's
`muscle_force_curve`. It calls the private curves as 1.2.0's tests do, and covers the event, a name buffer too small, a
group that is no member, and `new`'s defaults and saturated ids. `tests/body.tcyr` (45 per tier) ports
`add_joint_and_muscle`, with a name copied in, ids saturated, a clone's own muscles and the muscles in Debug. The
ledger stands at 132 of 244.

**Benches.** `muscle_current_force` 134 ns, `muscle_force_at_with_velocity` 131 ns and `muscle_activation_update`
22 ns in the f32 tier; 101, 98 and 23 ns in the f64 tier, against Rust's 8, 6 and 12 ns (minimum of three runs, with
`fk_biped_20` alongside as a control, 3% above its quiet figure). A force is an `exp` and a `cos`, both correctly
rounded (P9: 72–162 ns each at binary32); the binary32 primitives' midpoint test on top of the binary64 value is why
the f32 tier is the slower one. The activation step is arithmetic.

**Tooling.** `gen_f64.py` rewrites a function's return type only when its `# f32` marker ends a one-line signature. A
wrapped signature (here `moment_arm`'s, before it was shortened) kept `: i64` in the f64 tier without a word. The
transform now refuses the marker on any other line, and its self-test covers that.

**The gates:** every step exits 0 in 795 s under outside load (load average 4.5–5), with the same parity line on all
four runs (241,580 rows); coverage 464 of 464. A first run stopped only at `cyrius distlib --check`: the bundle had
not been regenerated with the new modules (`cyrius distlib --all`).

## 32. M4 part 2: fatigue (2026-12-03)

**What.** fatigue.rs in both tiers: `SharFatigueState` holds Rust's five f32 fields in Rust's order (`src/fatigue.cyr`,
the f64 twin generated), with with_rates' pools and the field names generated into `src/fatigue_data.cyr` and the
three rate constants from `src/constants.cyr`. Its JSON and Debug are the all-float struct helpers AxisLimit's use.

**The model** is fatigue.rs's text in its operation order:
- `update`: a NaN or non-positive dt returns at once; the target is the demand clamped into [0, 1], NaN read as 0;
  the rates through `non_negative` (NaN to 0, then `_shar_max` with 0, so −0 gives +0 as rustc's `max` does);
  regime 1's implicit-Euler step (`dt * l * target` as `(dt·L)·TL`, `1 − MA' − MF'` left to right); when MR' falls
  below 0, regime 2's closed form, its denominator `(1 + a) − l·r·a/((1 + r)(1 + l))` and `l·(MR + r·MF/(1 + r))/(1 + l)`
  in Rust's grouping; the clamp of each pool, the left-to-right sum, and the division by it while the sum is above the
  binary32 (or binary64) 1e-9 and finite, else the reset;
- the `fatigue update` event at TRACE with MR, MA, MF and the clamped target (the f64 widening in Display form), after
  the state is set, on the reset path too, and never for a no-op dt;
- `time_to_exhaustion`: +∞ for a NaN or non-positive demand or F ≤ 0; TL = min(demand, 1); 0 once the clamped MF has
  reached 1 − TL; with R ≤ 0 the linear (1 − TL − MF₀)/(F·TL), +∞ when F·TL underflows to 0, as IEEE division gives;
  else +∞ for MF∞ ≤ 1 − TL and ln((MF∞ − MF₀)/(MF∞ − (1 − TL)))/R, the ln correctly rounded.

The generator models the same text, every operation rounded at the tier's width and its divisions IEEE (`glam._div`,
so an underflowed F·TL gives +∞ instead of Python's exception). Across its rows the model takes regime 1 128,304 times,
regime 2 22,486 times, the reset 277 times and the no-op 445 times in the binary32 tier (binary64: 126,206, 25,254, 290,
493); `fatigue_rows` asserts that each tier saw all four.

**Rows**, class A, both tiers, all ok at 0 ulp on the first parity run (the corpus is 249,030):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `fresh`; `with_rates` over the rate pool (0.009 … 10, 1e-6, 0, −0, −0.01, NaN, ∞) | 1 + 28 | 1 + 28 |
| `update`: drawn states (fresh, part-fatigued, heavily fatigued, corrupted pools with NaN, ±∞, negatives and subnormals; drawn and special rates) at demands below 0, past 1, NaN and ±∞ and dt from 1/240 s to 1000 s, 0, −0, negative, NaN, ∞ | 1,500 | 1,500 |
| `update` at regime 2's edge: a nearly spent resting pool under a heavy load, dt from 1 ms to 10 s | 200 | 200 |
| `session`: the Rust tests' (60 s at full load then 600 s at rest, 0.7 for 10 s, an hour at 10 % in 0.1 s steps, 0.3 then rest, the custom rates, NaN rates, the 1000 s step), the benches', 0.5 and 0.8 to failure, and 40 drawn sessions of 1–3 segments; the pools at every recorded frame | 51 (6,528 values) | 51 (6,696 values) |
| `capacity`, `is_fatigued`, `reset` on drawn states, a third of them stepped first | 300 each | 300 each |
| `time_to_exhaustion`: drawn states and demands | 500 | 500 |
| `time_to_exhaustion` at R/(F + R) and its neighbours, the Rust tests' loads, at and past 1 (just past, 1.5, ∞), over MF₀ 0, 0.2, 0.6 and NaN, for the default rates, (0.05, 0.002), R = 0, F = 0, F = R and R = ∞ | 312 | 312 |
| json: 25 written, 210 / 190 read (reordered, sequence, an unknown member, a missing field, a string, a null, a short sequence, `[]`, `null`); a state with a non-finite field is written only | 235 | 215 |
| debug: 8, both forms | 8 | 8 |

**It bites.** Twenty-three mutations, one at a time, replaying the whole corpus and both tiers' suites:

| Mutation | Rows that fail | Suite assertions that fail (per tier) |
|---|---|---|
| a NaN demand passing through the clamp | 81 | 1 |
| a NaN dt not a no-op | 217 | 2 |
| regime 2 never taken | 666 | 3 |
| regime 2's denominator without its second term | 506 | 0 |
| regime 2's inflow as l·(pool/(1 + l)) | 103 | 0 |
| `non_negative` passing negatives | 122 | 0 |
| the guard at 0 instead of 1e-9 | 3 | 0 |
| the guard without `is_finite` | 135 | 0 |
| a degenerate sum keeping the pools | 504 | 2 |
| `time_to_exhaustion` not spent at MF₀ = 1 − TL | 3 | 0 |
| `time_to_exhaustion` without the cap at 1 | 6 | 0 |
| R = 0's rate F instead of F·TL | 60 | 1 |
| sustainable only below MF∞ = 1 − TL, not at it | 6 | 0 |
| MF₀ unclamped | 37 | 0 |
| the capacity unclamped | 65 | 0 |
| `is_fatigued` at 0.95 | 20 | 0 |
| the event's target the raw demand | 0 | 1 |
| no event on the reset path | 0 | 1 |
| `with_rates` swapping the rates | 54 | 15 |
| the JSON without `recovery_rate` | 50 | 3 |
| regime 1 without L | 1,404 | 5 |
| regime 1's `dt·F·MA'` as `dt·(F·MA')` | 71 | 0 |
| regime 1's `1 − MA' − MF'` as `1 − MF' − MA'` | 624 | 0 |

The cap at 1 first survived: past 1 it changes the result only when MF is NaN and MF∞ is 0 (R = ∞), where the capped
form returns +∞ and the uncapped NaN, and no drawn state had both. The boundary rows gained R = ∞ and loads past 1, and
the mutation fails 6 rows. The two event mutations are the suite's to catch: the parity rows run with events silenced.

**Tests.** `tests/fatigue.tcyr` (56 assertions per tier) ports fatigue.rs's 19 tests and its doc test (`doc
FatigueState`), the serde round trip compared bit for bit, and covers the event (its target clamped and NaN read as 0,
the reset path, none for a no-op dt or with logging off), a refused document leaving the state untouched, serde's
sequence form, and the alternate Debug. The ledger stands at 152 of 244.

**Benches.** `fatigue_update` 141 ns and `fatigue_time_to_exhaustion` 126 ns in the f32 tier, 148 and 109 ns in the
f64 tier, against Rust's 29 and 8 ns (minimum of three runs, on a quiet machine: `fk_biped_20` alongside read
4.21 µs). The bench's step runs regime 2 from step 28,820, 97 % of its million steps; the endurance time is one
correctly rounded ln.

**The generator.** The first fatigue run took 1 h 39 min and then stopped: the model read the spec's constants from
the source on every step, and Python's division raised on the underflowed F·TL. The constants are now read once per
tier and the division is IEEE; the whole corpus writes in 2 min 50 s again.

**The gates:** every step exits 0 in 812 s (load average 1–2), with the same parity line on all four runs
(249,030 rows); coverage 484 of 484.

## 33. M4 part 3: bioenergetics on rasayan 2.0.1, and M4 complete (2026-12-03)

**What.** bioenergetics.rs in both tiers, in the new `[lib.bio]` bundle: `dist/sharira-bio.cyr` is `[lib]` plus
`src/bioenergetics.cyr`, its generated data (`src/bioenergetics_data.cyr`) and its address helpers
(`src/layout_bio_data.cyr`), and its consumer declares rasayan 2.0.1 ahead of it (`[deps.rasayan]`, D17).
`SharMetabolicCoupling` is an f64 island: `energy`, then `body_mass_kg`, `fatigue_amplification` and
`anaerobic_recovery_fraction`, all f64 in both tiers. The tick is where it meets the tier: fatigue's rates are the
tier's floats, its dt is widened (`f64::from`), and the two multipliers are narrowed (`as f32`, the f64 tier's identity)
before they scale fatigue's defaults.

**Naming no rasayan type.** `cyrius distlib` compiles each bundle alone, prepending only the manifest's dependencies,
and rasayan is optional, so a bundle that names `RyBioenergyState` does not compile there. With
`--features bioenergetics` it does, but then the base bundle's sidecar loses ten of its eleven stdlib leaves (rasayan's
bundle supplies them during the check). So `energy` is a `SharBioenergyState`, sharira's declaration of rasayan's state
(the same four f64 fields in the same order), and `shar_metabolic_coupling_energy` hands its address to rasayan's
`ry_*` functions untyped: a typed pointer of another struct is a compile error ("cannot pass 'e' to a parameter of a
different struct type"), an untyped address is not. The suite checks the twin through rasayan's own functions: the
same size, and a phosphocreatine, glycogen, threshold and MET written on either side read back on the other. A plain
`cyrius distlib --all` now writes both bundles, each with the same eleven leaves, and lists the nine `ry_*` names a
consumer's rasayan supplies.

**The reference.** `scripts/oracle/ry_energy.py` transcribes the rasayan 1.2.0 functions the coupling calls
(`energy.rs`'s `set_exertion`, `tick`, `energy_available`, `is_anaerobic`, `atp_demand_from_power`, `met_from_power`,
`fatigue_rate_from_energy`, `recovery_rate_modifier`, over `guard.rs` and `integrate.rs`'s `activate` and its step
factors), from rasayan's frozen text in its operation order: binary64 arithmetic, `exp_m1` correctly rounded (MPFR's
`expm1`, which `mpfr_ref.py` gains). The three files are pinned by digest, and every `gen.py` run checks them against
`../rasayan/rust-old/src/` when it is checked out ("verified" here; CI reports it unverified and needs no sibling).
Across the rows the model's integrator takes the series 183,199 times and `exp_m1` 3,960 times. rasayan 2.0.1 gates
the same functions at 0 ulp against the same accuracy, so the two agree by construction; these rows check that they
do, through the coupling.

**Rows**, class A, both tiers, all ok at 0 ulp on the first parity run (the corpus is 252,843):

| Rows | f32 tier | f64 tier |
|---|---|---|
| `default`; `with_mass` (70, 1, 0.02, 5000, 0, −0, −70, NaN, ∞, the smallest subnormal) | 1 + 10 | 1 + 10 |
| `atp_demand` over 14 edge powers (0, −0, negative, NaN, ±∞, subnormal, 1e308) and 20 drawn | 34 | 34 |
| `met_from_activity` over nine masses (0, −1, NaN, ∞, 1e-300 among them) × 17 powers | 153 | 153 |
| `tick` from drawn couplings (default, drawn reserves and exertion, corrupted energy states; masses, amplifications from 0.5 to 1e300 and NaN, fractions outside [0, 1]) and fatigue states, at powers and dt with NaN, ±∞, zero, negative and subnormal values | 1,500 | 1,500 |
| `session`: the Rust tests' (a resting tick then 600 ticks at 500 W each followed by `update(0.9, 0.1)`; 600 at 300 W; the three no-ops; the anaerobic state after 100 one-minute ticks at 10 MET), a 30 s sprint at 60 Hz, two hours at 200 W in 0.1 s steps, five 30 s intervals, a 60 Hz minute at 85 kg, one-minute and one-hour steps, and 30 drawn sessions; the pools, MET and fatigue state at every recorded frame | 39 (8,568 values) | 39 (8,520 values) |
| json: 25 written, 104 / 169 read (reordered, sequence, `energy` as a sequence, unknown members at both levels, a field missing outside and inside `energy`, a null, a string, `energy` a number, a short sequence, `[]`, `null`); a coupling with a non-finite field is written only | 129 | 194 |
| debug: 8, both forms | 8 | 8 |

**It bites.** Sixteen mutations, one at a time, replaying the whole corpus and both tiers' suites:

| Mutation | Rows that fail | Suite assertions that fail (per tier) |
|---|---|---|
| an infinite or NaN dt not refused | 288 | 1 |
| a non-finite power not refused | 188 | 4 |
| dt in seconds, not minutes | 1,860 | 0 |
| the fatigue product in f64, narrowed after (Rust narrows the multiplier first) | 143 | 0 |
| the fatigue cap 0.2 | 242 | 0 |
| no recovery floor | 423 | 0 |
| recovery scaled by the fatigue multiplier | 1,480 | 2 |
| the amplification as the anaerobic fraction | 807 | 1 |
| ticked before the exertion is set | 1,177 | 0 |
| the MET at 70 kg, whatever the mass | 1,594 | 1 |
| the JSON without the amplification | 50 | 2 |
| the reader takes the fraction as the amplification | 95 | 1 |
| Debug nests `energy` at the wrong depth | 16 | 1 |
| `with_mass` ignores the mass | 234 | 1 |
| the event's `energy_avail` the MET | 0 | 1 |
| Default's amplification the fraction's literal | 22 | 4 |

**Logging across two libraries.** rasayan's `set_exertion` and `bioenergy_tick` and sharira's `bioenergetics tick` all
gate on sakshi's one level, so one tick at TRACE emits three events in that order (the suite counts them). Rust's
`SHARIRA_LOG=trace` gives the same three; Rust's `sharira=trace` would drop rasayan's two, which the port's
process-wide level cannot (ADR 002 row 17, as built).

**Tests.** `tests/bioenergetics.tcyr` (32 assertions per tier) ports bioenergetics.rs's 7 tests. 1.2.0's anaerobic test
asserts only while the state is anaerobic, and after its resting tick it never is, so the port also asserts the
default recovery rate there and adds a 900 W tick that is anaerobic and slows recovery, never below 0.0005/s. It covers
the event, the twin's layout, `with_mass`, Default's text, a bit-for-bit round trip, `energy` in sequence form, a
refusal that leaves `*out` as it was, and the alternate Debug. The ledger stands at 159 of 244.

**Benches (Cyrius only: 1.2.0 has none for the coupling).** `metabolic_coupling_tick`, 300 W in 1/60 s steps, takes
179 ns in the f32 tier and 180 ns in the f64 tier; with fatigue's update after each tick, 328 and 335 ns (minimum of
three runs on a quiet machine, `fk_biped_20` alongside at 4.26 µs). The tick is arithmetic and calls: the MET,
rasayan's exertion, guards and series step, the energy left and the two multipliers; at this step size no
transcendental runs.

**The static-data advisory.** The compiler warns once a program's static data passes 131,072 bytes. sharira's `[lib]`
has 88,672 (68,410 of them vendored read-only tables: kimiya's and the str escape set), rasayan's bundle 61,520 (with
its own copy of kimiya's exp and ln tables), and together 132,168 on x86_64 ELF, so the suites on rasayan's bundle
print it: the bio suites (173,360), both layout tests (which now take `[lib.bio]`'s list to check `SharBioenergyState`
and the coupling; 132,168) and the parity harness (134,688). The total depends on the target: aarch64 is 496 bytes
lower and PE 1,520, which leaves the layout tests just under the line on PE, so the same suite prints it on ELF and
not on PE. Nothing either library holds is a buffer that `alloc()` could replace. `scripts/gates.sh` therefore accepts
the advisory by suite, not by count: each one must come from a suite or bench on rasayan's bundle (told by the
section header or bench file that follows it), at most one per suite, so a `[lib]` suite that crossed the line would
fail it (the fatigue suite, for one, has 125,760); the line is left out of the cross-target diff, and `[lib]`'s build
stays free of it. The request to count only `.bss` (or report tables apart) is drafted for cyrius in
`docs/development/issues/`, beside L1, whose shared correctly rounded tier would remove the duplicate tables.

**Two gate fixes.** The first full run hung overnight in `cr_verify.py`'s PE step: when no wineserver is up, `wine`
starts it and the prefix's services, which inherit the driver's stdout pipe and outlive the driver, so the pipe never
reached EOF. Earlier runs had passed only because a wineserver was still alive from a previous step. The driver's
output now goes to a file, with a 1,800 s timeout per run; from a cold start the PE step takes 37 s. The same run's
audit showed a compiler warning in `tests/f64/kinematics.bcyr` (an f32 accumulator added to the integer sink, which
the f64 tier compiles as integer arithmetic with an f64 operand), present since M2 and unseen because the bench step
read no warnings; the bench sinks through a comparison now, and the bench step fails on a warning.

**The gates:** every step exits 0 in 1,393 s under outside load (load average 12–16), with the same parity line on all
four runs (252,843 rows); coverage 502 of 502.

## 34. M5 part 1: the gaits (2026-12-04)

**What.** gait.rs's gaits in both tiers (the controller is part 2): `src/gait_shared.cyr` holds `GaitPhase` and
`GaitType` and their text, shared; `src/gait.cyr` holds `SharGaitCycle`, `SharGait` and `SharFootPlacement`, built on
`src/owned.cyr`'s record arrays and name arenas (ADR 007). `limb_phase_offsets`, a `Vec<f32>`, is an owned array of
`SharPhaseOffset` records, one float each, so its data is the elements, contiguous, as the vector-text helpers read
them. `speed_range`, a tuple, is two consecutive fields. `foot_placements` writes into the caller's array and returns
the limb count (ADR 002 row 7), allocating nothing; `shar_gait_new` moves its cycle in, as `shar_body_new` moves
its skeleton (row 19); `blend` builds a new gait, its name `blend(a,b)` composed in its
own arena through `owned.cyr`'s new `_shar_arena_take`.

**The presets' literals** are generated as every module's are, from gait.rs's text. Two forms are new: a tuple
(`speed_range: (0.5, 2.0)`, each element under its index) and a `vec!` of float literals (`limb_phase_offsets`), which
becomes one typed array per tier (`SHAR_GAIT_HUMAN_WALK_CYCLE_LIMB_PHASE_OFFSETS: f32[2]` and its `SHAR64_` twin; a
probe confirmed the compiler initializes and indexes both, warning-free) and a length. A preset copies the array into
its records with one `memcpy`, the same code in both tiers. `gen_f64.py` first missed the arrays (it recognized `var
SHAR_X: f32 =` only), so the f64 tier copied the f32 tier's four-byte values into its eight-byte records: twelve of the
f64 suite's 78 assertions failed, and the transform now takes `: f32[N]` too.

**The model** in `gen.py` reads each preset from its literal (as morphology's does) and transcribes the rest in
gait.rs's order: the cycle position as `(t / duration − offset).rem_euclid(1)` with a result rounding up to 1 read as
0; the phase from it; the placements on glam's scalar `try_normalize`, scale and add; `shortest_arc` and `wrap_unit`
with their ties, `ceil` and `floor` exact; and `blend`. Where 1.2.0 computes each limb's position twice inside
`foot_placements` (once through `limb_phase`), the port computes it once and takes the phase from it: the same pure
function of the same inputs, so no bit changes, and the bench drops from 1,595 to 1,276 ns (both under the same
outside load). The phase rule is one
helper for both, and it reads None (encoded −1) before the duty factor, since a negative duty factor would otherwise
make None a swing.

**Rows**, class A, both tiers, all ok at 0 ulp on the first parity run (the corpus is 290,244):

| Rows | f32 tier | f64 tier |
|---|---|---|
| the six presets | 6 | 6 |
| `GaitCycle::speed` over the presets and 77 cycles of edge durations × strides (±0, negative, NaN, ±∞, the smallest subnormal, MAX) | 83 | 83 |
| `Gait::speed` | 10 | 10 |
| `limb_phase` and the private `limb_cycle_position`, each limb and −1, n, n + 3, at whole cycles and each limb's touchdown and lift-off over −3 … 7 cycles, each ±1 ulp, at ±0, NaN, ±∞, ±subnormal, ±1e30 and drawn times, on the presets and 40 drawn gaits (non-finite and non-positive durations and duty factors, offsets out of [0, 1) and NaN) | 6,485 + 6,485 | 6,110 + 6,110 |
| `foot_placements` under 12 headings (the axes, a diagonal, tilted, vertical, zero, NaN, ∞, subnormal, MAX) and three origins (one NaN) on the presets; three headings on the drawn gaits | 3,966 | 3,927 |
| `blend` of every pair of presets at t = 0, 1, 0.5, 0.25, 0.75, −0 and of 60 drawn pairs at t inside, at and past [0, 1], NaN, ±∞ | 252 | 252 |
| the private `shortest_arc` over a 22 × 22 grid (the ties ±0.5, out-of-range and non-finite phases) and `wrap_unit` over 54 values (−1e-9, 1 − ulp, −0, ±subnormal, huge) | 484 + 54 | 484 + 54 |
| json: GaitPhase 4 / 11 and GaitType 10 / 17 written / read (shared); GaitCycle 36 / 288, Gait 36 / 324 (reordered, sequence, unknown members, a missing cycle, a speed range of one or three numbers or an object, a number for the name), FootPlacement 47 / 470 (a negative, fractional, u64::MAX and 2^64 limb index; a two-number vector; Flight; an unknown phase) | 1,201 + 42 | 1,201 |
| debug: GaitPhase 4, GaitType 10 (shared); GaitCycle, Gait 14 each, FootPlacement 13 (`Vec3` / `DVec3`; a u64::MAX index), both forms | 41 + 14 | 41 |

Every old row of the corpus is unchanged and in its place, checked against HEAD's generator run in a scratch tree; the
new text rows follow bioenergetics' at the end of json.tsv and debug.tsv.

**It bites.** Seventeen mutations, one at a time, replaying the whole corpus and the gait suite:

| Mutation | Rows that fail | Suite assertions that fail |
|---|---|---|
| a position rounding up to 1 kept (`>` for `>=`) | 291 | 0 |
| a zero duration accepted | 123 | 1 |
| a non-finite time accepted | 120 | 0 |
| a tie at −0.5 going backward | 41 | 1 |
| `wrap_unit` sending −0 through the slow path | 4 | 0 |
| the blend's type switching after 0.5, not at it | 58 | 1 |
| t not clamped | 35 | 0 |
| the sides swapped | 7,398 | 1 |
| the lateral axis's sign | 1,938 | 0 |
| the arc's height regrouped | 1,143 | 0 |
| the fallback heading +Z | 3,168 | 0 |
| a zero duration's speed computed | 28 | 1 |
| a speed range of three numbers read | 57 | 0 |
| a limb index capped at u16 | 86 | 0 |
| the blend's name separator | 504 | 1 |
| Swing only past the duty factor | 1,409 | 0 |
| the upper tie `d ≤ 0.5` made `<` | 0 | 0 |

The last is equivalent: at d = 0.5 the slow path gives 0.5 − ⌈0⌉ = 0.5, as the fast path does, so the tie's real test
is the lower bound, the −0.5 row above.

**Tests.** `tests/gait.tcyr` ports gait.rs's 24 tests of the gaits (the controller's 9 come in part 2, listed as such in
both ledgers) and integration.rs's `gait_presets_valid` and `serde_roundtrip`, 84 assertions per tier: the footfall
sequences scanned over 1,000 steps as Rust's helpers scan them, building, copying and dropping, a caller array shorter
than the limbs, the readers' refusals leaving out untouched. The placement's Debug names its tier's vector (`Vec3` /
`DVec3`), so the suite checks the text around it and debug.tsv the whole. Rust test ledger 185 of 244; surface parity
45 of 57 for gait, the controller's 12 items listed for part 2.

**Benches.** `gait_limb_phase` 43 ns, `gait_speed` 9 ns, `gait_blend` 395 ns, `foot_placements_4_limbs` 586 ns (f64: 46,
10, 435, 674 ns), against Rust's 4, 0, 61 and 48 ns (minimum of three runs, quiet: `fk_biped_20` alongside at 4.36 µs).
The ratios are FK's, about 11–13×, but the blend's 6.5×; the record has the
detail (docs/benchmarks-rust-v-cyrius.md).

**The gates:** every step exits 0 in 917 s (load average 4–6), with the same parity line on all four runs (290,244
rows) and the static-data advisory five times on each (gait's 1.1 KB of data takes the layout tests over the line on PE
too); coverage 570 of 570. The audit failed that run on three suite helpers without doc comments (`duty`, `stride`,
`owning`); with them added it exits 0, rerun alone.

## 35. M5 part 2: the gait controller (2026-12-04)

**What.** gait.rs's `GaitController` in both tiers: `SharGaitController` holds Rust's private fields in order, its gaits
an owned array of `SharGaitEntry` records (the `(f32, Gait)` pair: the bracket's max speed and a gait moved in).

**The sort.** 1.2.0's `new` takes the Vec and sorts it with `sort_by(|a, b| a.0.total_cmp(&b.0))`, a stable sort on
IEEE totalOrder (−NaN < −∞ < … < −0 < +0 < … < +∞ < +NaN). The stdlib has neither a stable sort (L11) nor `total_cmp`
(L3), so `src/mathx.cyr` gains `_shar_total_key` (core's key: the bits as a signed integer, all but the sign flipped
when the sign is set) and its twin, and `shar_gait_controller_add` moves each pair in after every entry whose key is ≤
its own: an insertion sort, one element at a time. Adding the Vec's pairs in their order ends in the order the stable
sort gives (ADR 002 row 20). The rows build controllers from drawn lists with tied, ±0, ±NaN, ±∞ and negative speeds
and compare every entry in order. One trap in the suite's own NaNs: on x86_64 `0/0` gives the default NaN, whose sign
bit is set, so a test that meant +NaN had built −NaN; the suite now takes |NaN| and its negation.

**The presets** are generated: `bipedal_default` builds `let idle = Gait { … }` and both call `Self::new(vec![(speed,
gait), …], 0.3)`, a form gen.py now reads (`MODULE_FN_DATA`): the idle literal under its name, the speeds as one array
per tier, the duration. The gaits themselves (the local, or a preset's call) stay code, in the source's order, and the
model reads the same text, so a gait out of place fails the preset rows.

**The current gait.** Rust returns a clone; the port returns the controller's own gait (borrowed) or builds into the
caller's scratch gait, which every call writes (an empty gait when unused, so dropping it is always right): the blend
while a transition runs, the human walk with no gaits (ADR 002 row 12). The reader keeps a document's state as serde
does, unsorted and unchecked, so a current or previous index can lie past the gaits; 1.2.0 then panics in
`current_gait`, the port returns `Err(InvalidGait)` (row 21), with rows at the end of the list, past it and at
u64::MAX.

**Rows**, class A, both tiers, all ok at 0 ulp (the corpus is 293,366):

| Rows | per tier |
|---|---|
| `bipedal_default`, `quadrupedal_default` | 2 |
| `new` over 40 drawn lists of up to 7 named gaits (the speeds above; durations 0.3, 0, −1, NaN, ∞) | 40 |
| `set_speed` and `update` from the presets (16 values each: ±0, the bracket edges, ±NaN, ±∞, subnormal) and 60 raw states (unsorted entries, NaN, ±∞ and non-positive progress and durations, indices past the entries) at 8 | 512 + 512 |
| `is_transitioning`, `speed`, `current_gait` on the same 62 states | 62 × 3 |
| `session`: the Rust tests' five sequences, ramps 0 → 12 → −1 m/s at 60 Hz on the bipedal default (2,500 frames) and up and down at 240 Hz on the quadrupedal one, a 60 Hz run through a transition, the quadrupedal default under durations 0, −1, NaN, ∞, 1e-30, 10 s and −0, and 30 drawn scripts; the state at every recorded frame and each current gait | 45 |
| json: 16 written, 240 read (reordered, sequence, unknown members, a pair holding the walk; refused: a pair of one, of three around a valid speed and gait, an object pair, `gaits` null, an index −1, 1.5 or 2^64, a missing field; u64::MAX kept) | 256 |
| debug: the presets and six drawn states, both forms | 8 |

Every earlier row is unchanged and in its place (HEAD's generator, run in a scratch tree); the new rows follow part 1's.

**On the way.** The f64 tier's harness reader, written by substitution from the f32 one, copied `sizeof(SharGait)`,
the f32 struct's size, into an f64 entry: the parity run faulted (SIGSEGV) in the json module, and running the
controller's json rows alone, tier by tier, then the f64 library in a scratch program (which worked) placed it in the
harness. The library was right throughout.

**It bites.** Fourteen mutations, one at a time, replaying the whole corpus and the suite:

| Mutation | Rows that fail | Suite assertions that fail |
|---|---|---|
| ties reversed (`<` for `≤` in the insertion) | 19 | 1 |
| `total_cmp`'s flip dropped (negative speeds misordered) | 3 | 2 |
| a bracket's bound exclusive | 18 | 0 |
| a speed past every bracket taking the first | 136 | 4 |
| a zero duration transitioning | 42 | 0 |
| progress not capped at 1 | 114 | 0 |
| a zero dt advancing | 26 | 0 |
| a NaN dt advancing | 3 | 1 |
| blending a gait with itself | 1 | 0 |
| an index at the end accepted | 24 | 0 |
| transitioning at progress 1 | 308 | 2 |
| a pair of three read | 24 | 0 |
| the bipedal speeds swapped | 2 | 4 |
| the previous index not kept | 688 | 0 |

The pair of three first survived: the only such row had a number where the gait goes, refused for that. A row with a
valid speed and gait and a third element now catches it.

**Tests.** `tests/gait.tcyr` ports gait.rs's 9 controller tests, so all 33 and the two integration tests: 112
assertions per tier, the sort's order over −NaN, −0, +0, ties and +NaN, a NaN speed taking the last bracket, the
scratch gait, clone and drop, the empty controller's walk, an index past the gaits refused, the text. Rust test ledger
194 of 244; surface parity 57 of 57 for gait.

**Benches.** `gait_controller_update` 7 ns in both tiers, against Rust's 0 (its update returns at the progress test
once the transition is done, and inlines away; minimum of three runs, quiet: `fk_biped_20` alongside at 4.36 µs).

**The gates:** every step exits 0 in 810 s (load average 2–3), with the same parity line on all four runs (293,366
rows) and the static-data advisory five times on each; coverage 606 of 606.

## 36. M5 part 3: biomechanics, and M5 complete (2026-12-04)

**What.** biomechanics.rs in both tiers: `center_of_mass`, `ground_reaction_force` and `_per_limb`,
`cost_of_transport`, `balance_margin`, `support_polygon`, `zero_moment_point` and `stability_margin`, with the private
`polygon_signed_area` and `point_to_segment_distance` that 1.2.0's margin calls. No new type: the slices are a pointer
and a count (an `&[f32]` a typed `*f32`, which the transform makes `*f64`), the hull's Vec goes into the caller's array
with its count as the Ok payload (ADR 002 row 7), and the ZMP's Option is a 1 / 0 return with out left as it was.

**The hull** is hisab 1.4's `convex_hull_2d` (Andrew's monotone chain), transcribed (D16): hisab 3.5.0's decides each
turn exactly, on f64 handles, which near collinear points is another hull than 1.2.0's rounded cross products. Three
things the transcription had to settle:
- **Non-finite points** (D11, ADR 002 row 11). A contact is dropped when its x or z, the ground-plane point the hull
  sorts, is NaN or ±∞; y never enters the hull, so a non-finite y is kept as 1.2.0 keeps it.
- **Ties.** On finite points the comparison is a total order, so any correct sort gives 1.2.0's hull, except for
  which of two points equal but for a zero's sign a vertex carries: 1.2.0's unstable sort leaves that unspecified. The
  port sorts stably (insertion-sorted runs of 16, then bottom-up merges: UPSTREAM(L11), with the controller's), so the
  first in input order is the vertex, and the model's sort (Python's, stable) agrees.
- **The chain's length.** Near the largest finite coordinates a difference overflows, a turn is `inf − inf` = NaN,
  and `NaN <= 0` pops nothing, so the chain keeps up to 2n − 1 points, as 1.2.0's does: three points at the largest
  power of two give four vertices in either precision. The first draft documented "a cap of n holds them all" and the
  harness passed cap n; the 49 drawn clouds near the maximum failed on that (at 0 ulp: the harness's aliased run read
  past the n it had written), and the contract now says 2n − 1.

**Rows**, class A, both tiers (the corpus is 302,162):

| Rows | per tier |
|---|---|
| `center_of_mass`: the tests' and bench's bodies, slices of different lengths, totals at 0, −0 and below, NaN and ±∞ masses and positions, overflow, 140 drawn bodies of up to 24 | 171 |
| `ground_reaction_force` over a grid of masses, gravities and duty factors with ±0, NaN, ±∞, subnormals and the maximum | 648 |
| `ground_reaction_force_per_limb`, the same at 0, 1–6, 255, 256, 1,000, −1, −255 and i64::MAX limbs | 768 |
| `cost_of_transport` over a grid, products that overflow and underflow to 0 | 504 |
| `balance_margin` over a 10³ grid of specials | 1,000 |
| `support_polygon`: 0–2 points, the tests' and bench's, collinear and duplicate runs, signed-zero ties both ways, points at the largest power of two and the subnormal scale, eight non-finite kinds at each of six positions, alone, paired and among others, and drawn clouds of 2–64 points at six scales | 286 |
| `zero_moment_point`: the tests' and bench's, the denominator at and either side of ±1e-8, ±0, NaN, ±∞, and 240 drawn | 272 |
| `stability_margin`: the tests' squares both ways at 18 points, 0–2 vertices, triangles both ways, degenerate and collinear polygons, a −0 area, NaN and ∞ vertices, an edge of 1e-12 (skipped) and one of 1e-9 (not) whose normals point out, and 110 drawn hulls of both windings at their vertex, an edge midpoint, the centroid and drawn points | 623 (f64 653) |
| `polygon_signed_area`, `point_to_segment_distance` | 11, 100 |

Every earlier row is unchanged and in its place: the regenerated digests differ only in the new `biomechanics.tsv` and
`modules.txt`, every earlier module's file byte-identical.

**It bites.** Twenty-seven mutations, one at a time, replaying the module's rows and the suite:

| Mutation | Rows that fail | Suite assertions that fail |
|---|---|---|
| center of mass: a zero total proceeds | 12 | 2 |
| center of mass: the lengths unchecked | 22 | 1 |
| center of mass: multiplied by 1 / total | 106 | 0 |
| force: a zero duty factor divides | 504 | 1 |
| force: a NaN duty factor divides | 252 | 1 |
| force: the u8 not saturated | 40 | 1 |
| force: g / (n·β) first | 120 | 0 |
| cost: a zero distance divides | 140 | 1 |
| balance: min's operands swapped | 8 | 0 |
| hull: a non-finite z kept | 53 | 3 |
| hull: collinear points kept (`<` for `<=`) | 512 | 15 |
| hull: the insertion's ties reversed | 25 | 2 |
| hull: the merge's ties taking the right run | 3 | 0 |
| hull: sorted on y first | 281 | 2 |
| hull: `lower_len` without its + 1 | 407 | 13 |
| hull: the last point not popped | 528 | 16 |
| ZMP: \|d\| = 1e-8 counted as free fall | 8 | 0 |
| ZMP: the sign of d tested, not its size | 217 | 0 |
| ZMP: c.y·(a.x / d) | 41 | 0 |
| signed area: not halved | 16 | 0 |
| margin: a zero area taken as clockwise | 12 | 0 |
| margin: short normals not skipped | 4 | 0 |
| margin: the inside min's operands swapped | 58 | 0 |
| margin: outside measured by the edge lines | 229 | 1 |
| margin: the outside fold's operands swapped | — | — |
| segment: t unclamped | 302 | 2 |
| segment: no short-segment branch | 42 | 0 |

The outside fold's swap is equivalent: it folds segment distances, which are lengths (never −0), from +∞, and Rust's
min gives the same result for a NaN on either side. The skip of short normals first survived: an edge of zero length
gives 0/0 = NaN, which the min drops anyway, so only an edge strictly between 0 and 1e-10 tells; rows with an edge of
1e-12 and one of 1e-9, each with its normal pointing out of the polygon (inside for one, outside for the other), now
catch it. The merge's ties are the one hull mutation the suite misses: its clouds are at most 16 points but for the
1,000-point parabola, which has no ties; the drawn clouds of 24 to 64 points with signed zeros catch it.

**Tests.** `tests/biomechanics.tcyr` ports biomechanics.rs's 19 tests and integration.rs's `full_body_assembly` and
`biomechanics_edge_cases`: 82 assertions per tier, with a short caller array (the count still the hull's, nothing
past cap written), out aliasing the contacts, the scratch given back, a 1,000-point hull in a scrambled order (every
point of z = x² a vertex, in order: the sort's merges), both orders of a signed-zero tie, a NaN height kept, the
overflowing hull's four vertices from three points, the ZMP's out untouched in free fall, and +∞ for a polygon whose
edges all lack a normal. The Rust test ledger stands at 215 of 244; surface parity 8 of 8 for biomechanics.

**Benches**, under outside load (another session held most of the 16 cores; `fk_biped_20` alongside at 10.2 µs, 2.4×
its quiet figure, in the f32 tier and 14.2 µs in the f64 one): `center_of_mass_100` 4,451 ns, `ground_reaction_force`
35, `support_polygon_4` 1,353, `zero_moment_point` 32, `stability_margin` 497, `balance_margin_1d` 19 (f64: 4,871, 40,
2,734, 41, 601, 23), against Rust's 138, 1, 45, 14, 14 and 1 ns; due to be taken again quiet. *(Taken again
quiet at M6 part 1, §37: 1,831, 13, 604, 14, 239, 9 ns; f64 1,829, 15, 842, 17, 233, 9.)*

**The gates:** every step exits 0 in 2,285 s under that load (load average 17–27), with the same parity line on all
four runs (302,162 rows) and the static-data advisory five times on each, only from rasayan's suites; coverage 622 of
622. M5 is complete: gait.rs's and biomechanics.rs's 52 tests, both integration tests of each, and all 11 benches.

## 37. M6 part 1: the bridges (2026-12-05)

**What.** bridge.rs in both tiers: the impetus conversions (`joint_to_constraint_torque`, `joint_to_damping_torque`,
`bone_to_box_inertia`, `bone_to_cylinder_inertia`, `muscle_to_joint_torque`, `body_to_limb_force`,
`grf_to_force_vector`), the ushma ones (`muscle_power_to_heat`, `body_mass_to_bmr`, `body_surface_area`,
`skin_radiation_loss`, `muscle_activation_heat`) and the dravya ones (`bone_density_to_youngs_modulus`,
`bone_density_to_yield_strength`, `muscle_force_to_tendon_stress`). No type, so no text, and no event: each is a pure
function of primitives.

**An f64 island.** 1.2.0 computes every bridge in f64 and returns f64, so `src/bridge.cyr` is written like allometry:
an f32 parameter is the tier's float, and a clamp or abs on it runs at that precision before `_shar_widen` (both are
exact, so the order only matters for reading the text the way Rust's does); the arithmetic calls the f64 tier's own
names (`_shar64_powi`, `_shar64_cr_pow`, `_shar64_of_int`, the generated `SHAR64_BRIDGE_*` constants), which the
transform never renames. The f64 tier is the same code with f64 parameters. Two shapes needed a decision:
- **`[f64; 3]` returns** (the two inertia diagonals, the force vector) go into out[0 … 2] of the caller's `*f64`, and
  the function returns 0 (ADR 002 row 22). Every input is a scalar, so out aliases nothing; the harness fills a fourth
  slot with 0xAB and fails a row that writes it.
- **The u8 limb count** of `body_to_limb_force` is an i64 saturated into 0 … 255, as biomechanics' per-limb force is
  (ADR 002 row 8): past 255 is 255 limbs, below 0 none, which returns 0.

**Order.** Each result is Rust's expression left to right, one binary64 rounding per operation: the torques negate
k first (`(−k × s) × θ`, so a zero angle or stiffness gives −0, as in 1.2.0), the cylinder is `(m / 12) × (3r² + h²)`,
Du Bois `(0.007184 × m^0.425) × h_cm^0.725`, Stefan-Boltzmann `((ε × σ) × A) × (Ts⁴ − Te⁴)`. `powi` is
`__powidf2`'s order (x·x; x·(x·x); (x·x)·(x·x)), which LLVM's constant expansion matches (§0.2), and `powf` kimiya's
correctly rounded `pow` (ADR 003). A guard such as `mass_kg <= 0.0` lets a NaN through, so a NaN input gives NaN where
1.2.0's does. The model (`gen.py`'s `br_*`) types each literal it uses by its text, and refuses a text that bridge.rs's
library code does not contain.

**Rows**, class A, both tiers (the corpus is 317,368), every result binary64:

| Rows | per tier |
|---|---|
| `joint_to_constraint_torque`, `joint_to_damping_torque`: the clamp's inputs (specials, 0.25, 0.75, 1.5, −0.25, 10⁻³⁰, the neighbours of 1) × angles (specials, ±0.1, 3, −π, 10³⁰, 10⁻³⁰), and 60 drawn | 660 each |
| `bone_to_box_inertia`: the tests' bones, each parameter over the specials with the others at the bench's, a 5⁴ grid of 1, −0, NaN, ∞ and the maximum, and 100 drawn | 806 |
| `bone_to_cylinder_inertia`: the same shape, a 5³ grid | 286 |
| `muscle_to_joint_torque`: a 25² grid of specials and the tests' values, 60 drawn | 685 |
| `body_to_limb_force`: 11 masses × 7 gravities × 14 limb counts (0–8, 255, 256, 1,000, −1, −255, i64's extremes) | 1,078 |
| `grf_to_force_vector`, `muscle_power_to_heat`: specials, the tests' values, 40 drawn | 64 each |
| `body_mass_to_bmr`: specials, the tests' and allometry's masses, 40 drawn | 66 |
| `body_surface_area`: 26 masses × 24 heights, 60 drawn | 684 |
| `skin_radiation_loss` (three f64 parameters in both tiers): 10 areas × 12² temperatures, with ±0, −1, NaN, ∞, the maximum, the least subnormal and 10⁸⁰ (whose fourth power overflows, so a difference is ∞ − ∞), 60 drawn | 1,500 |
| `muscle_activation_heat`: the clamp's inputs × forces, 60 drawn | 585 |
| `bone_density_to_youngs_modulus`, `bone_density_to_yield_strength`: specials, the tests' densities, 60 drawn, and in the f64 tier six more out to 10³⁰⁰ (the cube overflows) | 84 each (f64 90) |
| `muscle_force_to_tendon_stress`: 21 forces × 11 cross-sections (±0, −1, NaN, ∞, the maximum, subnormal and normal minima), 60 drawn | 291 |

All 15,206 were ok on the first run. Every earlier row is unchanged and in its place: the regenerated digests differ
only in the new `bridge.tsv` and `modules.txt`.

**It bites.** Twenty-seven mutations, one at a time, replaying the module's rows and the suite; every one is caught:

| Mutation | Rows that fail | Suite assertions that fail |
|---|---|---|
| constraint: negated last, `0 − (k × s × θ)` (a zero torque turns +0) | 230 | 1 |
| constraint: `−k × (s × θ)` | 40 | 0 |
| damping: k of 100 | 509 | 1 |
| the clamp removed | 1,405 | 2 |
| the clamp to 0 … 2 | 498 | 1 |
| abs removed | 616 | 2 |
| box: m × (1/12) | 95 | 0 |
| box: length along X (the axis bug 1.2.0's regression test names) | 692 | 3 |
| box: a fourth slot written | 1,612 | 1 |
| cylinder: (m × s) / 12 | 97 | 0 |
| cylinder: Iyy over 12 | 316 | 0 |
| cylinder: Izz = Iyy | 370 | 2 |
| limb: no saturation at 255 | 117 | 1 |
| limb: no saturation at 0 | 424 | 1 |
| limb: m × (g / n) | 97 | 0 |
| force vector: the force in x | 124 | 3 |
| BMR: a NaN mass gives 0 | 6 | 1 |
| Du Bois: the exponents swapped | 437 | 1 |
| Du Bois: k × (m^a × h^b) | 132 | 0 |
| Du Bois: `&&` for `||` in the guard | 442 | 0 |
| radiation: ε × (σ × A) | 62 | 0 |
| radiation: x·x·x·x left to right | 76 | 0 |
| radiation: distributed over the difference | 297 | 0 |
| activation: k × (a × F) | 59 | 0 |
| Young's modulus: ρ × 0.001 for ρ / 1000 | 16 | 0 |
| yield: the exponent 1.8 | 143 | 0 |
| tendon: `<` for `<=` in the guard | 84 | 1 |

A first draft of the signed-zero mutation, `0.0 − 100` for `−100`, could not be caught: it is exactly −100. The zero's
sign shows only where the negation comes after a product that can be +0, which the replacement does.

**Tests.** `tests/bridge.tcyr` ports bridge.rs's 19 tests: 43 assertions per tier, adding the limb count past 255 and
below 0, a NaN through each guard (mass, height, cross-section, skin temperature) and through the clamp, −0 kg and a
negative density giving 0, both torques' −0, the clamp at both ends, negative power and force, and the three-slot
writes. No integration test, bench or example of 1.2.0 calls a bridge. The Rust test ledger stands at 234 of 244;
surface parity 15 of 15 for bridge.

**Benches.** 1.2.0 has no bridge bench; `tests/bridge.bcyr` adds three Cyrius-only ones (minimum of three runs, quiet:
`fk_biped_20` alongside at 4.02–4.15 µs): `bridge_body_surface_area` 264 ns (two correctly rounded `pow` calls, about
130 ns each, as allometry's), `bridge_skin_radiation_loss` 26 and `bridge_bone_to_box_inertia` 36 (f64 263, 26, 36).

**Biomechanics, taken again quiet.** With the machine quiet (load average 0.2–0.6, `fk_biped_20` at 4.05–4.11 µs), M5
part 3's six benches read `center_of_mass_100` 1,831 ns, `ground_reaction_force` 13, `support_polygon_4` 604,
`zero_moment_point` 14, `stability_margin` 239 and `balance_margin_1d` 9 (f64: 1,829, 15, 842, 17, 233, 9), against
Rust's 138, 1, 45, 14, 14 and 1: 13× for the center of mass, the forces and the hull, 17× for the margin, level for the
ZMP. They replace the figures taken under load, which were 2.3–2.6× higher, as the control then predicted.

**The gates:** every step exits 0 in 951 s, one parity line (317,368 rows) on all four runs, the static-data advisory
five times on each, only from rasayan's suites; coverage 652 of 652. The first run failed only `cyrius audit`: the
suite's `main` had no doc comment. M6 part 2 (soorat) is next.

## 38. M6 part 2a: the soorat structures and their builders (2026-12-05)

**What.** integration/soorat.rs in both tiers, but for its text (part 2b): the eight structs, `SharBoneSegment`,
`SharJointViz`, `SharSkeletonVisualization`, `SharMuscleViz`, `SharMuscleOverlay`, `SharLimbTrack`,
`SharGaitCycleVisualization` and `SharBodyPlanVisualization`, with Rust's fields in Rust's order; the five builders
`from_skeleton`, `add_joints`, `from_muscles`, `from_gait` and `from_body_plan`; and for each owner `_new` (Rust's
struct literal), `_push_…` (Rust's `Vec::push` on the public field), the indexed queries, `_clone`, `_drop` and the
derived `_eq`. In `[lib]`, where 1.2.0 has the `soorat-compat` feature (D5).

**Shapes.**
- **`[f32; 3]`** is three consecutive fields, `start_x`, `start_y`, `start_z`, with the array's layout (ADR 002 row 23):
  struct fields cannot be arrays (UPSTREAM(L9), whose ledger row names this file). Part 2b's JSON and Debug write the
  array's form.
- **Owners** (row 5). The skeleton visualization, the overlay and the gait cycle visualization hold each `Vec` as an
  owned array and every text their records carry (bone names, `{:?}` names) in their arena; the body plan
  visualization owns its one text the same way. A record outside an owner borrows its text, and `_push_…` copies it in
  (a record of the owner itself may be pushed again).
- **Builders** (row 7) build into caller storage, a slice of joints or muscles as a pointer and a count; `add_joints`
  appends. `Err(SHAR_ERR_OUT_OF_MEMORY)` leaves the target as it was.
- **A value that is no enum member** (row 15), which Rust cannot pass, is refused before anything is built: a joint
  type with `InvalidJoint`, a muscle group with `ComputationError` (no ShariraError names a muscle), a gait type with
  `InvalidGait`, a body plan with `InvalidSkeleton` (as `allometric_skeleton` does).
- **Integers** (row 8): `push_joint`'s `dof` saturates into u8, the body plan literal's `limb_count` into u8 and
  `joint_count` into u16, and its bools read any nonzero value as true.
- **Equality** is the derived PartialEq: floats by IEEE `==` (±0 equal; a NaN equals nothing, so a structure holding
  one is not equal to itself), texts byte for byte, arrays element by element.

**The builders' arithmetic** is the vector layer's, in 1.2.0's order (D15): each segment is the bone's world matrix
applied to the origin and to `bone_direction × length` (`transform_point3`, then `Vec3 * f32`), and each attachment
the matrix applied to its offset; a bone with no transform gives the origin. `bone_direction` is asked only about bones
the builder is visiting, so its `unwrap_or(Vec3::Y)` fallback never runs, here as in 1.2.0. 1.2.0's `matrix()` returns
a copy; the builders read it in place (`_shar_world_transforms_matrix_ref`, new in `src/kinematics.cyr`), which gives
the same bits without the stdlib's byte-at-a-time copy of 64 or 128 bytes per bone and attachment.

**Rows**, class A, both tiers (the corpus is 319,112):

| Rows | per tier |
|---|---|
| `from_skeleton`: the kinematics cases (the tests' skeletons, drawn ones of every mode, the bench's chains of 1–100, allometric skeletons, rotated and NaN roots, drawn poses), every BodyPlan's allometric skeleton at 0.5, 70 and 5,000 kg, the tests' leg, the bench's 20 bones, and 59 skeletons over another's transforms (a bone dropped, or a stranger) | 254 |
| `add_joints`: two drawn sets of up to 5 per skeleton of 30 bones or fewer, every JointType, children with a transform, past the index, at 65535 and −1, and a type that is no member (6, −1, 99) | 372 |
| `from_muscles`: the bench's 19 flexors, the tests' quad, and up to 4 drawn muscles per skeleton (bones with no transform, NaN, ±∞ and −0 fields), a group that is no member in one set in eight | 186 |
| `from_gait`: the six presets, 40 drawn gaits of up to 8 offsets (NaN, ±∞, negative and huge durations and strides), and three types that are no member | 49 |
| `from_body_plan`: each member and −1, 8 and 9 | 11 |

Every builder row also clones its result and checks that the clone equals it exactly when it equals itself. All 1,744
were ok on the first run. Every earlier row is unchanged and in its place: the regenerated digests differ only in the
new `soorat.tsv` and `modules.txt`.

**It bites.** Twenty-seven mutations, one at a time, replaying the module's rows and the suite:

| Mutation | Rows that fail | Suite assertions that fail |
|---|---|---|
| segment: start and end swapped | 439 | 3 |
| segment: a bone with no transform ends at +Y | 92 | 1 |
| segment: scaled by the mass | 413 | 3 |
| segment: ending at the bone's own origin (1.1's parent-to-origin segments) | 439 | 3 |
| segment: the mass is the length | 448 | 1 |
| segment: a name byte short | 478 | 2 |
| segment: the fallback direction +X | — | — |
| joint: at the parent bone | 394 | 2 |
| joint: three degrees of freedom always | 484 | 1 |
| joint: refused as InvalidSkeleton | 118 | 1 |
| joint: refused mid-way, earlier markers kept | 79 | 1 |
| muscle: the origin on the insertion bone | 183 | 1 |
| muscle: offsets ignored (1.1's joint-to-joint muscles) | 113 | 2 |
| muscle: a bone with no transform gives the offset | 114 | 0 |
| muscle: the activation is the excitation | 244 | 0 |
| muscle: the maximum force is the rest length | 268 | 0 |
| muscle: refused as InvalidJoint | 35 | 1 |
| gait: the cycle's type | 78 | 2 |
| gait: the stride is the duration | 92 | 0 |
| gait: tracks indexed from 1 | 82 | 1 |
| body plan: swims as it flies | 6 | 1 |
| body plan: flags not read as bools | 0 | 1 |
| eq: floats by their bits | 0 | 2 |
| eq: texts compared over the shorter length | 0 | 1 |
| push_joint: dof not saturated | 0 | 1 |
| clone: joint markers not copied | 331 | 1 |
| gait clone: tracks not copied | 72 | 0 |

The fallback direction is the equivalent one: it can't be reached. The skeleton clone's joints first survived: no row
or test cloned a visualization with joint markers, and the `add_joints` rows and the suite now do.

**DCE.** A consumer of `[lib]` that runs FK and never calls soorat, built with `CYRIUS_DCE=1`: all 45 of
`src/soorat.cyr`'s functions are on the compiler's dead list, and the binary (528,120 bytes) is byte-identical to the
same consumer built from the commit before soorat existed. A consumer pays nothing for the structures it doesn't use,
as 1.2.0's feature gate promised.

**Tests.** `tests/soorat.tcyr` ports soorat.rs's tests but `body_plan_serializes` (part 2b): 79 assertions per tier,
adding refusals that leave their target as it was, a bone with no transform, an empty skeleton, add_joints appending and
refusing a call whole, records pushed by hand with their texts copied and their integers saturated, a clone outliving
its original, a gait visualization built by hand, equality on ±0, NaN and texts, and dropping twice. The Rust test
ledger stands at 243 of 244; surface parity 21 of 45 for soorat, the 24 JSON and Debug items listed for part 2b.

**Benches** (minimum of three runs, load average about 2: `fk_biped_20` alongside at 4.22–4.25 µs):
`soorat_skeleton_viz_20` 7,794 ns and `soorat_muscle_overlay_19` 4,688 (f64 8,534 and 5,774), against Rust's 840 and
671, 9.3× and 7.0×. Copying each matrix first, the two read 10,418 and 9,044 ns (f64 13,629 and 14,656); an A/B of
the attachment alone, both forms alternating over eight passes, gives 145 ns with the copy and 39 ns in place.

**The gates:** every step exits 0 in 964 s, one parity line (319,112 rows) on all four runs, the static-data advisory
five times on each, only from rasayan's suites; coverage 726 of 726. The first run failed two steps: the generated
layout tests had lines past 120 characters (soorat's long struct names; layout.py's wrapping now breaks after the call's
parenthesis when moving the last argument is not enough, every earlier line unchanged), and `push_track` was never run
(coverage 724 of 726; the suite now builds a gait visualization by hand). Part 2b, soorat's text, completes M6.

## 39. M6 part 2b: soorat's text, and M6 complete (2026-12-05)

**What.** The derived `Serialize`, `Deserialize` and `Debug` of soorat.rs's eight structures, in both tiers:
`shar_<type>_to_json`, `_from_json` and `_debug` for `BoneSegment`, `JointViz`, `SkeletonVisualization`, `MuscleViz`,
`MuscleOverlay`, `LimbTrack`, `GaitCycleVisualization` and `BodyPlanVisualization`. Their field names are
`src/soorat_shared.cyr`'s (shared by both tiers, so linking both defines each once); gen.py's model reads the same
names from soorat.rs's struct declarations, so a misspelling shows in the rows.

**Forms.**
- **Writers** follow serde_json: the fields in Rust's order, each `[f32; 3]` an array of three numbers (row 23),
  each Vec an array, a String escaped (bytes that are not UTF-8 written as U+FFFD, as `String::from_utf8_lossy`
  reads them), `u8` / `u16` / `usize` unsigned, bools `true` / `false`, a non-finite float `null`.
- **Readers** take serde's derive's two forms, a map by field name (unknown members skipped, every field once) or a
  sequence in field order, and refuse a missing or null field, an `[f32; 3]` that is not exactly three numbers, a
  String that is not UTF-8, an integer outside its Rust type (`dof` and `limb_count` past 255, `joint_count` past
  65535, a `limb_index` past 2⁶⁴ − 1), a fraction or a sign where an integer belongs, and a bool that is not one. A
  record's String is decoded into the caller's buffer (Rust's String, the caller's here; `BufferTooSmall` when it
  doesn't fit), as the bone's and the muscle's readers do; an owner is read into owned storage, every text copied into
  its arena, and a refused element refuses the whole. The target is left as it was on Err.
- **Debug** is the derive's, `{:?}` and `{:#?}`: an `[f32; 3]` a list (`[0.0, 0.5, 0.0]`), a String quoted and escaped
  as Rust's `{:?}` escapes it, each struct named as in Rust in both tiers.

**Rows**, class A, both tiers (the corpus is 321,910). The values are the builders' outputs on the tests' leg and the
bench's skeleton, the gait presets and every body plan, and drawn ones with ±0, NaN, ±∞, subnormals, the largest finite
float, integers at their edges and names with quotes, backslashes, controls, astral characters and bytes that are not
UTF-8. Each value is written (`json::…::to_json`), its Debug taken both ways (`Debug<…>`), and its text read in
twelve to seventeen forms (`json::…::from_json`): as written, its keys reversed, as a sequence, with an unknown member,
a field missing, one null, the first of the wrong kind, a short sequence, the type's own edges (above) and a name that
is not UTF-8. Of the 1,227 documents read per tier, about a third read and the rest are refused, each as the model
says.

| Rows | per tier |
|---|---|
| `json::…::to_json` (13, 11, 10, 12, 8, 7, 13 and 12 values) | 86 |
| `json::…::from_json` | 1,227 |
| `Debug<…>`, each `{:?}` and `{:#?}` | 86 |

All 2,798 were ok on the first run. The JSON and Debug modules' files grew only at their ends: generated without
soorat's rows, both match their committed digests.

**It bites.** Twenty-six mutations, one at a time, replaying the JSON and Debug rows, the suite and the fuzz
harness; every one is caught:

| Mutation | Rows that fail | Suite assertions that fail | Fuzz |
|---|---|---|---|
| segment json: the mass key misspelled | 39 | the suite stops | ok |
| segment json: start written from end | 32 | 1 | ok |
| [f32; 3] json: y twice | 97 | 2 | ok |
| segment read: start and end slots swapped | 141 | 2 | fails |
| segment read: an exact fit refused | 0 | 1 | ok |
| joint read: dof up to 256 | 17 | 2 | ok |
| joint json: dof one more | 33 | 1 | fails |
| joint debug: type name escaped as JSON | 3 | 0 | ok |
| skeleton read: joints from the bones list | 88 | the suite stops | ok |
| skeleton read: a refused segment skipped | 37 | 0 | ok |
| skeleton debug: segments a level shallower | 14 | 1 | ok |
| segment debug: coordinates a level shallower | 40 | 0 | ok |
| muscle read: activation and max force swapped | 130 | 0 | fails |
| muscle debug: the type misnamed | 36 | 0 | ok |
| overlay read: an empty list refused | 46 | 0 | ok |
| overlay json: no comma after the first | 5 | 0 | ok |
| track read: a u32 index | 27 | 2 | ok |
| track json: the index signed | 11 | 1 | ok |
| gait read: duration and speed swapped | 121 | 0 | ok |
| gait json: stride before duration | 26 | 0 | ok |
| gait debug: the tracks field misnamed | 26 | 0 | ok |
| body plan read: a u8 joint count | 48 | 0 | ok |
| body plan read: the flags swapped | 70 | 0 | ok |
| body plan json: swims as it flies | 10 | 0 | ok |
| body plan debug: flags as integers | 24 | 1 | ok |
| skeleton json: joints key misspelled | 20 | the suite stops | ok |

The exact-fit refusal is the one only the suite sees: the harness reads records into a 4 KiB buffer. The fuzz
harness's fixed-point check catches three on its own, each a reader or writer that moves a value between fields.

**The fuzz harness** now takes `[lib]`'s whole list and reads each of its 50,000 inputs as every soorat structure
(eight seeds added, in both forms): a reader answers Ok or one of the errors its contract allows, a record's reader
writes nothing past the room it was given (16 guard bytes), every value read writes JSON and both Debug forms that fit,
and its JSON read back writes the same text again. About 2,300 structures read per run, every contract kept.

**Tests.** `tests/soorat.tcyr` adds `body_plan_serializes`, the last of 1.2.0's 244 tests: **the Rust test ledger stands
at 244 of 244**. With it, 97 assertions per tier: the hexapod's text, its reading back and its Debug, a limb count past
u8 refused with out as it was, the leg's visualization round-tripping into storage of its own, its alternate Debug, a
refused marker refusing the whole, a name one byte too long for the caller's buffer and one that fits exactly, the
largest usize read and written back, a NaN's Debug and JSON. Surface parity 45 of 45 for soorat, every Rust public
item of 1.2.0 with its Cyrius name.

**The gates:** every step exits 0 in 954 s on the first run, one parity line (321,910 rows) on all four runs, the
static-data advisory five times on each, only from rasayan's suites; the fuzz harness reads 2,305 soorat structures;
coverage 774 of 774. M6 is complete: bridge.rs and soorat.rs whole, every test of 1.2.0 ported, and every benchmark
twinned. M7 releases the f32 tier as 2.0.0.

## 40. M7 part 1: the example and the skeleton fuzz (2026-12-05)

**The example.** `docs/examples/basic.cyr` is rust-old's `examples/basic.rs`, step for step: a three-bone leg
(pelvis, femur, tibia), the human knee, a quadriceps at 80% activation on the Hill model, at rest length and
shortening at 3 m/s, the human walk's speed and limb 0's phase at 0 s and 0.8 s, fatigue's endurance at 50% MVC, the
skeleton validated, the leg chain and a two-bone solve placing the foot 30 cm forward under a pole in front of the
knee, and the posed body's center of mass and knee. It takes the `[lib]` bundle, `dist/sharira.cyr`, as a consumer
does. Each f32 comes back as its bits in an i64 and is bound to a typed local; Rust's `{:.N}` is the library's exact
printer, since the stdlib's `fmt_float_buf` rounds the last digit differently (L17).

What it must print is `docs/examples/basic.expected`, which gen.py writes from the reference models (`example_basic`:
the skeleton's mass, the knee preset, `mu_force_at`, the gait's speed and phase, `fs_tte`, `ik_solve_two_bone`, FK and
the world center of mass, each formatted by `rust_fixed`), so `gen.py --check` keeps it current. It printed exactly
that on its first run:

```
Skeleton: human (3 bones, 23.0 kg)
Knee: Hinge, 1 DOF
Quadriceps force at rest length: 4000 N
Quadriceps force while shortening: 1273 N
Walk speed: 1.40 m/s
Limb phase at t=0.0: Stance
Limb phase at t=0.8: Swing
Endurance at 50% MVC: 126 s
Center of mass: [-0.057, 0.878, 0.073]
Knee after IK: [-0.100, 0.599, 0.334]
```

`scripts/example.sh` builds it warning-free and runs it on x86_64 ELF, aarch64 (qemu) and PE (wine), against the
file, in every gate run.

**The skeleton fuzz.** The fuzz harness now also reads every input as a bone table: eight bytes a bone, up to 24, each
giving an id (past 239: 65535), a parent (past 249: none; past 239: 65535), a length, a mass and a position from a
pool of ±0, ordinary values, NaN, both infinities, the largest and a subnormal f32, and huge and tiny ones, a rotation
(the identity, a quarter turn, an unnormalized one or NaN) and a name from the input's bytes. Each skeleton runs
through every query, FK at rest, the world center of mass, soorat's visualization, an IK chain between two of its ids
with both solvers, and its JSON and Debug. The contracts: the bone count is what was added; `chain_to_root` stops
within count + 1 on any parent cycle; FK and soorat give one entry per bone; validate answers Ok, InvalidSkeleton or
BoneNotFound; the solvers give their scratch back; and the JSON written reads back to the same text. All 50,000 keep
them. To see it bite, a cycle guard loosened by three fails 9,744 inputs, and an IK geometry that keeps its scratch
fails 1,995.

**The gates:** every step exits 0 in 968 s on the first run: the example identical to its expected output on ELF,
aarch64 and PE; one parity line (321,910 rows) on all four runs, the static-data advisory five times on each, only from
rasayan's suites; the fuzz harness's 50,000 skeletons and 2,305 soorat structures; coverage 774 of 774. Part 2 is the
class F (1) report.

## 41. M7 part 2: class F (1), 2.0.0 against Rust 1.2.0's own bits (2026-12-05)

The report itself is ADR 005's last section; this records how it is measured.

**One model, two sets of functions.** `scripts/oracle/class_f.py` imports gen.py and swaps, in place, the reference's
correctly rounded functions for glibc's (the tier's `exp` … `atan2`, mpfr_ref's binary32 and binary64 ones, `pow`) and
glam.py's scalar path for `glam_sse2.py`'s SSE2 forms (by `REPLACES`, routed by precision), then reruns every row
builder. 1.2.0's value of a row is thus the reference model's own formula, in its own order, with only those two
differences. *(2.2.0 adds three: 1.2.0's bone strength, the unknown members serde_json skips unread, and serde_json's
rounding of a number, which 2.0.0's figures had left out; ADR 005 has the corrected ones.)* The rows 1.2.0 has are the f32 tier's and its f64 islands'; the f64 tier's (a `…64` name, glam's `D`
types, the f64-only primitives) are left out.

**Inputs stay the reference's.** A builder that draws an input through a function under comparison (a unit
quaternion normalized, a rotation built from angles, a target placed from a chain's FK) would otherwise draw a
different input, and the row could not be compared. A swapped function therefore walks the stack, and while one of
gen.py's input-drawing helpers is on it (`sk_random`, `fk_root_draw`, `pose_draw_quat`, `unit_quat`, …), or a builder
calls `ik_geometry` itself to place targets, it computes the reference's value. Two of vecmath's inputs were drawn in
the builder's own body; they moved into named helpers (`gimbal_quat`, `near_pair`), every row unchanged (`gen.py
--check`). The first run, before this rule, left thousands of rows uncompared; the record has none.

**The record** is `scripts/oracle/class_f.expected`: a line per function with any row that differs (rows, equal, off
in float bits, the largest distance in ulps and in value, texts, flips) and every flip and text with its golden file
and line. `class_f.py --check` reproduces it in every gate run, in about 3.5 minutes. It names the glibc it was
recorded with (2.44), and a host with another one is not compared, since its misroundings may differ.

**The gates:** every step exits 0 in 1,138 s on the first run (the class F check is the new 3.5 minutes): the corpus
current, class F's record reproduced, the example identical on three targets, one parity line (321,910 rows) on all four
runs with the static-data advisory five times on each, only from rasayan's suites; the fuzz ok; coverage 774 of 774.
Part 3 is the release.

## 42. M7 part 3: the release, and M7 complete (2026-12-05)

**Docs.** The README, `docs/guides/getting-started.md` and `SECURITY.md` are rewritten for the Cyrius library, and two
are new: `docs/guides/migration-2.0.md` (what changes from 1.x) and `docs/architecture/overview.md`. Every function and
constant they name was checked against `src/`, and the README's quick start, wrapped in a `main` against
`dist/sharira.cyr`, builds warning-free and prints 9.0 kg, 4,000 N, 1,272 N while shortening and a 1.4 m/s walk, as the
example's models give.

**The 2.0.0 benchmark record.** Every bench of both tiers, three times on one core of a quiet machine (load average
1.0–1.3; one process busy on another core), `fk_biped_20` at 4.06–4.09 µs throughout. Each figure in
`docs/benchmarks-rust-v-cyrius.md` is now the minimum of those three: across the 35 twins the f32 tier takes a median
10.4× Rust's time, from level (`zero_moment_point`, 14 ns against 14) to 33× (`world_center_of_mass_100`, 2,646 ns
against 80). Biomechanics and the bridges read within 4 % of the figures their parts recorded quiet, and soorat 5 %
faster.

**Version.** `VERSION` is 2.0.0 and the bundles say so; the CHANGELOG's `[2.0.0] - 2026-12-05` section, opening with its
Breaking entry, is the release body `.github/workflows/release.yml` extracts, and that workflow checks `VERSION` against
the tag.

**The gates:** every step exits 0 in 1,197 s on the first run: the corpus current, class F's record reproduced, the
bundles current at 2.0.0, the example identical on three targets, one parity line (321,910 rows) on all four runs with
the static-data advisory five times on each, only from rasayan's suites; the fuzz ok; coverage 774 of 774. M7 is
complete: 2.0.0, the f32 tier, is ready to tag. M8 (2.1.0) ships the f64 tier.

## 43. M8 part 1: the f64 bundles, and both tiers in one program (2026-12-05)

**The bundles.** `cyrius.cyml` gains `[lib.f64]`, `[lib.bio64]` and `[lib.dual]` below a GENERATED line, written by
`scripts/gen_f64.py` from `[lib]` and `[lib.bio]`: a module added to `[lib]` reaches all three, and `--check` fails on
a stale manifest. `[lib.f64]` is `[lib]` with each f32-tier file replaced by its twin in `src/f64/` (the 16 modules and
the f64 layout helpers) and the shared files as they are; `[lib.bio64]` is `[lib.bio]` the same way; `[lib.dual]` is
`[lib]` and then the twins in the same order, 59 files with the shared ones once. `cyrius distlib` writes
`dist/sharira-f64.cyr`, `sharira-bio64.cyr` and `sharira-dual.cyr` (20,532, 20,849 and 31,108 lines; `[lib]`'s is
20,501), each with `[lib]`'s 11 stdlib leaves, and the bio64 bundle leaves rasayan's nine `ry_*` names to its consumer
as `[lib.bio]` does. `gen_f64.py --build` compiles the three (the dual one is new) and refuses any warning; only the
bio64 build prints the static-data advisory, since it includes rasayan's bundle as `[lib.bio]`'s suites do.

**Both tiers in one program.** `docs/examples/dual.cyr` takes `dist/sharira-dual.cyr` as a consumer does and computes
basic.rs's leg twice, in the f32 tier and then the f64 tier, printing each value as Rust's `{:?}` writes it. Its
expected text is gen.py's: the example's model is now `example_leg(T)`, run at each precision (`basic.expected` is
unchanged). `scripts/example.sh` checks both examples on x86_64 ELF, aarch64 and PE, and the dual one printed its
expected text on the first run on all three. The second block shows what the f64 tier carries: the endurance at 50 %
MVC is 125.657196 s in f32 and 125.65721414045308 s in f64, the knee after IK 0.59854376 m high against
0.5985436739181671; the skeleton's mass, the force at rest length and the walk speed print the same digits in both.

**DCE across the tiers.** `basic.cyr` built on `[lib.dual]` instead of `[lib]` compiles to the same instructions
(674,544 bytes, `objdump` identical); only the recorded `.text` size differs, by 8 bytes of trailing padding. A program
on `[lib.dual]` that calls one tier carries none of the other's code.

**Every Rust item in the f64 tier.** `scripts/surface_parity.py` now follows each of the 346 Rust public items' Cyrius
names into the f64 tier, with gen_f64.py's own rename. 269 reach `[lib.f64]` through a generated twin in the matching
`src/f64/` file (`shar64_*`, `Shar64*`, or an f32 constant's `SHAR64_` var). The other 77 are precision-free names in a
file both tiers share (the enums and their members, the error codes, logging, the body plans), and each is checked to
name no f32 in its definition. A removed twin, or an f32 in a shared signature, fails the check.

**The gates:** every step exits 0 in 1,214 s on the first run: the corpus current, class F's record reproduced, the
five bundles current, both examples identical to their expected text on ELF, aarch64 and PE, one parity line (321,910
rows, both tiers) on all four runs with the static-data advisory five times on each, only from rasayan's suites;
surface parity 0 missing; the fuzz ok; coverage 774 of 774. Part 2 is the class F (2) report and the precision guide.

## 44. M8 part 2a: class F (2), the f64 tier on the f32 tier's rows (2026-12-05)

The report is ADR 005's last section; this records how it is measured.

**No twin rows on the same inputs.** gen.py draws each tier's inputs at its own width, so the corpus's f64 rows are
not the f32 rows widened. To compare the tiers, `scripts/oracle/class_f2.py` writes a cross corpus under
`build/class_f2/root/tests/golden/`. It holds every f32-tier row of a function with an f64 twin, renamed to the twin
(`Muscle::force_at` to `Muscle64::force_at`, `Vec3::cross` to `DVec3::cross`, `f32::ln` to `f64::ln`), with each `g:`
input widened exactly to its `f:` token (a NaN keeps its sign and payload, quieted). JSON and Debug, the constants,
errors and logging are formats rather than computations, and stay out.

**The library replays it.** The parity harness gains a dump mode: with `SHARIRA_PARITY_DUMP` set, each row also prints
`D <TAB> handled <TAB> got tokens`, in golden order. class_f2 builds the harness as `cyrius test` would (with the test
stdlib), runs it in the cross corpus's directory, and pairs each dump line with its f32 row. Run over the real corpus,
the dump reproduces all 321,910 rows' outputs token for token, NaN payloads aside (which the harness compares as any
NaN). Every one of the 112,466 cross rows is replayed: no f64 handler refuses a widened input.

**Equal, off, flip.** An f32 output is equal when it is the f64 output rounded to binary32. Otherwise it is off by its
distance from that rounding in binary32 ulps, an f64 island's output in binary64 ulps. Any other difference (a count,
a flag, a phase, None for a pose, a different number of outputs) is a flip. Each flip gets a cause from checks the
script runs itself:
- `range`: a value whose square leaves binary32's normal range, or that is not finite;
- `phase`: a gait time within one binary32 ulp of a limb's touchdown, lift-off or cycle boundary, exactly, in
  fractions;
- `reach`: an IK verdict on a goal within 32 binary32 ulps of the f64 tier's own threshold. gen.py's IK builder is
  rerun with its solvers wrapped, which recovers each row's arguments (1,609 and 2,305 calls, one per row), and the
  f64 geometry and threshold are computed from them;
- `threshold`: the zero-moment point at |g + a.y| = 10⁻⁸.

Four flips are none of these, and ADR 005 explains them: `Pose::blend`'s identity threshold on three rows placed at
10⁻⁶, and a controller transition whose progress stops at 0.99999905 in f32 one frame before f64 reaches 1. Two checks
were tightened on the way. 2⁶⁴ itself overflows when squared, so the range test is ≥ 2⁶⁴. A limb whose offset is not
finite is skipped by the phase test, rather than the whole row (another limb of the same gait can be the one at its
boundary). The run takes about 15 s.

**The gates:** every step exits 0 in 1,223 s on the first run, class F (2)'s check the new 16 s: the corpus current,
both class F records reproduced, both examples identical on three targets, one parity line (321,910 rows) on all four
runs with the static-data advisory five times on each, only from rasayan's suites; surface parity 0 missing; the fuzz
ok; coverage 774 of 774. Part 2b takes P6 again on the library in both tiers and writes the precision guide.

## 45. M8 part 2b: probe P6 on the library, both tiers (2026-12-05)

ADR 005's P6 section holds the table; this records how the library is measured.

**The probe.** `scripts/probes/p6_drift.cyr` takes `dist/sharira-dual.cyr` and runs P6's cases through sharira's own
functions in both tiers:
- `shar_fatigue_state_update`, `shar_muscle_update_activation`, `shar_forward_kinematics`, `shar_quat_slerp` and
  `shar_solve_fabrik`, with their `shar64_` twins;
- the gait's `_shar_gait_limb_cycle_position` (1.2.0's private `limb_cycle_position`, behind `limb_phase` and
  `foot_placements`);
- for `slerp`'s norm, `_shar_quat_dot` and `_shar_sqrt`.

The inputs are binary64 values, rounded for the f32 tier with `_shar_narrow`, as the models round them.

**What is compared.** Each case prints one line: the end values' bits, and an FNV-1a digest of every step's state in
both tiers, each binary32 zero-extended and each binary64 as its bits. `p6_drift.py --lib` computes the same lines from
its models, using gen.py's model for FABRIK. All 38 lines agreed on the first run. `scripts/probes/run.sh` now builds
P6 on x86_64 ELF, aarch64 and PE and compares it there. It starts the models (45 s) in the background before it builds
the probes and waits for them before comparing, so the probe step still takes about 2 minutes.

**FABRIK's rounds.** `shar_solve_fabrik` returns no round count. Its `FABRIK converged` TRACE event carries the count
as `iteration`. For the FABRIK solves the probe raises sharira's level to TRACE and installs sakshi's emit hook, which
reads that field. gen.py's FABRIK model now records the rounds it ran in its `stats`. No golden row changes, and
`gen.py --check` is unchanged. The digest folds each solve's rounds and every slot of its pose.

**The FABRIK case.**
- **Chain:** benchmarks.rs's `build_skeleton(5)`, `from_skeleton(0, 4)` (free joints), root at the origin.
- **Targets:** 72, at radii 0.05, 0.15, 0.3, 0.45, 0.49 and 0.499 m, in 12 integer directions normalized in binary64.
  None lies along ±Y, the chain's rest line, where FABRIK has no side to bend to (§30).
- **Settings:** at most 1000 rounds; tolerances 10⁻³ to 10⁻⁸.

| Tolerance | Converged, f32 | Converged, f64 | Same rounds (of 72) | Most rounds apart |
|---|---|---|---|---|
| 10⁻³ | 72 | 72 | 72 | 0 |
| 10⁻⁴ | 72 | 72 | 72 | 0 |
| 10⁻⁵ | 72 | 72 | 71 | 1 |
| 10⁻⁶ | 72 | 72 | 61 | 3 |
| 10⁻⁷ | 60 | 60 | 59 | 5 |
| 10⁻⁸ | 47 | 60 | 26 | 22 |

- **The 12 targets at 0.499 m** need 893 to 901 rounds at 10⁻⁶ in both tiers, and more than 1000 below that: FABRIK's
  own slow approach near full reach.
- **The 13 f32 misses at 10⁻⁸** lie at 0.15 to 0.49 m. Over 1000 rounds, the f32 tier's error on them never falls
  below 1.1·10⁻⁸ to 3.7·10⁻⁸, about an ulp of the positions. This figure is from a scratch rerun of the model's
  passes; the gate does not check it.
- **"Same rounds"** counts a target that converges in neither tier as the same.

**The wrapped clock.** The gait line carries a third digest: the f32 tier at `fmod(t, duration)` (in binary64, which
is exact), rounded. The report's column for it gives 6.5·10⁻⁸ to 7.4·10⁻⁸ cycles at every time from 1 s to 10⁷ s.
The guide's example wraps with `f64_floor` instead, as the stdlib has no f64 remainder. A scratch check gave the same
maxima, to four digits, at every decade.

**The guide.** `docs/guides/precision.md` covers:
- what each tier is;
- when the f32 tier is enough and when to take the f64 tier, from P6's and class F (2)'s figures;
- the wrapped clock;
- both tiers in one program;
- what the tiers do not share bit for bit;
- the f64 tier's cost: 24 of the 35 benches within 10 %, slower where records double or `slerp` takes the correctly
  rounded `acos`, faster where a single transcendental dominates.

**The gates:** every step exits 0 in 1,555 s on the first run. The probe step takes 113 s with P6 in it: the models
run behind the builds, and P6's 38 lines are identical on all three targets. The corpus is current; both class F
records are reproduced; both examples are identical on three targets. There is one parity line (321,910 rows) on all
four runs, with the static-data advisory five times on each, only from rasayan's suites. Surface parity: 0 missing.
The fuzz is ok, and coverage is 774 of 774. Part 3 is the 2.1.0 release.

## 46. M8 part 3: the release, and M8 complete (2026-12-05)

**Docs.** The README, `docs/guides/getting-started.md`, `docs/guides/migration-2.0.md`,
`docs/architecture/overview.md`, `SECURITY.md`, `CONTRIBUTING.md` and the roadmap now cover the f64 tier and its three
bundles, and link the precision guide. The two snippets the guides gain were wrapped in a `main` on
`dist/sharira-dual.cyr`: getting-started's f64 skeleton and the precision guide's wrapped clock. Both build
warning-free; they print 10.0 kg and a phase.

**The release workflow** needs no change. Its assets are the source tarball (with `dist/`, so all five bundles), the
checksums and the binary. CI already checks the f64 tier: `gen_f64.py --check` and `--build`, and `distlib --check`
over all five bundles.

**The benchmarks** are not taken again. `src/` and every suite are unchanged since 2.0.0 (the M7 part 3 commit; only
`cyrius.cyml` gained the generated lists), and 2.0.0's record measured both tiers. Every gate run still builds and runs
every bench.

**Version.** `VERSION` is 2.1.0, and so are the five bundles; each changes only in its version line. The CHANGELOG's
`[2.1.0] - 2026-12-05` section is the release body `.github/workflows/release.yml` extracts.

**The gates:** every step exits 0 in 1,759 s on the first run.
- The corpus is current, and both class F records are reproduced.
- The five bundles are current at 2.1.0, and both examples are identical on three targets.
- There is one parity line (321,910 rows) on all four runs, with the static-data advisory five times on each, only
  from rasayan's suites.
- The probes are all ok, P6 included. Surface parity: 0 missing.
- The fuzz is ok, and coverage is 774 of 774.

M8 is complete: 2.1.0, the f64 tier, is ready to tag, and the port of the Rust crate 1.2.0 is complete.

## 47. P(-1) part 2a: the internal review, and the library's repairs (2026-12-05)

**The review.** Six reviewers each read one group cold: the foundation; the vector layer, skeleton, joints and poses;
kinematics, the body, scaling, the bridges and soorat; IK, the muscle and fatigue; gaits and biomechanics; and the
tooling, CI and user docs. Each was told what the gates already prove and asked for what they can't see. Each finding
came with a concrete scenario, and each was checked here before any repair:
- by rerunning the reviewer's probe;
- by reading the code;
- or by a test that fails on the old code.

The numerics, operation orders, scratch give-backs and event texts of every module matched 1.2.0; nothing rose above
a doc slip in those. The findings that matter:

| Finding | Severity | Where | What part 2a did |
|---|---|---|---|
| A bone record edited in place to an id or parent outside BoneId's range: `validate` reads it saturated, FK indexed by the raw value. An id of −3 wrote below FK's index (a freelist header word); a parent of −10¹¹ or an id of i64's maximum crashed it (two reviewers, independently) | high | kinematics | every reader of a stored BoneId saturates it, a negative parent None |
| The same reading elsewhere: IK's chain and the morphology took a parent of −2 or −3 as a real one; the JSON and Debug writers wrote ids their readers refuse; `get_bone`, `children`, `chain_to_root` and `bone_direction` compared raw stored values | low–medium | ik, morphology, skeleton, soorat, body, joint, muscle | the same reading; ADR 002 row 8 now states the rules |
| An f32-tier document full of numbers on a binary32 midpoint reads in O(N²): each number's text was found by a walk from the root and a scan from the first byte | high (untrusted input) | json | a number index per document, built once (O(N log N)) |
| `shar_body_set_pose(b, shar_body_pose(b))` empties the pose | low | body | keeps it, invalidates the caches |
| FK may read a root that lies in its own output after the output has grown | low | kinematics | the root is read first |
| `shar_log_try_init`'s once-only flag is a plain load and store | low | logging | compare-and-swap |
| Doc comments that misstate their code | low | ik, biomechanics, gait, pose, json | rewritten; ADR 002 row 11 amended (only a NaN breaks 1.2.0's hull sort; ±∞ is dropped by D11's choice) |

**The two readings of a BoneId** (ADR 002 row 8, as reviewed):
- **A stored value saturates.** This covers a bone's id and parent, a joint's bones and a muscle's bones, however
  they were written; a negative parent is None.
- **A query parameter outside 0 … 65535 names nothing.** 250 golden rows of `Pose::get_joint` with a negative id pin
  this reading, and it keeps every query bounds-safe.

One family of rows changes. `soorat::add_joints` drew joint children from the skeleton's ids, one past the index,
65535 and −1, and its model read the −1 raw (no transform, the origin). The model now saturates it, as the port does
(`gen.py`'s `bone_id_sat`, also in the body's joint reads, which no row reaches out of range). That changes 87 rows: 41
in the f32 tier and 46 in the f64. `--digests` rewrote soorat's digest. Class F (2) moves four `add_joints` rows from
equal to 1 ulp, because bone 0's position differs by an ulp between the tiers; its record is rewritten (ADR 005's
totals: 87,836 equal, 11,206 by 1 ulp).

**Tests**, each shown to fail on the code before it, in both tiers:

| Suite | What it pins | Against the old code |
|---|---|---|
| `tests/kinematics.tcyr`, `edited_ids` | ids of −3 and i64's maximum, parents of −10¹¹ and 70000, a root read from inside the transforms | fails, then SIGSEGV |
| `tests/skeleton.tcyr`, `edited` | lookups, chains and directions on edited records; the JSON writer's text reading back | 7 failures |
| `tests/ik.tcyr`, `chains_edited` | a parent of −2 is None | fails |
| `tests/morphology.tcyr`, `edited_parent` | a parent of −3 takes no parent's scale | fails |
| `tests/body.tcyr`, `ownership` | `set_pose` with the body's own pose keeps it | fails |
| `tests/pose.tcyr`, `many_midpoints` | 1,200 numbers whose text decides their rounding, read in one document, match each quaternion read alone | the index's correctness (no wall-clock assertion) |

The reviewer's 8,000-quaternion document of midpoints took 44.2 s before the index and takes 0.042 s after, with the
same values.

**Benchmarks.** Saturating through the shared helpers cost FK about 9 ns a bone, three calls at about 3 ns each, not the
compares. An A/B of the old and new `src/kinematics.cyr`, alternating four times on core 3, measured `fk_biped_20` at
4.22 → 4.39 µs and `fk_chain_100` at 20.68 → 21.64 µs (+4–5 %). With the saturations written out in FK's loops, the
same A/B reads 4.211 / 20.773 µs old against 4.205 / 20.661 µs new: level, within the runs' noise. The other readers
are off the hot paths.

**Left for later parts:**
- **Part 2b:** the tooling, gates, CI and guide findings.
  - A getting-started IK snippet uses its chain without checking that it was found.
  - `gen_f64.py` can pass a non-literal `f32_from` or a `#` inside a string unnoticed.
  - The gates' build and vet steps check a stub that includes nothing.
  - Six cross-checks pass as "unverified" without their sibling repos.
  - The manifest parse is fragile.
  - CI checks far less than the gates do.
  - The arena's and the scratch pool's growth.
- **Part 4:** the bit-identical speedups the reviewers measured, to be proven by A/B:
  - `_shar_f32_is_mid` about 3× cheaper as a bit test;
  - the passive force's constant e⁴ − 1;
  - `cos(0)` skipped at zero pennation;
  - a pose slot copied by words;
  - `foot_placements`' shared division;
  - the center of mass in locals;
  - soorat's O(n) directions;
  - `to_euler`'s seven products.
- **Test gaps:** out-of-memory paths need an allocation-failure hook.

**The gates:** every step exits 0 in 1,253 s.
- The corpus is current (321,910 rows, soorat's new digest), and both class F records are reproduced (class F (2)'s
  rewritten).
- Both examples are identical on three targets, and the probes are all ok.
- There is one parity line on all four runs, with the static-data advisory five times on each, only from rasayan's
  suites.
- Surface parity: 0 missing. The fuzz is ok, and coverage is 774 of 774.

The first run failed in two places:
- the soorat rows above;
- the audit's docs check: four suites' `main` had lost its doc line to the new tests inserted above it. The per-file
  gate step checks only `src/` and the examples; the audit covers `tests/`.

## 48. P(-1) part 2b: tooling, gates, CI and the guides (2026-12-05)

The tooling reviewer's findings (§47), each checked here, and what part 2b did:

| Finding | Severity | What part 2b did |
|---|---|---|
| The getting-started IK snippet uses and drops a chain it never checked was found; in the guide's own flow the chain cannot exist, so the drop frees whatever the stack holds (the reviewer's poison run caught it) | high | the leg gains a tibia; IK comes before the body takes the skeleton; the solves run only on `found == 1`; the guide's structures are dropped. The guide's six blocks, run in order as one program, build warning-free and run clean under `CYRIUS_POISON`: chain found, both solves `Ok(1)`, the JSON round trip 181 bytes |
| `gen_f64.py` passes forms it cannot carry: an `f32_from` of a variable or an expression, `_shar_cr_expf (x)` or `&_shar_cr_expf`, the kept `_shar_fmt_f32_*` and `_shar_f32_*` helpers and the shared `_SHAR_ACOS_APPROX_*` f32 globals, and the rest of a line after a `#` inside a string. Each compiles warning-free and leaves f32 code in the f64 tier | high (latent: nothing in the tree uses them) | `violations()` refuses the first three (the kept precision names from `precision_names`). `split_comment` honours strings, in the check and the transform. The self-test covers each, and the tree's generated output is unchanged |
| The manifest parse wanted `modules =` on the line after `[lib]` and stopped at the first `]`: a comment there emptied the f64 lists, and a `[D8]` in a comment cut `[lib]` to 13 modules. Both still passed `--check` and `--build` | medium | the section is read to the next header, with comments skipped, and a `[lib]` or `[lib.bio]` list that is empty or ends short of its last file (`layout_data.cyr`, `layout_bio_data.cyr`) is refused before anything is written. Checked against three broken manifests |
| The gates' build and vet steps ran on `src/main.cyr`, which included nothing (the same function count as an empty program) | medium | `src/main.cyr` takes `[lib]`'s list between markers that `gen_f64.py` writes and `--check` keeps current, and smoke-runs the library. The build compiles every module (2,699 functions) warning-free, and vet checks all 43 includes. A file including `dist/sharira.cyr` instead is refused by vet ("UNTRUST") |
| Six cross-checks print "unverified" and exit 0 when a sibling checkout is missing, so the gates passed without verifying | medium | `xrun` in `scripts/gates.sh` fails the step on "unverified"; CONTRIBUTING.md lists the four siblings |
| CI ran far less than the gates | medium | CI now adds the library's warning-free build with a smoke run and vet, the suites' warning-free rule with every suite counted, `cyrius audit`, the fuzz, class F (2)'s record, surface parity and the ledger. The aarch64 and PE runs, the examples and probes, class F (1) (which needs the host's glibc) and the sibling cross-checks remain the local gates' |
| `--build` let the large-static-data advisory through for `[lib.f64]` and `[lib.dual]`, which take no rasayan | low | allowed only on the rasayan build |
| The release took a tag with no CHANGELOG section, publishing "No changelog entry", and resolved its dependencies unlocked | low | it fails without the section; `cyrius deps --locked` |
| The fmt and lint loop skipped `tests/f64/*.bcyr`; the doc loop skipped every suite (the audit caught part 2a's undocumented `main`s, the loop did not) | low | both loops cover them |
| No gate compared the suite and bench counts with the files on disk | low | the test step requires all 41 suites, and the bench step all 31 benches |
| getting-started didn't say allometry's mass is an f64 (`f32_from(70.0)` there gives a skeleton of mass 0) | medium | it does, and so does the migration guide's literal rule |
| The migration guide's error name, the overview's "generated" `_shared` files, the guide's missing drops | low | corrected |
| `owned.cyr`: a name longer than a chunk became the open chunk, stranding the tail of the one before; a scratch slot that couldn't double gave up | low | the long name's chunk links behind the open one (a test in `tests/skeleton.tcyr`, failing on the old code); the slot retries the exact size |

**The gates:** every step exits 0 in 1,230 s.
- The build step now compiles the library: `build/sharira` is 516 KB against the stub's 412 KB, warning-free, and
  `vet` reports 43 deps, 0 untrusted.
- The six cross-checks verify against their siblings, all 41 suites and 31 benches run, and the per-file
  fmt/lint/doc loop has 0 failures.
- There is one parity line (321,910 rows) on all four runs, both class F records are reproduced, and both examples
  and every probe are identical on three targets.
- The fuzz is ok, and coverage is 774 of 774.

CI's new steps have not run yet; they run on the next push.

## 49. P(-1) part 4a: the bit-identical speedups (2026-12-05)

The speedups part 2a's reviewers measured (§47), each kept only when an A/B proves it. Each one computes the same bits
as before, and the parity line is unchanged: 321,910 rows, both tiers. The method:
- HEAD's copies of the changed files against the working tree's, each built into the same bench file;
- alternating, five passes (six or eight for a recheck) on core 3, comparing minima in ns per call;
- the f32 tier first, then the f64 tier's transformed twin.

| Change | Why the bits are the same | Bench (f32) | Before → after |
|---|---|---|---|
| `_shar_f32_is_mid` (`src/crf32.cyr`, every binary32 primitive's double-rounding guard) reads a binary32 midpoint off the f64's exponent and mantissa, where it rounded to binary32 and averaged the neighbours | a midpoint is the value whose bits below binary32's last place are exactly one half (a normal binary32 has 29 such bits, a subnormal more, by its exponent); `tests/crf32.tcyr`, a new shared suite, keeps the old test and compares the two over the special values, every constructed midpoint with its f64 neighbours, either sign, and 400,000 seeded patterns. A mutated mask fails 3 of its 5 assertions | `fatigue_time_to_exhaustion` (one `ln`) | 120 → 108 (−10.0 %) |
| the passive curve's e⁴ − 1 is `SHAR_MUSCLE_PASSIVE_DENOM`, which `gen.py` writes | the constant is the expression rounded as the code rounded it: f32(f32(eˣ at 4, correctly rounded) − 1) in the f32 tier, binary64's in the f64 tier | | |
| `force_at` skips `cos` at zero pennation (`Muscle::new`'s default) | cos(±0) is exactly 1; a NaN or any other angle still takes the call | `muscle_current_force` | 124 → 92 (−25.8 %) |
| | | `muscle_force_at_with_velocity` | 123 → 92 (−25.2 %) |
| | | `muscle_force_at_stretched` (new: 0.36 m, past rest length, so the passive curve runs, at −2 lengths/s) | 264 → 153 (−42.0 %) |
| a pose slot's rotation is copied by words (`_shar_copy_words`, `src/owned.cyr`), where the stdlib's `memcpy` copies bytes | a quaternion is 16 or 32 bytes, whole words; the same bytes land | `fk_chain_100_posed` (new: every joint set, so FK reads every slot) | 22,393 → 20,609 (−8.0 %) |
| `center_of_mass` accumulates in three locals, not through `vec3_scale` and `vec3_add` on a struct | each component's operations, operands and order are Vec3's: p.x · m, then com.x plus that, from +0, and the division by the total last | `center_of_mass_100` | 1,860 → 1,082 (−41.8 %) |
| `foot_placements` takes the cycle position time / duration and its checks once, not per limb; each limb takes `limb_cycle_position`'s last step inline; the swing height reuses the stance branch's fraction, and 0.05 · 4 is written 0.2 | the shared division has the same operands for every limb; swing means pos ≥ duty, where the branch above computed the same (pos − duty) / (1 − duty); 0.05 · 4 is exact in either width and gives the binary32 and binary64 nearest 0.2 | `foot_placements_4_limbs` | 575 → 504 (−12.3 %) |
| soorat's skeleton visualization builds every bone's child sum in one pass over scratch, where `bone_direction` scanned every bone per bone (1.2.0's quadratic shape); `bone_direction`'s tail is `_shar_bone_direction_finish`, shared by both | each sum starts at +0 and adds the same normalized offsets in storage order, keyed by the index `get_bone` finds for the parent's id; a new test in `tests/soorat.tcyr` compares every segment's bits with the scan on records edited in place (ids swapped, an id held twice, a missing and a negative parent, ids past 65535, an empty skeleton, the scratch given back). Two mutations fail 4 and 7 of its assertions | `soorat_skeleton_viz_20` | 8,110 → 5,812 (−28.3 %) |
| | | `soorat_skeleton_viz_100` (new: the same chain at 100 bones) | 105,361 → 38,373 (−63.6 %) |

The midpoint test measured alone, before the muscle's changes, took `muscle_current_force` 10.6 % and
`fatigue_time_to_exhaustion` 13.0 % lower; it is most of the f32 tier's gain on the muscle, which is why the f64
tier's is smaller there.

**The f64 tier** (ns):
- `muscle_current_force` 91 → 86 (−5.5 %), `force_at_with_velocity` 88 → 81 (−8.0 %), `force_at_stretched` 182 → 132
  (−27.5 %);
- `fatigue_time_to_exhaustion` 104 → 104: its primitives have no midpoint test;
- `fk_chain_100_posed` 24,706 → 21,085 (−14.7 %): its slot is 32 bytes, so the word copy saves more;
- `center_of_mass_100` 1,844 → 1,076 (−41.6 %);
- `foot_placements_4_limbs` 626 → 560 (−10.5 %), and `gait_controller_update` level at 6;
- `soorat_skeleton_viz_20` 9,161 → 6,825 (−25.5 %) and `_100` 107,398 → 40,683 (−62.1 %).

**Unchanged code that moved:** the rest-pose FK benches read −0.6 % and −1.5 %, the world center of mass −0.2 %, the
soorat overlay +1.7 % (f64 +1.3 %), all within the method's noise. `gait_controller_update` reads 7 against 6 ns in
every f32 run (level in the f64 tier), with the position step as a helper or inline: its code is untouched and follows `foot_placements` in
`src/gait.cyr`, so it moved in memory, and at a 6 ns call the timer's 1 ns step shows it. Part 4a's first form of the
gait change, a helper placed before `limb_phase`, took that function 7–10 % higher the same way; the inline form
leaves it level.

**Measured and not taken** (both reverted):
- `to_euler` computing only the seven matrix entries its extraction reads, each by `mat3_from_quat`'s expression:
  `Quat::to_euler` 462 → 465 ns (+0.6 %), `body_update_20` −0.2 %. The two or three `atan2` calls are the cost;
  `Quat::from_euler`, untouched, read +6.2 % from layout alone.
- The joint clamp's ∞ computed only when a bound is NaN: `ik_two_bone` −0.1 %, `ik_fabrik_5_bone` +1.2 %, the oriented
  FABRIK +1.4 %, `body_update_20` −1.3 %, all noise.

**The gates:** every step passes, in 1,188 s plus a rerun of the three steps that read `dist/`.
- One parity line (321,910 rows) on all four runs, and both class F records are reproduced.
- The suites are warning-free (42 of them, `tests/crf32.tcyr` the new one), and so are the benches.
- The fuzz is ok, coverage is 774 of 774, vet reports 43 deps with 0 untrusted, and surface parity has 0 missing.

The run's one failure was `distlib --check`: four of the five bundles predated the last soorat and gait edits. After
`cyrius distlib --all`, the check passes, and the examples and probes, which compile against the bundles, are
identical on all three targets.

## 50. P(-1) part 4b: the allocation hook and the out-of-memory sweeps (2026-12-05)

Part 2a's reviewers found every out-of-memory path documented but none tested: nothing could make an allocation fail.

**The gap.** The stdlib's harness, `fail_after_n_allocs(n)` (`lib/assert.cyr`), builds a `test_allocator` for code
that takes an `Allocator`. That allocator delegates to the global bump heap, whose `free` does nothing. sharira owns
its memory through the freelist (`fl_alloc` / `fl_free`, D8), whose blocks the harness can't reach, and the freelist
keeps no count of live blocks. The stand-in is UPSTREAM(L18); its draft is
`docs/development/issues/2026-12-05-freelist-has-no-allocation-failure-hook.md`, for the maintainer to file in cyrius.
No open or archived request there, nor any sibling's draft, asks for it.

**The hook** (`src/owned.cyr`):
- the 11 `fl_alloc` and 11 `fl_free` sites (owned 6 and 5, the JSON reader 3 and 5, skeleton's name join 1 and 1) call
  `_shar_alloc` / `_shar_free`;
- a suite turns the hook on (`_shar_alloc_track`) and arms a countdown (`_shar_alloc_fail_at(k, sticky)`): allocation
  k fails, once or with every later one;
- while on, the hook keeps an atomic count of live blocks;
- while off, it costs a call, a load and a branch per allocation and per free;
- a gate step refuses any other freelist call in `src/` (the hook's three are the only ones);
- `CLAUDE.md` carries the rule.

**The sweep** (`tests/oom_sweep.cyr`, included by each module's suite; it holds no float, so the f64 tier includes it
unchanged). A case runs its call with allocation 1 failing, then allocation 2, and so on, until a run makes fewer
allocations and succeeds. It then repeats with every allocation from k on failing. Each failed run must:
- return `SHAR_ERR_OUT_OF_MEMORY`;
- leave every scratch slot free;
- keep its doc's promise, by flags: out's bytes untouched (filled with a pattern first), no block kept (the live
  count), or the target unchanged (its JSON or Debug text before and after).

A one-shot failure may be recovered from (the scratch pool's retry at the size asked); an exhausted freelist may not.
A successful run is dropped, a mutated target rebuilt, and the sweep must end holding as many blocks as it began.

| Suite | Cases | What |
|---|---|---|
| skeleton | 7 | new; add_bone with the records full, and with a name needing a new arena chunk (the skeleton unchanged); clone; the skeleton's, a bone's and a BoneId's readers |
| pose | 5 | rest; clone; set_joint past its slots (the pose unchanged); blend; the reader |
| kinematics | 2 | the transforms' clone; FK growing empty transforms (unchanged contents) |
| body | 6 | new (the skeleton still the caller's); add_joint and add_muscle with the records full; clone; the first update; constrain_pose growing the pose |
| ik | 6 | the chain's new, from_skeleton and clone; solve_two_bone and solve_fabrik into an empty pose, FABRIK on 40 bones (the scratch's retry) and on 80 (an exhausted freelist first) |
| gait | 18 | the cycle's push (full) and clone; the gait's new (the cycle untouched), clone, two presets and blend; the controller's add (full: the controller and the gait unchanged), clone, both presets and current_gait mid-transition (scratch left empty); six readers |
| morphology | 8 | two presets; with_bone_scale (full); clone; random; apply_morphology; two readers |
| allometry | 4 | scale_skeleton; allometric_skeleton, a biped and a hexapod; the parameters' reader |
| soorat | 23 | each structure's builder, constructor, clone and reader; the four pushes and add_joints onto full records |
| vecmath, joint, muscle, fatigue, bioenergetics, preset | 15 | the remaining readers |
| biomechanics | 2 | the support polygon of 4,000 and 8,000 contacts: its only allocation is the scratch's growth |

That is 96 cases over 92 public functions, each in both tiers.

**What the sweep found:**
- `shar_forward_kinematics` documented its transforms as "unchanged" when they cannot grow. It reserves the matrices,
  then the index, so a failure at the index leaves the matrices' larger block in place. The contents are unchanged
  (the Debug text matches); the capacity is not. The room is freed at the drop and reused by the next call, so the
  docs of FK and of `shar_body_update` now say so, rather than adding a two-phase growth. Those two cases check the
  contents only.
- Every other promise held at every allocation, on both passes, in both tiers.

**Checking the checker.** Three mutations, each restored afterwards:
- `skeleton_clone` without its drop on the reserve's failure: note 6 (a block kept) at allocation 2 on both passes,
  and note 9 at the sweep's end;
- `pose_rest` writing out before it fails: note 5 at allocation 1;
- the first, earlier form of the driver caught the same leak.

**Static data.** The vendored tables put fatigue's, muscle's and skeleton's suites (both tiers) within a few hundred
bytes of the compiler's 128 KiB advisory, which the gates allow only on rasayan's suites. The driver's first form, with
two 256-byte tables and a label per case, put six suites over the line. The driver now keeps its state in one heap
block and prints numbered notes, and cases are numbered, each named in its suite's comments. The advisory is back to
the five rasayan lines, their sizes 48 bytes larger from the hook's globals.

**Cost**, an A/B of HEAD's owned, JSON and skeleton files against the hooked ones, six passes, minima in ns:

| Bench (f32) | Before → after |
|---|---|
| gait_blend | 371 → 375 (+1.1 %) |
| pose_blend_20 | 7,726 → 7,762 (+0.5 %) |
| allometric_skeleton_biped_70kg | 7,654 → 7,671 (+0.2 %) |
| apply_morphology_20 | 9,901 → 9,941 (+0.4 %) |
| soorat_skeleton_viz_20 / _100 | +0.4 % / +0.1 % |
| soorat_muscle_overlay_19 | 4,546 → 4,727 (+4.0 %) |

The overlay's call makes four hook calls. With the hook's bodies cut to a plain `fl_alloc` / `fl_free`, it still
reads +3.0 %, so most of it is code layout. A first form kept the live count always (an atomic add per allocation and
free) and cost `gait_blend` 4.1 %; the count is now kept only while a suite has the hook on.

**The gates:** every step exits 0, in 1,186 s.
- One parity line (321,910 rows) on all four runs, and both class F records are reproduced.
- The advisory prints five times on each target, all from rasayan's suites.
- The new hook step finds the hook's three calls and no other freelist call.
- The fuzz is ok, coverage is 774 of 774, vet reports 43 deps with 0 untrusted, and surface parity has 0 missing.

## 51. P(-1) part 4c: the 2.1.1 release (2026-12-06)

**The retake.** The release took the whole bench suite again: 143 benches, three passes on core 3, at the 2.0.0
record's clock (`fk_biped_20` 4.05–4.13 µs against 4.06–4.09). Every table in `docs/benchmarks-rust-v-cyrius.md` now
holds it.

**A regression it found.** A first pass, taken before any 4c change, put four skeleton queries 27–62 % above the 2.0.0
record:

| Bench (f32) | 2.0.0 record | First pass |
|---|---|---|
| `skeleton_children_100` | 417 | 676 |
| `skeleton_chain_to_root_100` | 1,359 | 1,888 |
| `skeleton_bone_direction_100` | 563 | 743 |
| `skeleton_get_bone_100` | 11 | 14 |

Part 2a's BoneId repair (ADR 002 row 8) reads every stored id and parent through `_shar_bone_id_sat` /
`_shar_bone_parent_sat`, a call per bone in these loops. Part 2a measured only FK, whose loop it had written out.

**The fix.** `get_bone`, `children`, `chain_to_root` and `bone_direction` now write the saturation out. `get_bone`
returns 0 at once for an id outside 0 … 65535, which its scan could never match. In `children` and `bone_direction`
the id is never negative, so a negative (None) parent can't match, and the comparison needs only the upper clamp. The
results are the same: the suites' edited-record tests pass in both tiers, and the corpus is 321,910 rows ok. An A/B
against the repair, six passes:

| Bench (f32) | Before → after |
|---|---|
| `skeleton_children_100` | 700 → 455 (−35 %) |
| `skeleton_bone_direction_100` | 775 → 537 (−31 %) |
| `skeleton_chain_to_root_100` | 1,951 → 1,505 (−23 %) |
| `skeleton_get_bone_100` | 14 → 12 (−14 %) |

What is left against 2.0.0: `chain_to_root` and `children` +6 % and `get_bone` +1 ns, while `bone_direction` is −9 %.

**Against tag 2.1.0, whole tree.** The rows that read 3–6 % over the record were checked by A/B:
- how: tag 2.1.0's tree, extracted read-only with `git archive`, against the working tree, four passes alternating
  per bench file;
- level: FK (f64 −0.9 % and −1.4 %), the body update (f64 +0.4 %), `gait_blend` (f64 +0.7 %) and the allometric
  skeleton (f64 +0.8 %). Their distance from the record was the other day's clock;
- `apply_morphology_20` +2.6 %: the same call pair per bone. Written out, it is 9,817 → 9,714 (−1.0 %, ten passes),
  and kept;
- `soorat_muscle_overlay_19` +5.7 % (f64 +4.1 %). Writing out its two saturations per muscle measured +0.6 %, and was
  reverted. §50 measured +3.0 % with the hook cut to a plain call. What remains is code layout in a call that does
  nothing differently.

**The rest of the release:** `VERSION` and the five bundles are 2.1.1, the README's and three guides' install snippets
take tag 2.1.1, the CHANGELOG's entries are its `[2.1.1]` section, and the roadmap lists 2.1.1 as completed.

**/tmp.** While this part ran, another session's temp filled the per-user /tmp quota, and cyrius compiles there, so
compiles failed at random. cyrius honours `TMPDIR`; with it pointed at `build/tmp` on disk, the benches, the A/Bs
and the gates ran without touching /tmp.

**The gates** (with `TMPDIR` on disk): every step exits 0, in 1,184 s.
- One parity line (321,910 rows) on all four runs, and both class F records are reproduced.
- The advisory prints five times on each target, all from rasayan's suites.
- The hook step finds its three calls; the fuzz is ok; coverage is 774 of 774; vet reports 43 deps, 0 untrusted;
  surface parity has 0 missing.

## 52. 2.1.2: the tables as `const` literals, for bhava (2026-12-08)

**Why.** bhava's Cyrius port takes sharira under its `physiology` feature, and its core plus sharira 2.1.1 held
137,480 B of static data on x86_64 ELF, 6,408 B over the compiler's 131,072 B advisory (bhava's survey of its
siblings). 67,712 B of that were sharira's read-only tables: kimiya's eight (53,152 B) and rustc's `<str as Debug>`
escape set (14,560 B), each a writable `var T: i64[N] = {…}`, which the advisory counts and dead-code elimination
keeps. kimiya 2.0.2 writes its tables as `const` string literals, which the compiler counts as no static data and
stores once however many renamed copies a program holds.

**What changed.**
- `scripts/vendor_crmath.py` vendors kimiya 2.0.2 and gathers its `const` items with its `var` items: 8 tables and 42
  scalars, 72 functions. Each `const` line is kimiya's byte for byte after the name (checked line by line). sharira's
  own code reads no kimiya table, so no `&` read changed outside the vendored functions.
- `scripts/vendor_str_debug.py` writes pravash 2.0.1's 1,820 words as one `const _SHAR_STR_DEBUG_ESC = "\xHH…";
  #skip-lint` line, little-endian, upper-case hex (kimiya's `mathx_tables.py` rule). The bytes decode to the same
  words. `_shar_debug_escapes` reads `load64(_SHAR_STR_DEBUG_ESC + 16 * mid)`. mastishk's `_MSK_STR_DEBUG_ESC`
  (pravash 2.0.1 too) holds the same words; its working-tree literal, compared on 2026-12-08, is byte-identical to
  sharira's, trailer included.
- `scripts/oracle/rustsrc.py` decodes the literal for the reference model.

**Static data**, a program that includes only `dist/sharira.cyr` (the manifest's stdlib) and calls
`shar_body_mass_to_bmr(70)`, read as `.bss`:

| Target | 2.1.1 | 2.1.2 |
|---|---|---|
| x86_64 ELF | 90,120 | 22,376 |
| aarch64 | 89,864 | 22,152 |

`.rodata` grows by the same bytes (ELF 368,497 → 436,218). Both print `0x40552ce6e3208e76`.

**Signaling NaNs.** kimiya 2.0.2's NaN branches return `x + x` (or `x + y`), so a signaling NaN comes back quiet, and
`pow(sNaN, ±0)` and `pow(+1, sNaN)` are NaN, not 1. On ELF, against 2.1.1's primitives: `_shar64_cr_pow(sNaN, 0)`
and `_shar64_cr_pow(1, sNaN)` were `0x3ff0000000000000`, now `0x7ff8000000000001`. `f32_to` quiets a binary32
signaling NaN when it widens (`0x7F800001` → `0x7ff8000020000000`), so the f32 tier's `_shar_cr_*f` never see one.
The one sharira result the change reaches is an `AllometricParams` predictor with a signaling-NaN exponent at exactly
1 kg (the exponents are f64 in both tiers): the coefficient before, NaN now. `tests/allometry.tcyr` pins both sides;
its signaling assertion fails against 2.1.1's primitives. The corpus has no such row: its `pow` NaN rows hold quiet
NaNs, and no other row with a signaling-NaN input had a non-NaN output that `pow` decides.

**Bit-identical, by A/B.** A probe draws seeded 64-bit and 32-bit patterns (raw words of every class, moderate
magnitudes, magnitudes near 1, and specials: ±0, ±∞, quiet and signaling NaNs, ±1, 2, ½, subnormals) and hashes every
result of the 24 binary64 entry points (`_shar_km_cr_exp`, `_ln`, `_pow`, `_sin`, `_cos`, `_sincos`, `_acos` and
`_atan2`, each with its `_fast` and `_acc` path; 200,000 draws each, 20,000 for an `_acc`) and the 8 binary32 shims
(`_shar_cr_*f`, 200,000 each): about 5 million calls a target. It is compiled twice, on tag 2.1.1's `src/` (`git
archive`) and on 2.1.2's, and run on x86_64 ELF, aarch64 (qemu) and PE (wine). Each entry point gets an FNV-1a hash
with every NaN read as the default quiet NaN, a hash of the raw bits and a NaN count.
- `pow` first differed NaN-blind, with 538, 585 and 50 more NaNs (`pow`, `_fast`, `_acc`): the draws that hit
  `pow(sNaN, ±0)` or `pow(+1, sNaN)`. With exactly those two cases set aside, the NaN-blind hashes and the NaN counts of
  all 32 entry points are 2.1.1's on all three targets.
- The raw-bit hashes differ where a NaN is involved, as kimiya 2.0.2 intends: a signaling argument comes back quiet,
  and where both operands of `pow` or `atan2` are NaN, `x + y` keeps the operand the target's rule picks. So 2.1.2's
  raw bits for those six entry points differ between targets; its NaN-blind hashes are the same on all three.

**The corpus.** `gen.py --check`: 35 files, 321,910 golden rows, 0 differences, so no golden value moved. The parity
harness passes all 321,910 rows on 2.1.2, and also when compiled on 2.1.1's `src/`.

**The advisory.** The bio suites, both layout tests and `[lib.bio]`'s benches no longer print it. The parity harness,
which takes both tiers, rasayan 2.0.1's bundle (its kimiya tables still `var`s) and its own data, still does: 176,568 B
on ELF (176,040 aarch64, 175,048 PE), from 244,328 at 2.1.1. So the gates count one advisory a target, where they
counted five.

**Two gate fixes on the way.** The first run failed `gen.py`, `class_f.py` and their dependents: the reference model
(`rustsrc.py`) parsed the escape table's `= {` array, and now decodes the literal. Then `upstream_ledger.py` failed
on six requests in sibling repos that the upstream had resolved and moved to `archived/` since 2.1.1 (ganita's L1
request, resolved in ganita 1.3.0 as an opt-in tier, and five bayan requests of L13 and L15, resolved in bayan
1.11.2). The ledger names their `archived/` paths; the rows stay open, since the pinned toolchain predates the fixes.

**The gates** (with `TMPDIR` on disk): every step exits 0, in 1,444 s (under load from two sibling gate runs):
`gen.py --check` 321,910 rows with 0 differences; one parity line (321,910 rows ok) on ELF, `--bounds`, PE and aarch64;
`cr_verify.py` all correctly rounded and identical on every target; both class F records reproduced; the examples and
probes identical on three targets; 0 warning lines; the static-data advisory once a target, from the parity harness
(five before); the fuzz ok; coverage 774 of 774; the upstream ledger 0 failures.

## 53. 2.2.0: the move to cyrius 6.7.24 (2026-12-24)

**What went, and what answers in its place** (port plan §10 has each request):

| Was sharira's | Is now | Since |
|---|---|---|
| `src/crmath.cyr`, `src/crmath_data.cyr` (kimiya's binary64 functions) and the narrowing in `src/crf32.cyr` | ganita's correctly rounded tier, both precisions | 6.7.19 |
| `src/fmtf.cyr` (selah's shortest text), the exact `{:.N}` in `src/logging.cyr` | `lib/float_text.cyr` | 6.7.23 |
| `src/json.cyr`'s pre-pass, its exponent rewrite, its comparison at a midpoint, its document-size guard | bayan's tree and `f32_parse_n` | 6.7.19, 6.7.23 |
| the exact remainders and `as u16` in `src/mathx.cyr` | `lib/math.cyr` | 6.7.21 |
| the gait controller's `total_cmp` key, the hull's stable merge sort | `f32_total_cmp`, `sort_stable_sized` | 6.7.21 |
| measured field offsets in `layout.py` | `offsetof` | 6.7.21 |

**The corpus.** 322,038 rows, from 321,910: 128 JSON rows are new. Two files' digests moved, and every other row is
2.1.2's:
- `json.tsv`: 106 reader rows went from read to refused. Each holds a string or a key that is not UTF-8 inside a member
  the type does not have. bayan 1.11.2, in cyrius 6.7.19, judges a document's strings where the pre-pass had let these
  through; RFC 8259 §8.1 requires UTF-8, and Rust's `from_str` cannot be given such a text;
- `bridge.tsv`: the bone strength's rows (ADR 002 row 24), a repair of sharira's own.

**The functions.** `cr_verify.py` in full, on what sharira calls: 11.9 million arguments a target, 0 misrounded, the
same bits on x86_64 ELF, aarch64 and PE.

**What is read, and what is not.** A document with a repeated key or 129 to 512 levels of nesting inside a member the
type does not have is read, as serde_json reads it, where 2.1.2 refused it. A number past binary64's range is read
there as well, as in 2.1.2. So `json_xcheck.py` maps two of rasayan's rows, a lone surrogate escape and a text that is
not UTF-8, where §11 had five. A text over 2 GiB answers out of memory. A tree of up to about 4 KiB is built on the
caller's stack, so most reads allocate nothing.

**Static data.** The program of §52, on `dist/sharira.cyr`, calling `shar_body_mass_to_bmr(70)`:

| Target | 2.1.2 | 2.2.0 |
|---|---|---|
| x86_64 ELF | 22,376 | 37,256 |
| aarch64 | 22,152 | 37,136 |
| x86_64 PE | not taken | 35,888 |

ganita's tables are initialized `var`s where kimiya's copy was string literals; a program that calls another library on
ganita holds them once. The parity harness holds 196,120 B on ELF (176,568 at 2.1.2) and is still the only program
here that prints the advisory. Since 6.7.21 the compiler prints a hint under it, how many of the bytes no code uses,
which differs between targets, so `gates.sh` leaves the hint out of its comparison of the targets as it does the
advisory.

**Formulas as expressions.** Since cyrius 6.7.23 a float stays in a register within an expression and goes through
memory at each `var`. The port had written one operation a statement. In `vecmath`, `muscle`, `fatigue`, `gait` and
`biomechanics` a local that was used once is now part of the expression that used it, 423 of them, with the grouping
the statements gave; loads, call results and values used twice are still locals. The corpus holds every row at 0 ulp.
Alone, in alternating runs of the same compiler (minimum of 5): `Mat4 * Mat4` 210 → 134 ns, `Quat * Vec3` 84 → 58,
`Quat * Quat` 74 → 55, `fk_chain_100` 34.8 → 24.4 µs, `fatigue_update` 177 → 126 ns.

**`#inline`, tried and not kept.** On the address helpers and the small vector functions, over the skeleton, pose,
kinematics, body, IK, vector, biomechanics and soorat benches (before the change above): the instructions fell by at
most 5.6 % (`vecmath`) and rose by 0.4 % (`pose`). The times, over 25 alternating runs, gave a geometric mean of 0.99:
FK 2 to 7 % faster, IK and the body update 5 to 9 % slower.

**`Mat4 * Mat4` on `f32v4`, again.** `p9_f32v4.bcyr` has a fifth form, typed `f32v4` locals that cyrius 6.7.23 keeps in
registers on x86. All five agree on 1,052,672 products. In ns a product, the range of the runs' minima:

| Form | At 6.7.18 (§17) | At 6.7.24 |
|---|---|---|
| scalar (`shar_mat4_mul`) | 105–108 | 92–116 |
| `f32v_mul` + `f32v_add` | 302–306 | 271–331 |
| `f32v_mul` + `f32v_fmadd` | 273–276 | 238–283 |
| 16 lanes | 714 | 292–521 |
| typed `f32v4` locals | — | 66–112 |

The host was busy, so the columns are not comparable with each other; within a run the typed form took 3 to 33 % less
than the scalar one. It was not taken (roadmap, Unscheduled).

**Speed, 2.1.2 against 2.2.0.** Every bench built twice, tag 2.1.2's tree by cyrius 6.7.18 and this one by 6.7.24, and
run in turn on one busy host, 12 rounds; the minimum of each. Over the 124 benches that are not a loop's own floor, 2.2.0
takes 0.60 of the time (geometric mean; f32 tier 0.60, f64 tier 0.61), and over the 35 that twin 1.2.0's, 0.57 in the
f32 tier and 0.59 in the f64 tier. None is slower. The rows are in `docs/benchmarks-rust-v-cyrius.md`.
