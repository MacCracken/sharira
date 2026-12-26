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
python3 -I -B scripts/vendor_str_debug.py . --check  # src/str_debug_data.cyr against pravash's 2.0.1 tag
python3 -I -B scripts/gen_f64.py . --check           # src/f64/ and tests/f64/ are the transform of the f32 tier
python3 -I -B scripts/gen_f64.py . --self-test       # the transform on its sample module, and the shared names
python3 -I -B scripts/gen_f64.py . --build           # the f64 tier compiles, warning-free
python3 -I -B scripts/oracle/glam.py                 # glam's scalar path: self-checks at both precisions
python3 -I -B scripts/oracle/glam_sse2.py            # glam's SSE2 path (1.2.0 on x86_64, class F): self-checks
python3 -I -B scripts/oracle/layout.py --check .     # the three layout files and both layout tests are current
python3 -I -B scripts/oracle/layout.py --self-test . # the layout model against the compiler, on a sample
python3 -I -B scripts/oracle/libm_model.py --report .   # class F: where Rust 1.2.0's glibc bits differ (measured)
python3 -I -B scripts/oracle/cr_verify.py --quick    # the primitives sharira calls against MPFR, ELF + aarch64
```

| File | What it is |
|---|---|
| `golden.py` | Format 1: the token codec and the file writer. jantu's (mastishk's, rasayan 2.0.1's), with the binary32 `g:` token and Rust's f32 Debug text for its notes |
| `mpfr_ref.py` | The MPFR binding: correctly rounded `exp`, `log`, `sin`, `cos`, `acos`, `atan2` and `pow` in binary64 and binary32 (`pow` at binary64 for the f64 islands, at binary32 for allometry's limb offset); the self-checks; `--check` |
| `rustsrc.py` | The spec's readers, from jantu's: `const` items evaluated at their own type's precision per tier (D9: rustc's literal rounding, through `mpfr_set_str`; an `f64` const stays binary64 in the f32 tier), names resolved within a fn or impl, `Type::NAME` paths and `u32::MAX`; the module paths (including `integration/`); every float literal for D9's double-rounding check. From M1a part 1, mastishk's model of a String's text: `from_utf8_lossy`, and `debug_str` (Rust's `{:?}` of a str) on rustc's own escape set, read from the vendored `src/str_debug_data.cyr` |
| `gen.py` | The generator: each module's input vectors, accurate outputs in both tiers, and generated files |
| `debug_xcheck.py` | The Debug models against rustc's own text: pravash's recordings (`{:?}` of 2,565 f32s and 6,871 f64s, 49 structs in both forms) and selah's Display of 12,030 floats; 0 differences. Reads no Rust; "unverified" without the siblings |
| `json_xcheck.py` | The JSON models against serde_json itself, through what selah 1.0.1 (12,030 float texts), rasayan 2.0.1 (19,922 rows both ways) and pravash (20 unit variants) recorded when they ran Rust; 0 differences; 2 rows mapped, a lone surrogate escape and a text that is not UTF-8 in a member serde skips, which sharira refuses (ADR 004). Reads no Rust; "unverified" for a sibling not checked out |
| `logging_xcheck.py` | `SHARIRA_LOG`'s forms against Rust's own filter, through rasayan 2.0.1's committed rows (its generator compiled the same `EnvFilter` statement): a form the grammar reads must give Rust's level; a refused one is counted as falling back with Rust or as a divergence ADR 002 row 14 accepts. Reads no Rust and runs none; "unverified" without `../rasayan` |
| `digests.txt` | One sha256 per golden file (D2): `--check` requires the corpus to match it, on any host |
| `midpoints32.tsv` | Probe P3's list (input, committed): every binary32 argument of `exp`, `ln`, `sin`, `cos` and `acos` whose correctly rounded binary64 value is exactly a binary32 midpoint, found by walking all 2³² patterns (`scripts/probes/p3_midpoints.cyr`). `gen.py` checks each binary64 against MPFR, and each function's count, and makes every argument a class-C row (sin and cos arguments also a `sin_cos` row), so `crf32`'s tie-break is gated on every target |
| `glam.py` | glam 0.29.3's scalar path (D15), transcribed function by function with its file and line: Vec2/Vec3/Vec4, Quat (`from_axis_angle`, `from_rotation_*`, `from_euler` / `to_euler` XYZ, `from_mat3`, `mul_quat`, `mul_vec3`, `slerp` with `acos_approx`), Mat3 `from_quat`, Mat4 (`from_rotation_translation`, `mul_vec4`, `mul_mat4`, `transform_point3`); from M1b part 1 also `Vec3 * Vec3`, `Vec3 / f32`, `is_finite`, `Sum` (seeded with +0) and Vec2's `+`, `*`; every operation rounded at the precision `Prec` carries, transcendentals through its hooks (MPFR's correctly rounded, or glibc's for class F). glam's f64 `acos_approx` is the true `acos(clamp)`, so the f64 tier's `slerp` is glam's own. The SSE2 path is `glam_sse2.py`. `gen.py`'s `vecmath` module draws its rows from it (`Vec3::dot`, `DVec3::dot`) |
| `layout.py` | The struct layouts (packed, the guide's sizes): `src/layout_data.cyr` (`_shar_<type>_<field>_at`, `_shar_<type>_at`) for the f32 tier's structs, `src/f64/layout_data.cyr` for their twins once src/f64/ exists, `src/layout_shared_data.cyr` for the shared files' structs, and `tests/layout.tcyr` and `tests/f64/layout.tcyr`; `--self-test` proves the model against the compiler on a sample (probe 0's bone record, a mixed-width struct, their f64 twins) |
| `glam_sse2.py` | glam 0.29.3's SSE2 path (M1b part 3b), which sharira 1.2.0 runs on x86_64 for `Quat`, `Vec4` and `Mat4`: the lanes of `src/sse2.rs` and `src/f32/sse2/{vec4,vec3a,quat,mat4}.rs` transcribed for every function 1.2.0's calls reach (`dot4`, Vec4 `normalize`, rtm's `mul_quat`, `mul_vec3a`, `slerp` with `m128_sin`, the Mat4 products), with `REPLACES` naming the glam.py functions it stands in for. Class F's model of the operation order, never a reference; `scripts/probes/p4_sse2.py` measures each operation's disagreement rate over P4's inputs |
| `libm_model.py` | Rust 1.2.0's x86_64 bits: glibc's `expf` / `logf` / `sinf` / `cosf` / `acosf` / `atan2f` and `pow` through ctypes, as callables and as glam.py hooks; `--report` measures where they differ from the reference on the corpus (class F, never gated) |
| `cr_verify.py` | The dense MPFR sweep of the primitives sharira calls (`crf32`'s, the stdlib's ganita under them), binary64 and the binary32 narrowing, on x86_64 ELF, aarch64 (qemu) and PE (wine); `--quick` for routine runs |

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

## What's generated (M0 part 2)

| Output | Rows / lines | What it is |
|---|---|---|
| `tests/golden/constants.tsv` | 21 | Every scalar const of the spec's library code, class A: the 9 f32 consts once per tier (`const`: binary32, `const64`: binary64), the 2 f64 consts of the bridges' island once (`const64`), and `kinematics::NO_SLOT` once (an integer). `gen.py` proves the coverage of all 12 `const` / `static` items |
| `tests/golden/math.tsv` | 18,172 | Each Rust float method the library calls, directly or inside glam (port plan §8.1), in both tiers (`f32::…`, `f64::…`): `abs`, `neg`, `is_finite`, `is_nan`, `min`, `max`, `clamp` (every literal bound pair of the spec's `.clamp` calls), `floor`, `ceil`, `rem_euclid`, `as_u16`, `from_int` (A); `sqrt`, `powi`, `to_radians`, `to_degrees` (B); `exp`, `ln`, `sin`, `cos`, `sin_cos`, `acos`, `atan2` (C, MPFR). Then the f64 islands' `f64::powf` (C), allometry's binary32 `f32::powf` (C), and the crossings `f32::as_f64`, `f64::as_f32` (A). Special values, sharira's ranges, seeded draws (xorshift64*) and probe P3's 22 binary32 midpoints (`midpoints32.tsv`, 34 rows): A 6,125, B 2,080, C 9,967 (the `clamp(-1.0, 1.0)` pair of ik.rs joined at M1a part 2, when `rustsrc.library_part` stopped dropping ik.rs) |
| `tests/golden/error.tsv` | 1,004 | `ShariraError` (M1a part 1), class A: each variant's message, read from its `#[error]` text (6); thiserror's Display, and the derived Debug `{:?}` and `{:#?}`, of every variant over 46 texts (the Rust test's `femur`, the library's kinds of message, and every escaping branch: 828); Rust's `{:?}` of a str over every branch of `impl Debug for str` and 120 seeded byte strings, ill-formed UTF-8 included (170). The texts include the six code points where rustc departs from a rule rebuilt from the category and Grapheme_Extend |
| `tests/golden/logging.tsv` | 140 | `logging::init` (M1a part 2), class A: the level `SHARIRA_LOG` gives sharira's events, unset and over 139 forms (rasayan's, in its order, renamed through mastishk's list); a refused form takes `warn`, noted. `gen.py` also checks the spec's events: 11 in 5 modules |
| `tests/golden/json.tsv` | 42,571 | serde_json's text (M1a part 3a) and serde's reads (part 3b), class A: 10,294 f32 and 15,130 f64 values (the spec's literals, specials and NaN payloads, every binade's first value and the binary32 / binary64 nearest every power of ten with their neighbours, integers about 2^24 and 2^53, seeded draws; both signs) through `rustsrc.json_float` (exact shortest digits, zmij's ties to even, serde_json's layout); u64 (9), bool (2) and String (79, every escape and every text branch) writers. The readers: f32 (9,235) and f64 (7,509) from every layout of those values' text and from texts on and beside binary32 midpoints, malformed numbers, range edges and integers; u32 and u64 (98 each), bool (12), String (105) |
| `tests/golden/debug.tsv` | 25,482 | Rust's Debug (M1a part 4), class A: `{:?}` of 10,294 f32 and 15,130 f64 values (the JSON sets) through `rustsrc.debug_float`, and 58 layout rows through `rustsrc.debug_render`, each `{:?}` then `{:#?}`: glam's `Vec3` and `Quat`, `BoneId`, `[f32; 3]`, `Vec<f32>`, `Vec<Vec3>`, `Bone` (a newtype, a String, an `Option`, f32s, a Vec3 and a Quat), and the f64 tier's `DVec3` and `Vec<f64>` |
| `tests/golden/modules.txt` | 6 | The module list the harness reads |
| `src/constants.cyr` | 12 items | Every scalar const: an f32 one as a typed f32 global `SHAR_<MODULE>_<SCOPE>_<NAME>` and an f64 global `SHAR64_…`; an f64 one as `SHAR64_…` alone; an integer one as a shared `const SHAR_…`; under its Rust doc comment |
| `tests/parity_const.cyr` | — | The harness's `const` / `const64` dispatcher, one comparison per constant |

**D9's literal check:** before writing, `gen.py` checks every float literal of the spec's library code (406): none
rounds differently through binary64 (Cyrius's `f32_from(<literal>)`) than rustc's direct binary32 rounding, so none
needs a bit pattern.

Rust 1.100's semantics for `min`, `max`, `clamp`, `floor`, `ceil`, `rem_euclid`, `powi`, the degree conversions and
the casts are recorded in `docs/development/port-parity.md` §0, from rasayan's, mastishk's and jantu's probe 0 and
Rust 1.100.0's core source read as text; sharira's probe P1 (`scripts/probes/p1_math.cyr`) reproduces them on this
toolchain.
