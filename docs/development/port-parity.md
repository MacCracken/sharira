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

**Probe:** `scripts/probes/p0_math.cyr` (`cyrius build scripts/probes/p0_math.cyr build/p0_math && ./build/p0_math`,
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
- **The corpus** then checks each function over thousands of arguments at 0 ulp (§2).
- **Still to come (M0 part 3, probe P3):**
  - the exhaustive midpoint enumeration over all 2³² inputs for the one-argument functions;
  - a dense sweep for `atan2f` and the f64 `pow`.

## 2. The golden corpus and the harness (M0 steps 5–7, 2026-12-02)

`python3 -I -B scripts/oracle/gen.py --write .` writes 17,346 rows:
- `constants`: 21, class A;
- `math`: 17,325, both tiers (A 6,077, B 2,080, C 9,168).

`gen.py --check` reproduces them against `scripts/oracle/digests.txt`. `mpfr_ref.py --check` re-evaluates all 9,168
class-C rows against MPFR 4.2.2, with 0 failed.

`cyrius test tests/parity.tcyr` on x86_64 ELF:

```
=== parity summary: 2 modules, 0 failing | rows: 17346 ok, 0 failed, 0 measured, 0 pending, 0 accepted (ADR 3: 0), 0 glibc-matching (failed) ===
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
