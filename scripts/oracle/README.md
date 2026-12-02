# scripts/oracle — sharira's reference: golden rows, generated data, and their checks

The reference is **accuracy** (ADR 001), at each value's own precision (D1, ADR 005): each golden value is its function
evaluated with every operation and every transcendental correctly rounded (MPFR), in binary32 for the f32 tier
(`g:` tokens) and binary64 for the f64 tier and the f32 tier's f64 islands (`f:` tokens), in the operation order of
sharira 1.2.0's source (glam 0.29.3's scalar path for 3D math, D15). `rust-old/` is the **functional spec**: these
tools read it as text and run no Rust. The parity harness (`tests/parity.tcyr`) replays every row against the Cyrius
port, the second implementation. Python 3 (stdlib only) and MPFR (`libmpfr.so.6`, through ctypes).

```sh
python3 -I -B scripts/oracle/gen.py --write .        # write tests/golden/ (never committed) and the generated files
python3 -I -B scripts/oracle/gen.py --check .        # regenerate in memory: golden digests and generated files agree
python3 -I -B scripts/oracle/gen.py --digests .      # rewrite digests.txt, after a reviewed change only
python3 -I -B scripts/oracle/mpfr_ref.py             # the MPFR binding's self-checks
python3 -I -B scripts/oracle/mpfr_ref.py --check .   # every class-C row against MPFR, at its precision
python3 -I -B scripts/vendor_crmath.py . --check     # src/crmath*.cyr against kimiya's 2.0.1 tag
python3 -I -B scripts/gen_f64.py . --check           # src/f64/ is the transform of the f32 tier
python3 -I -B scripts/gen_f64.py . --self-test       # the transform on its sample module
```

| File | What it is |
|---|---|
| `golden.py` | Format 1: the token codec and the file writer. jantu's (mastishk's, rasayan 2.0.1's), with the binary32 `g:` token and Rust's f32 Debug text for its notes |
| `mpfr_ref.py` | The MPFR binding: correctly rounded `exp`, `log`, `sin`, `cos`, `acos`, `atan2` and `pow` in binary64 and binary32 (`pow` used at binary64 only, by the f64 islands); the self-checks; `--check` |
| `rustsrc.py` | The spec's readers, from jantu's: `const` items evaluated at their own type's precision per tier (D9: rustc's literal rounding, through `mpfr_set_str`; an `f64` const stays binary64 in the f32 tier), names resolved within a fn or impl, `Type::NAME` paths and `u32::MAX`; the module paths (including `integration/`); every float literal for D9's double-rounding check |
| `gen.py` | The generator: each module's input vectors, accurate outputs in both tiers, and generated files |
| `digests.txt` | One sha256 per golden file (D2): `--check` requires the corpus to match it, on any host |

`glam.py` (glam 0.29.3's scalar operations, D15), `layout.py` (field offsets for the `_at` helpers), `libm_model.py`
(1.2.0's x86_64 bits for class F) and `cr_verify.py` (the dense MPFR sweep) join at M0 part 2b.

## Format 1

One row per call: `fn <TAB> class <TAB> inputs <TAB> outputs <TAB> note`.
- **Inputs and outputs** are space-separated typed tokens, or `-` when empty:
  - `g:<8 hex>` is an f32's bits (the f32 tier);
  - `f:<16 hex>` is an f64's bits (the f64 tier, and the f64 islands);
  - `i:<decimal>` is an integer;
  - `s:<pct>` is percent-encoded text;
  - `e:<Enum>.<Variant>` is an enum value;
  - `n:` is None;
  - `E:<Variant>` is an error;
  - `v:<len>` is a sequence.
- **The note** is for people; the harness ignores it.
- **Classes** follow port plan §6.1, in the ulps of the output's own precision:
  - A: exact;
  - B: arithmetic, ≤ 2 ulp, expected 0;
  - C: transcendental, 0 ulp;
  - D: iterative;
  - T: trajectory;
  - F: functional, measured, never gated.

## What's generated (M0 part 2a)

| Output | Rows / lines | What it is |
|---|---|---|
| `tests/golden/constants.tsv` | 21 | Every scalar const of the spec's library code, class A: the 9 f32 consts once per tier (`const`: binary32, `const64`: binary64), the 2 f64 consts of the bridges' island once (`const64`), and `kinematics::NO_SLOT` once (an integer). `gen.py` proves the coverage of all 12 `const` / `static` items |
| `tests/golden/math.tsv` | 17,325 | Each Rust float method the library calls, directly or inside glam (port plan §8.1), in both tiers (`f32::…`, `f64::…`): `abs`, `neg`, `is_finite`, `is_nan`, `min`, `max`, `clamp` (every literal bound pair of the spec's `.clamp` calls), `floor`, `ceil`, `rem_euclid`, `as_u16`, `from_int` (A); `sqrt`, `powi`, `to_radians`, `to_degrees` (B); `exp`, `ln`, `sin`, `cos`, `sin_cos`, `acos`, `atan2` (C, MPFR). Then the f64 islands' `f64::powf` (C) and the crossings `f32::as_f64`, `f64::as_f32` (A). Special values, sharira's ranges and seeded draws (xorshift64*): A 6,077, B 2,080, C 9,168 |
| `tests/golden/modules.txt` | 2 | The module list the harness reads |
| `src/constants.cyr` | 12 items | Every scalar const: an f32 one as a typed f32 global `SHAR_<MODULE>_<SCOPE>_<NAME>` and an f64 global `SHAR64_…`; an f64 one as `SHAR64_…` alone; an integer one as a shared `const SHAR_…`; under its Rust doc comment |
| `tests/parity_const.cyr` | — | The harness's `const` / `const64` dispatcher, one comparison per constant |

**D9's literal check:** before writing, `gen.py` checks every float literal of the spec's library code (388): none
rounds differently through binary64 (Cyrius's `f32_from(<literal>)`) than rustc's direct binary32 rounding, so none
needs a bit pattern.

Rust 1.100's semantics for `min`, `max`, `clamp`, `floor`, `ceil`, `rem_euclid`, `powi`, the degree conversions and
the casts are recorded in `docs/development/port-parity.md` §0, from rasayan's, mastishk's and jantu's probe 0 and
Rust 1.100.0's core source read as text; sharira's probe 0 reproduces them on this toolchain.
