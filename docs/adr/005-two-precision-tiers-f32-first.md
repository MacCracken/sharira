# 005 — Two precision tiers, f32 first

**Status**: Accepted; probe P6's measurements appended (M0 part 3b, 2026-12-02)
**Date**: 2026-12-02

## Context

sharira 1.2.0 is f32 with f64 islands.
- Bones, joints, muscles, poses, gaits, fatigue and every glam vector, quaternion and matrix are f32.
- Allometry's power laws, the impetus / ushma / dravya bridges and the bioenergetics coupling compute in f64.

Its consumers kiran, bhava, soorat and jantu are f32. The Cyrius stack beside it is f64: hisab 3.5, rasayan 2.0,
impetus 2.0 and mastishk 2.0.

**What Cyrius 6.7.18's `f32` can do** (jantu's probes of 2026-12-02, and this port's own; port plan §0.3):
- **f32 is a first-class scalar:** locals, parameters, globals and packed 4-byte struct fields, with single-precision
  arithmetic and comparisons bit-identical to binary32.
- **Nested f32 structs pack:** a vector is 12 bytes, a quaternion 16, a bone record 52. glam's scalar `Quat * Quat`
  written in Cyrius f32 matched the Python binary32 model bit for bit.
- **Returns and constants:** `fn f(): f32` and `const K: f32` are refused; the bits returned in an `i64` and a typed
  global `var K: f32` work.
- **Silent conversions:** an f64 literal right of an f32 is read as its low 32 bits, with a compile-time warning; an
  f32 copied into an f64 keeps its bits silently.
- **Correctly rounded binary32** can be built from correctly rounded binary64 (soorat's `crf32.cyr`, ADR 003).
- **No generics over the precision:** generics refuse `f32` as a type argument, so one generic source cannot serve
  both precisions.

**Where f32 may cost 1.2.0 accuracy.** Probe P6 measures each candidate against the exact value in both tiers (port
plan §3.2):
- FK error along 100-bone chains;
- repeated `slerp` blends;
- long gait clocks (at t = 10⁶ s an f32 ulp is 0.0625 s, 6% of a 1 s stride);
- the fatigue compartments at small `dt`;
- muscle activation at large `dt`;
- FABRIK's convergence and iteration counts.

The maintainer's direction (for jantu, 2026-12-02, and accepted here as D1): "support both but lean into matching
rust for time being".

## Decision

1. **2.0.0 is the f32 tier** (`shar_*`, `Shar*`). It keeps 1.2.0's types, its f64 islands included.
   - Every f32 operation is rounded to binary32 and every f64 one to binary64.
   - Every transcendental is correctly rounded at its operand's precision.
   - It matches 1.2.0's bits wherever 1.2.0's libm rounded correctly and glam's scalar order applies (ADR 006).
   - It matches 1.2.0's JSON byte for byte (ADR 004) and its memory use.
   - **It keeps whatever f32 drift P6 finds**, as 1.2.0 has it.
2. **2.1.0 adds the f64 tier** (`shar64_*`, `Shar64*`): the same formulas in binary64 with correctly rounded
   primitives, and `slerp` on the correctly rounded `acos` (ADR 006).
3. **The f64 tier is generated, not written.** `scripts/gen_f64.py` transforms the hand-written f32 modules, tests and
   benches into `src/f64/` and their f64 twins.
   - It relies on the f32 conventions in `CLAUDE.md`: literals through `f32_from` or typed floats, results as bits
     in an `i64`, transcendentals through `_shar_cr_<fn>f`, widening only in the shims, and the f64 islands written as
     f64. *(As built, M2b part 1: the first island is allometry's `AllometricParams`. Its struct keeps f64 fields in
     both tiers and is renamed `Shar64AllometricParams` in the f64 tier like any tier struct; its code calls only
     names the transform keeps (`_shar64_cr_pow`, `SHAR64_*`), so both tiers compute the same binary64 values; and a
     preset's f64 literal is generated once, as `SHAR64_…`, for both.)*
   - Anything it cannot express is a hand-written function in its exception list. *(As built, M1b part 1: the one
     such case, glam's `acos_approx`, is a helper pair in `src/mathx.cyr`, which the transform reaches by renaming,
     so the list is empty; ADR 006 decision 4.)*
   - From M1, every gate run checks `gen_f64.py --check` and that the generated files compile; f64 golden rows are
     gated from M8.
4. **One Python model, two precisions**: `gen.py --prec 32` rounds every f32 operation to binary32 and uses MPFR at
   24 bits for f32 primitives; `--prec 64` uses binary64 and 53 bits throughout.
5. **Class F (measured, not gated)**: the f32 tier against 1.2.0's modelled bits (`libm_model.py`: glibc's functions
   and glam's SSE2 order), and the f64 tier against the f32 tier, with every discrete flip listed here at M8.
   *(As built, M1b part 3b: the SSE2 order is `glam_sse2.py`. Its first discrete flip is measured: on near-equal unit
   quaternions the SSE2 `dot` can land on the other side of `slerp`'s 1 − EPSILON test, so x86_64 1.2.0 takes the
   other branch; port-parity.md §16.)*
6. **Names and bundles**: enum members, error codes and integer constants are `SHAR_*`, shared. `[lib]` and
   `[lib.bio]` are the f32 tier; `[lib.f64]`, `[lib.bio64]` and `[lib.dual]` arrive with the f64 tier.

## Consequences

- **Positive**
  - Consumers keep 1.2.0's types, JSON and memory in 2.0.0, with correctly rounded results the same on every target.
  - Long-running consumers (impetus, simulation) get an f64 tier from the same source and the same proof.
- **Negative**
  - The f32 tier's public functions return bits in an `i64`; a consumer that binds one to an untyped or f64 variable
    reads garbage silently. The migration guide and every example bind `var r: f32`.
  - sharira owns a source transform and more bundles until Cyrius generics take `f32` (port plan L5).
  - The f32 tier keeps 1.2.0's f32 drift.
- **Neutral**
  - The model-change backlog (D11) moves to 2.2, after the f64 tier.
  - Probe P6 measured every candidate of port plan §3.2 in both tiers; its table is below ("What f32 costs").

## Alternatives considered

- **f64 only** (mastishk's D1). Rejected for now. It would match hisab 3.5 and rasayan 2.0, but it changes every
  type kiran and bhava exchange and breaks 1.x JSON compatibility.
- **f32 only.** Rejected: it leaves the drift with no way out.
- **Evaluating each f32 formula in f64 and rounding once** (soorat's method). Rejected for now: more accurate, but it
  departs from 1.2.0's bits on most rows; the f64 tier gives the extra accuracy.
- **Two hand-written tiers.** Rejected: it doubles every review, and the copies would drift.
- **Generic functions over the precision.** Not possible at 6.7.18 (`f32` is refused as a type argument); revisit if
  L5 ships.

## What f32 costs: probe P6 (M0 part 3b, 2026-12-02)

`scripts/probes/p6_drift.py` (Python and MPFR only) runs each candidate of port plan §3.2 from 1.2.0's source text
twice from the same inputs: every operation rounded to binary32 (the f32 tier, and 1.2.0) and to binary64 (the f64
tier). binary64's own error is about 2⁻²⁹ of binary32's, so the difference is binary32's error. A **stall** is a step
where the binary32 state does not move while the binary64 one does: the step's change fell below half an ulp of the
state.

| Candidate | Setting | binary32 against binary64 | Reading |
|---|---|---|---|
| `FatigueState::update` | demand 0.3, one hour, dt 1/60 s | max difference 5.0·10⁻⁴ in a pool; **103,698 of 216,000 steps stall**; MF at 1 h 0.817950 against 0.818048 | the worst case: about half the frames at 60 Hz move nothing, and MF settles 1.0·10⁻⁴ (0.012 %) low |
| | dt 1/30, 0.1, 1 s | 1.8·10⁻⁴, 1.1·10⁻⁵, 4.5·10⁻⁶; stalls 54,624, 17,491, 1,866 | the error falls with larger steps, which move more per step |
| | demand 0.8, dt 1/60 to 1 s | 9.7·10⁻⁵ down to 1.5·10⁻⁶; the same stalls and the same MF at 1 h | at saturation both demands reach the same equilibrium MF ≈ F / (F + R) |
| `Muscle::update_activation` | excitation 0 → 1 → 0, dt 1/240 to 0.1 s | ≤ 3.7·10⁻⁷ | negligible; at dt 1/240 binary32 stops one ulp below 1 (0.99999970) |
| `limb_cycle_position` | duration 0.6 s, offset 0.25 | phase error 3.9·10⁻⁷ cycles at 1 s, 9.7·10⁻⁴ at 10⁴ s (2.8 h), 6.6·10⁻³ at 10⁵ s, **5.9·10⁻² at 10⁶ s (11.6 days), 0.42 at 10⁷ s** | `time_s` is binary32: the phase is quantized to the time's ulp over the duration, as §3.2 predicted; past about a day of simulated time the gait visibly jitters |
| FK chain, 0.1 m bones | N = 5, 20, 100, 500 | tip error 2.5·10⁻⁸, 6.8·10⁻⁸, **2.5·10⁻⁶ m**, 5.0·10⁻⁵ m (2.5·10⁻⁷, 1.0·10⁻⁶ of the reach) | grows faster than linearly with N; harmless for skeletons (under 100 bones), visible only on long synthetic chains |
| `slerp` blending | `q = slerp(q, target, 0.1)` for 10⁴ frames, the target moving | the norm stays within 4.8·10⁻⁷ of 1 (binary64 6.7·10⁻¹⁶); both converge exactly | no drift: each slerp renormalizes |

FABRIK's convergence in binary32 is measured at M3, with the IK model.

**What the f32 tier does with this.** Nothing: it keeps 1.2.0's behaviour, stalls included, because its contract is
1.2.0's (Decision 1). The two findings a consumer can feel are the fatigue model at 60 Hz (MF settles 0.012 % low, and
half the frames advance nothing) and the gait clock past a day of simulated time. Both are 1.2.0's own behaviour. The
f64 tier removes both: binary64's ulp at 10⁶ s is 1.2·10⁻¹⁰ s. The precision guide (M8, `docs/guides/precision.md`)
points long-running consumers there, and a consumer on the f32 tier can wrap its clock (pass `time_s` modulo a
multiple of the cycle) without leaving 1.2.0's API.
