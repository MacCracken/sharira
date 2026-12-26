# 005 — Two precision tiers, f32 first

**Status**: Accepted; probe P6's measurements appended (M0 part 3b, 2026-12-02); the class F (1) report appended
(M7 part 2, 2026-12-05); the class F (2) report appended (M8 part 2a, 2026-12-05); P6 taken again on the library in
both tiers, with FABRIK (M8 part 2b, 2026-12-05); the language facts and class F (1) brought to sharira 2.2.0
(2026-12-24)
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

*(2026-12-24, cyrius 6.7.24: `f32` is a return type, a constant's type and a generic's argument; a float literal beside
an f32 is read at f32's precision; and an f32 assigned to an f64 is widened. The rest stands, and an f32 beside an f64
variable or an integer still reads its low 32 bits, with a warning.)*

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
   - It matches 1.2.0's bits wherever 1.2.0's libm rounded correctly and glam's scalar order applies (ADR 006). *(As
     measured below: and wherever serde_json rounded the numbers it read correctly.)*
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
   other branch; port-parity.md §16.)* *(As built, M7 part 2: `scripts/oracle/class_f.py` measures every row of the
   corpus that 1.2.0 has, below.)* *(As built, M8 part 2a: `scripts/oracle/class_f2.py` replays every f32-tier row
   of the corpus through the f64 tier, below.)*
6. **Names and bundles**: enum members, error codes and integer constants are `SHAR_*`, shared. `[lib]` and
   `[lib.bio]` are the f32 tier; `[lib.f64]`, `[lib.bio64]` and `[lib.dual]` arrive with the f64 tier. *(As built, M8
   part 1: `gen_f64.py` writes the three lists from `[lib]` and `[lib.bio]`.)*

## Consequences

- **Positive**
  - Consumers keep 1.2.0's types, JSON and memory in 2.0.0, with correctly rounded results the same on every target.
  - Long-running consumers (impetus, simulation) get an f64 tier from the same source and the same proof.
- **Negative**
  - The f32 tier's public functions return bits in an `i64`; a consumer that binds one to an untyped or f64 variable
    reads garbage silently. The migration guide and every example bind `var r: f32`.
  - sharira owns a source transform and more bundles until Cyrius generics take `f32` (port plan L5). *(They do since
    6.7.21. The transform stays: a generic's instance has the source's one name, so `shar_*` and `shar64_*` would still
    have to be written out, and its struct and error types with them.)*
  - The f32 tier keeps 1.2.0's f32 drift.
- **Neutral**
  - The model-change backlog (D11) moves to 2.2, after the f64 tier. *(2.3, since 2.2.0 is the move to cyrius
    6.7.24.)*
  - Probe P6 measured every candidate of port plan §3.2 in both tiers, on the models at M0 and on the library at M8;
    its table is below ("What f32 costs").

## Alternatives considered

- **f64 only** (mastishk's D1). Rejected for now. It would match hisab 3.5 and rasayan 2.0, but it changes every
  type kiran and bhava exchange and breaks 1.x JSON compatibility.
- **f32 only.** Rejected: it leaves the drift with no way out.
- **Evaluating each f32 formula in f64 and rounding once** (soorat's method). Rejected for now: more accurate, but it
  departs from 1.2.0's bits on most rows; the f64 tier gives the extra accuracy.
- **Two hand-written tiers.** Rejected: it doubles every review, and the copies would drift.
- **Generic functions over the precision.** Not possible at 6.7.18 (`f32` is refused as a type argument); revisit if
  L5 ships.

## What f32 costs: probe P6 (M0 part 3b, 2026-12-02; on the library, M8 part 2b, 2026-12-05)

`scripts/probes/p6_drift.py` (Python and MPFR only) runs each candidate of port plan §3.2 from 1.2.0's source text
twice from the same inputs: every operation rounded to binary32 (the f32 tier, and 1.2.0) and to binary64 (the f64
tier). binary64's own error is about 2⁻²⁹ of binary32's, so the difference is binary32's error. A **stall** is a step
where the binary32 state does not move while the binary64 one does: the step's change fell below half an ulp of the
state.

**On the library (M8 part 2b).** `scripts/probes/p6_drift.cyr` runs the same cases on sharira's own functions, both
tiers in one program on `[lib.dual]`: `shar_fatigue_state_update`, `shar_muscle_update_activation`, the gait's cycle
position (behind `shar_gait_limb_phase`), `shar_forward_kinematics`, `shar_quat_slerp` and `shar_solve_fabrik`, each
with its `shar64_` twin. It prints each case's end values as bits, with a digest of every step's state in both tiers,
and `p6_drift.py --lib` prints the same 38 lines from its models. They are identical on x86_64 ELF, aarch64 and PE,
and `scripts/probes/run.sh` compares them in every gate run, so every figure below is the library's, in both tiers.
Part 2b also added the FABRIK row, which M3 had not measured this way, and two gait figures: the f64 tier's, and the
f32 tier's with its clock wrapped.

| Candidate | Setting | binary32 against binary64 | Reading |
|---|---|---|---|
| `FatigueState::update` | demand 0.3, one hour, dt 1/60 s | max difference 5.0·10⁻⁴ in a pool; **103,698 of 216,000 steps stall**; MF at 1 h 0.817950 against 0.818048 | the worst case: about half the frames at 60 Hz move nothing, and MF settles 1.0·10⁻⁴ (0.012 %) low |
| | dt 1/30, 0.1, 1 s | 1.8·10⁻⁴, 1.1·10⁻⁵, 4.5·10⁻⁶; stalls 54,624, 17,491, 1,866 | the error falls with larger steps, which move more per step |
| | demand 0.8, dt 1/60 to 1 s | 9.7·10⁻⁵ down to 1.5·10⁻⁶; the same stalls and the same MF at 1 h | at saturation both demands reach the same equilibrium MF ≈ F / (F + R) |
| `Muscle::update_activation` | excitation 0 → 1 → 0, dt 1/240 to 0.1 s | ≤ 3.7·10⁻⁷ | negligible; at dt 1/240 binary32 stops one ulp below 1 (0.99999970) |
| `limb_cycle_position` | duration 0.6 s, offset 0.25 | f32 tier: phase error 3.9·10⁻⁷ cycles at 1 s, 9.7·10⁻⁴ at 10⁴ s (2.8 h), 6.6·10⁻³ at 10⁵ s, **5.9·10⁻² at 10⁶ s (11.6 days), 0.42 at 10⁷ s**. f64 tier: 8.9·10⁻¹⁶ at 1 s, 1.0·10⁻¹⁰ at 10⁶ s, 6.3·10⁻¹⁰ at 10⁷ s. f32 tier with a binary64 clock wrapped to the cycle (`fmod(t, duration)`, then rounded): **6.5·10⁻⁸ to 7.4·10⁻⁸ at every time** | `time_s` is binary32: the phase is quantized to the time's ulp over the duration, as §3.2 predicted; past about a day of simulated time the gait visibly jitters. Time enters 1.2.0's gait only through this position, so a wrapped clock loses nothing |
| FK chain, 0.1 m bones | N = 5, 20, 100, 500 | tip error 2.5·10⁻⁸, 6.8·10⁻⁸, **2.5·10⁻⁶ m**, 5.0·10⁻⁵ m (2.5·10⁻⁷, 1.0·10⁻⁶ of the reach) | grows faster than linearly with N; harmless for skeletons (under 100 bones), visible only on long synthetic chains |
| `slerp` blending | `q = slerp(q, target, 0.1)` for 10⁴ frames, the target moving | the norm stays within 4.8·10⁻⁷ of 1 (binary64 6.7·10⁻¹⁶); both converge exactly | no drift: each slerp renormalizes |
| `solve_fabrik` | benchmarks.rs's 5-bone chain (0.5 m of reach), 72 targets from 0.05 to 0.499 m, at most 1000 rounds | tolerances 10⁻³ and 10⁻⁴: the same rounds on every target. 10⁻⁵, 10⁻⁶, 10⁻⁷: the same targets converge, the rounds differing on 1, 11 and 13 of them, by at most 1, 3 and 5. **10⁻⁸: 47 converge in f32, 60 in f64** | binary32's error test cannot fall much below an ulp of the positions (3·10⁻⁸ m at 0.3 m), so below that tolerance an f32 solve can run all its rounds. At the 10⁻³ and 10⁻⁴ that 1.2.0's tests and benches pass, the two tiers run the same rounds. The 12 targets at 0.499 m converge in neither tier below 10⁻⁶ within 1000 rounds: FABRIK's own slow approach near full reach |

**What the f32 tier does with this.** Nothing: it keeps 1.2.0's behaviour, stalls included, because its contract is
1.2.0's (Decision 1). The two findings a consumer can feel are the fatigue model at 60 Hz (MF settles 0.012 % low, and
half the frames advance nothing) and the gait clock past a day of simulated time. A third, FABRIK's convergence,
appears only at tolerances near 10⁻⁸ m, far below the 10⁻⁴ to 10⁻² that 1.2.0's tests and benches pass. All are 1.2.0's own behaviour, and the f64 tier removes them: binary64's ulp at
10⁶ s is 1.2·10⁻¹⁰ s. The precision guide (`docs/guides/precision.md`) points long-running consumers there; a consumer
on the f32 tier can instead keep its clock in binary64 and pass `time_s` wrapped to the cycle, which the row above
measures, without leaving 1.2.0's API.

## Class F (1): 2.0.0 against Rust 1.2.0's own bits (M7 part 2, 2026-12-05)

*(As of sharira 2.2.0, 2026-12-24: 202,559 rows, of which 196,921 (97.22 %) are the same bits. 5,549 differ in float
outputs: the 5,477 below, and 72 of the bone strength's 84, where sharira took another formula (ADR 002 row 24). The 2
texts are the same. 87 rows flip: the 21 below, and 66 JSON documents that 1.2.0 reads and sharira refuses (ADR 004): 16
of the 64 rows that are new, and 50 older ones that 2.1.2 read. Each holds, in a member the type does not have, a text
that is not UTF-8 (56), a lone surrogate escape (6) or 512 levels of nesting (4), which with the document is 513.)*

*(Corrected 2026-12-24. Until 2.2.0 this section said 199,346 of 202,495 (98.45 %), with 3,128 rows off and 19 flips.
The script gave 1.2.0 the reference's own JSON reader, which rounds every number correctly. serde_json 1.0.154, as
1.2.0 builds it, does not: 2,349 reader rows are off by an ulp or two, and 2 are refused. The figures below count
them: they were measured again on 2.1.2's corpus, whose record had the same totals as 2.0.0's.)*

**Method.** `scripts/oracle/class_f.py` runs gen.py's row builders a second time with 1.2.0's x86_64 differences in
place: glibc's transcendentals (`libm_model.py`: `expf`, `logf`, `sinf`, `cosf`, `acosf`, `atan2f`, `powf`, and in the
f64 islands and rasayan 1.2's energy model glibc's `pow`, `exp`, `log` and `expm1`) for the correctly rounded ones,
glam's SSE2 order for `Quat`, `Vec4` and `Mat4` (`glam_sse2.py`'s `REPLACES`) for the scalar path, and serde_json's
own reading of a document: what it skips unread, and how it rounds a number. A row's inputs are drawn with the
reference's functions, since 1.2.0 receives them as data; its output is computed with 1.2.0's. Every row 1.2.0 has
(the f32 tier and its f64 islands; not the f64 tier) is then compared with the golden corpus, which is the f32 tier's
bits on every target. 204 of those rows read glam's f64 types, which 1.2.0 has only through hisab's re-exports.
Nothing runs Rust: this is 1.2.0 as glibc 2.44, glam 0.29.3's SSE2 source and serde_json 1.0.154's define it. NEON
(1.2.0 on aarch64) is not modelled (port plan §3.1). `scripts/oracle/class_f.expected` records the comparison, and
every gate run reproduces it (on a host with another glibc it is not compared).

**The totals.** Of **202,495** rows of 1.2.0's, **196,995 (97.28 %) are the same bits**. 5,477 (2.70 %) differ only in
float outputs, 2 Debug texts print such a float, and **21 rows flip** a discrete result. Every difference has one of
three causes: a glibc function misrounding (by 1 ulp, at the primitive), glam's SSE2 order, or serde_json's rounding of
a number it reads. Nowhere else does 2.0.0 compute a bit 1.2.0 does not.

| Cause | Rows of 1.2.0's that differ (of those compared) | Largest difference |
|---|---|---|
| glibc's `logf`, `sinf`, `cosf` misround the primitive rows (`expf`, `acosf`, `atan2f`, `powf` never do) | `ln` 5 of 532, `sin` 4 of 428, `cos` 13 of 432, `sin_cos` 15 of 436 | 1 ulp |
| … through glam's constructors (`sin_cos` of a half angle) | `from_rotation_x`, `_y`, `_z` 6 of 314 each; `from_axis_angle` 6 of 670; `from_euler` 38 of 716 | 1–2 ulp; 32 ulp (1.2·10⁻⁷) in `from_euler`'s products |
| … through joint clamping (Euler angles) and `acos` | `JointLimits::clamp_rotation` 41 of 900, `Joint::clamp_rotation` 37 of 900; `rotation_between` 1 of 400 | 1.2·10⁻⁷ |
| … through fatigue's closed-form endurance (`ln`) | `time_to_exhaustion` 4 of 812 | 2 ulp (1.5·10⁻⁵ s) |
| glibc's binary64 functions in the f64 islands | `AllometricParams::bone_mass` 1 of 321 (`pow`); `MetabolicCoupling::tick` 1 of 1,500 (rasayan's `expm1` / `log`) | 1 ulp |
| glam's SSE2 order: `Vec4::dot`'s pairwise sum, `normalize` dividing by the length, rtm's `quat_mul`, `slerp`'s `m128_sin` | `Quat::normalize` 143 of 413, `Quat::dot` 152 of 764, `Quat::mul` 330 of 764, `Quat::slerp` 718 of 1,045 | 2 ulp on unit quaternions; 271 ulp (2.4·10⁻⁷) in `slerp`; up to 256 ulp on the far-from-unit inputs |
| … through blending (`slerp`) | `Pose::blend` 502 of 700 | 2.98·10⁻⁷ |
| … through FK (`Quat * Quat` in each bone's frame) | `forward_kinematics` and `matrix` 26 of 169 and 168, `position` 10, `rotation` 21, `world_center_of_mass` 3 of 224; `Body` scripts 4 of 184 | up to 1,280 ulp; 8·10³¹ in absolute terms on the drawn skeletons whose values reach f32's limit |
| … through IK (FK, `rotation_between`, the shortest arc) | `to_pose` 178 of 626, `solve_two_bone` 380 of 1,609, `solve_fabrik` 414 of 2,305 | 1.4·10⁻⁵ in `to_pose`'s rotations; 2.4 and 1.6 at most in the solvers' outputs (an ulp count is no measure near zero, where a component can change sign) |
| … through soorat's builders (FK) | `from_skeleton` 20 of 254, `add_joints` 8 of 372, `from_muscles` 9 of 186 | as FK |
| serde_json's number reading: the digits as a binary64, times or over a power of ten that is one too, each rounded (its `float_roundtrip` feature, which 1.2.0's build leaves off, reads them exactly) | the JSON readers of `f32` 548 of 9,235, `f64` 1,735 of 7,509, `AllometricParams` 25 of 120, `MetabolicCoupling` 10 of 104, glam's f64 types 31 of 204; no struct of f32 fields | 1 ulp in binary32, 2 ulp in binary64 |

**Every flip** (`class_f.expected` lists each with its golden file and line):
- **The JSON readers of `f32` and `f64`, 1 row each** (`json.tsv:42068–42069`). 1.7976931348623158e308 rounds to the
  largest binary64 value, which the f64 reader gives and the f32 reader narrows to ∞. serde_json's product overflows,
  and 1.2.0 refuses the text.
- **`Pose::blend`, 1 row** (`pose.tsv:3159`). 1.2.0 keeps a blended rotation only when it is more than 10⁻⁶ from the
  identity. This row's slot 0 blends to z = 1.0000001·10⁻⁶ in the f32 tier and is kept; glam's SSE2 `slerp` gives
  exactly 10⁻⁶, so 1.2.0 leaves the slot unset. The row is one of those placed on that threshold.
- **`solve_two_bone`, 2 rows** (`ik.tsv:6943–6944`). Targets placed an ulp beyond reach − 10⁻⁶: the f32 tier finds
  them out of reach (None), and 1.2.0, whose chain geometry came out of SSE2 FK a little longer, solves them. Both
  rows are the reach test's deliberate edge.
- **`solve_fabrik`, 16 rows** (`ik.tsv:10781–10797`, one skeleton under 16 targets). A drawn ill-valued skeleton whose
  `head` bone sits at (3.4·10³⁸, 3.4·10³⁸, −3.4·10³⁸), f32's limit: its FK overflows, and the two orders overflow
  differently. The f32 tier returns a pose, and 1.2.0 None.
- **`Debug<WorldTransforms>`, 2 texts** (`debug.tsv:27961`, `:27966`): the matrices of FK under a rotated root, printed,
  differ in the last digit of a few entries, from the same SSE2 products.

**Reading.** The f32 tier is 1.2.0 on x86_64 Linux wherever glibc and serde_json round correctly and glam's scalar
order equals its SSE2 order, which is 97.28 % of the corpus's rows, chosen to concentrate on edges. Where they differ,
2.0.0 gives the accurate bits (correctly rounded, the same on every target) and 1.2.0 gave the host's, or
serde_json's. No consumer-visible behaviour changes except at a decision edge, where an ulp moves a verdict: the
identity threshold of `Pose::blend`, IK's reach test, a skeleton at f32's overflow limit, and a number at f64's. A
consumer that needs 1.x's exact x86_64 bits on those edges cannot get them from 2.0.0, and 1.x never gave them on
aarch64 (NEON) either.

## Class F (2): the f64 tier against the f32 tier (M8 part 2a, 2026-12-05)

**Method.** The corpus gives each tier rows of its own, and the f64 tier's draw their inputs at binary64, so an f32
row rarely has an f64 twin on the same inputs. `scripts/oracle/class_f2.py` makes one for every f32-tier row whose
function has an f64 twin: the row under the twin's name (`Muscle64::force_at`, `DQuat::slerp`, `f64::exp`), its
binary32 inputs widened exactly. The parity harness replays these through the f64 tier in a dump mode
(`SHARIRA_PARITY_DUMP`): the library itself, as `[lib.dual]` lists it. Each row's f64 outputs are compared with the
f32 tier's own, which the corpus holds and the f32 tier reproduces at 0 ulp on every target. An output is **equal** when
the f32 tier's value is the f64 tier's rounded to binary32, and otherwise **off** by its distance from that value in
binary32 ulps. JSON and Debug (formats, not computations), constants, errors and logging are left out, as are 137 rows
of functions both tiers share. `scripts/oracle/class_f2.expected` records every function, every flip and its cause,
and every gate run reproduces it.

**The totals.** Of **112,466** rows, **87,836 (78.1 %) are equal**: there f32 lost nothing beyond the final
rounding. 23,597 are off: 11,206 by 1 ulp, 2,789 by 2, 3,783 by 3–16 and 5,819 by more. **1,033 flip** a discrete
result. *(As reviewed, P(-1) part 2a: 87,840 equal and 11,202 off by 1 ulp at M8 part 2a. Four `add_joints` rows moved
from equal to 1 ulp when a joint's child of −1 came to be read as bone 0, as ADR 002 row 8 reads a stored BoneId: their
markers now sit at bone 0's position, which the tiers compute an ulp apart, where they had sat at the origin.)* The corpus concentrates on edges (signed zeros, subnormals, f32's overflow limit, values placed on thresholds),
so these shares describe the corpus, not a typical simulation; P6 (above) measures typical use.

| Module | Rows | Equal | Off ≤ 2 ulp | Off > 2 ulp | Flips | Reading |
|---|---|---|---|---|---|---|
| math | 8,815 | 98.2 % | 158 | 0 | 0 | `exp`, `atan2`, `powf` and `sqrt` always equal. 19 rows of `ln`, `sin`, `cos`, `sin_cos` and `acos` are 1 ulp apart where the f64 result rounded a second time misses the correctly rounded binary32 value: there the f32 tier is the accurate one. `powi` (up to 2 ulp) and the degree conversions round each step in f32 |
| vecmath | 28,951 | 68.5 % | 6,918 | 2,043 | 150 | the products and normalizations. About three quarters of the rows off by more than 16 ulps have a value past f32's range or their worst component near zero; `to_euler` at the gimbal lock splits the angles differently (the same rotation). Every flip is range: `try_normalize` gives None where f32's squared length overflows or underflows |
| skeleton, joint, pose | 23,712 | 85.0 % | 2,363 | 1,186 | 3 | `bone_direction`'s normalization (on offsets at f32's subnormal limit f32 falls back to +Y where f64 still finds a direction), joint clamping through Euler angles (at the gimbal lock the tiers split the angles differently and clamp to different rotations) and `Pose::blend`'s `slerp` (up to 2.4·10⁻⁷). The 3 flips are `Pose::blend`'s identity threshold, on rows placed at 10⁻⁶, where each tier reads its own `1e-6` |
| allometry, morphology | 4,439 | 91.8 % | 341 | 21 | 0 | the power laws are an f64 island, equal in both tiers; what differs is the narrowing into f32 bones and the scales' f32 products |
| kinematics, body | 1,081 | 26.6 % | 274 | 445 | 74 | FK composes a quaternion and a matrix product per bone, so few outputs survive a chain unchanged. Every flip is range: skeletons drawn at f32's overflow limit |
| ik | 6,620 | 53.6 % | 498 | 2,406 | 168 | 74 flips are the reach test: goals the corpus places within ulps of the f32 tier's threshold, each within 32 binary32 ulps of the f64 tier's own; 94 are range (among them class F (1)'s skeleton at f32's limit) |
| muscle | 1,645 | 76.8 % | 271 | 110 | 0 | forces within 12 ulp (`force_at`: 33,007,056 N in f32 against 33,007,074.3 in f64 at the largest) |
| fatigue, bioenergetics | 5,229 | 77.4 % | 856 | 325 | 0 | each step's compartments; over a session MF drifts (0.85476 in f32 against 0.85456 in f64 after one at demand 1 and dt 0.01 s: 2.0·10⁻⁴). The endurance on the row placed at its asymptote, demand R / (F + R): 8,182 s in f32 against 9,337 s in f64 |
| gait | 19,122 | 72.9 % | 1,950 | 2,706 | 519 | 378 flips are a phase: times the corpus places at a touchdown, a lift-off or a cycle's start ±1 ulp, each within one binary32 ulp of it exactly; 140 are range (times past 2⁶⁴, NaN or ±∞ durations); 1 is a transition ending a frame later in f32 (the controller's progress reaches 0.99999905 where f64's reaches 1). A cycle position at the wrap reads 0 in one tier and just under 1 in the other: off by 1 in value, not a flip |
| biomechanics | 4,383 | 89.1 % | 196 | 184 | 98 | 94 flips are range (hulls and forces at f32's limit); 4 are the zero-moment point at \|g + a.y\| = 10⁻⁸, where each tier reads its own `1e-8` |
| bridge | 7,597 | 100 % | 0 | 0 | 0 | an f64 island: both tiers compute the same binary64 values |
| soorat | 872 | 57.9 % | 170 | 176 | 21 | as FK; every flip is range |

**Every flip by cause** (`class_f2.expected` lists each with its golden file and line):
- **range, 573:** an input or either tier's output whose square leaves binary32's normal range (|x| ≥ 2⁶⁴, or nonzero
  below 2⁻⁶³) or that is not finite. f32 overflows to ±∞ or NaN, or underflows to 0, where f64 does not.
- **phase, 378:** gait rows whose time is within one binary32 ulp of a limb's touchdown, lift-off or cycle boundary.
- **reach, 74:** IK verdicts (a pose against None) on goals within 32 binary32 ulps of the f64 tier's reach threshold.
- **threshold, 4:** the zero-moment point at its 10⁻⁸ denominator test.
- **other, 4:** `Pose::blend`'s 10⁻⁶ identity threshold (3 rows) and the controller transition a frame late (1).

**Reading.** On ordinary values the f32 tier rounds as f32 must: a single arithmetic operation is the f64 result
rounded, and a chain (FK, IK, Euler angles, `slerp`) collects a few ulps per step. Every discrete difference is at an
edge: f32's range, or a threshold the corpus places inputs on. None is a computation one tier gets wrong. The f64 tier
runs the same code at binary64: its range reaches 10³⁰⁸ and its rounding is about 2²⁹ times finer, so the same
thresholds remain but far fewer inputs come near them. A consumer whose values approach f32's range, whose clock runs
past a day of simulated time (P6), or that needs a verdict stable to better than f32's ulp wants the f64 tier;
`docs/guides/precision.md` says when.
