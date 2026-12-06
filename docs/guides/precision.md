# Choosing a precision

sharira 2.1 comes in two precision tiers built from one source. Both run 1.2.0's formulas in 1.2.0's operation order
(glam's scalar path for the vector math), with every operation and every transcendental correctly rounded at the
tier's precision. Only the precision differs: whatever separates the two tiers' results is binary32's error.

| | f32 tier | f64 tier |
|---|---|---|
| Names | `shar_*`, `Shar*`, `SHAR_*` floats | `shar64_*`, `Shar64*`, `SHAR64_*` floats |
| Bundles | `dist/sharira.cyr` (`[lib]`), `dist/sharira-bio.cyr` (`[lib.bio]`) | `dist/sharira-f64.cyr` (`[lib.f64]`), `dist/sharira-bio64.cyr` (`[lib.bio64]`) |
| A float result | its bits in an i64: bind it to `var x: f32` | an f64 |
| JSON | 1.2.0's bytes, in both directions | serde_json's f64 text; a 1.x document reads as the nearest f64 of each number |
| Records | a quaternion 16 bytes, a matrix 64, a bone 68 | 32, 128, 104 |

`dist/sharira-dual.cyr` (`[lib.dual]`) carries both. Enum members, error codes, integer constants (`SHAR_*`), logging
and the IK scratch pool are shared, so the tiers' names never collide. [`docs/examples/dual.cyr`](../examples/dual.cyr)
builds the same leg in each.

```toml
[deps.sharira]
git = "https://github.com/MacCracken/sharira.git"
tag = "2.1.0"
modules = ["dist/sharira-f64.cyr"]     # or dist/sharira-dual.cyr for both tiers
```

The stdlib list and `dce = true` are as in [the getting-started guide](getting-started.md). For the bioenergetics
coupling in the f64 tier, take `dist/sharira-bio64.cyr` and declare rasayan 2.0.1 before it, as for
`dist/sharira-bio.cyr`.

## Stay on the f32 tier when

- **You exchange data with 1.x or with f32 consumers.** The f32 tier is 1.2.0's contract: its types, its JSON byte for
  byte, its memory.
- **Your values are ordinary and your runs are short.** Probe P6 runs typical workloads through both tiers (ADR 005
  has the table). On those, binary32 costs little:
  - forward kinematics: the tip of a 100-bone chain lands 2.5·10⁻⁶ m from the f64 tier's;
  - muscle activation: within 3.7·10⁻⁷;
  - `slerp` blending, 10⁴ frames: no drift, because each slerp renormalizes;
  - FABRIK at 10⁻³ or 10⁻⁴ (the tolerances 1.2.0's tests pass): the same rounds on every target.

## Take the f64 tier when

**Your clock runs long.** 1.2.0 passes the gait time as an f32, so the phase can be no finer than the time's ulp over
the cycle's duration. Phase error for a 0.6 s cycle, in cycles:

| Simulated time | f32 tier | f32 tier, clock wrapped (below) | f64 tier |
|---|---|---|---|
| 1 s | 3.9·10⁻⁷ | 6.5·10⁻⁸ | 8.9·10⁻¹⁶ |
| 10⁴ s (2.8 h) | 9.7·10⁻⁴ | 6.5·10⁻⁸ | 1.8·10⁻¹² |
| 10⁶ s (11.6 days) | **5.9·10⁻²** | 6.8·10⁻⁸ | 1.0·10⁻¹⁰ |
| 10⁷ s (116 days) | **0.42** | 7.4·10⁻⁸ | 6.3·10⁻¹⁰ |

Past about a day of simulated time, an f32-tier gait jitters visibly.

**You step fatigue at frame rate.** At 60 Hz the fatigue model's per-step transfer often falls below half an f32 ulp
of the pools. Under sustained load, 103,698 of an hour's 216,000 steps change nothing, and the fatigued pool settles
0.012 % low (0.81795 against 0.81805). On every one of those steps the f64 tier's pools move. Larger steps stall
less: 1,866 of 3,600 at dt = 1 s.

**You solve IK to tight tolerances.** FABRIK's error test cannot fall much below an f32 ulp of the joint positions
(3·10⁻⁸ m at 0.3 m). At a tolerance of 10⁻⁸ m, P6's f64 tier converges on 60 of its 72 targets and the f32 tier on 47:
each of the other 13 f32 solves runs all its rounds. The last 12 targets, at 0.499 m of the chain's 0.5 m reach,
converge in neither tier within 1000 rounds: there FABRIK itself approaches slowly.

**Your values approach f32's range.** A length squares its components, so in the f32 tier a value of 2⁶⁴ (1.8·10¹⁹) or
more overflows. A nonzero value below 2⁻⁶³ (1.1·10⁻¹⁹) underflows instead. Either way a normalization returns None or
a fallback where the f64 tier returns a direction. Of class F (2)'s 1,033 differences in a discrete result between the
tiers, 573 are this. The f64 tier's range reaches 10³⁰⁸.

**You need a verdict stable to better than f32's ulp.** IK's reach test, `Pose::blend`'s identity threshold (10⁻⁶),
the zero-moment point's denominator test (10⁻⁸) and a gait phase's touchdown and lift-off are thresholds. Each tier
compares against its own rounding of the threshold, so an input within an f32 ulp of one can get a different verdict
in each tier. The f64 tier's rounding is about 2²⁹ times finer, so far fewer inputs land that close.

## A long clock on the f32 tier

Time enters a gait only as `time_s / duration − offset`, taken modulo 1. A time and the same time less a whole number
of cycles therefore give the same phase. Keep your clock in binary64 and pass the f32 tier the time wrapped to the
cycle of the gait you query:

```cyrius
var clock: f64 = 0.0;                          # seconds since the start, in binary64
# … each frame:
clock = clock + dt;
var c: *SharGaitCycle = shar_gait_cycle(&gait);
var dur32: f32 = c.cycle_duration_s;
var dur: f64 = f32_to(dur32);                  # exact
var q: f64 = clock / dur;
var k: f64 = f64_floor(q);
var kd: f64 = k * dur;
var wrapped: f64 = clock - kd;
var t: f32 = f32_from(wrapped);                # rounded to the nearest f32
var phase = shar_gait_limb_phase(&gait, 0, t);
```

The phase then stays within 7.4·10⁻⁸ cycles at any time (the table's middle column), on 1.2.0's types and API. The
wrap is exact for one gait. A gait blended by the controller changes its duration during a transition, and in 1.2.0's
model the phase moves with it whatever the clock reads.

## Both tiers in one program

Take `dist/sharira-dual.cyr` and keep each structure in the tier it needs: the body that goes to an f32 renderer in
the f32 tier, a long simulation or a fatigue model in the f64 tier. Cross between them with Cyrius's builtins:
`f32_to(x)` widens an f32 to f64 exactly, and `f32_from(x)` rounds an f64 to the nearest f32. A structure crosses field
by field; no function converts one tier's records to the other's.

## The tiers do not agree bit for bit

Class F (2) replays every f32-tier row of the parity corpus through the f64 tier (ADR 005):
- **78.1 % of the rows are equal:** the f32 result is exactly the f64 result rounded to f32.
- **A single operation is the f64 result rounded,** except in 19 `math` rows where that second rounding misses the
  correctly rounded f32 value. In those rows the f32 tier is the more accurate.
- **A chain gathers a few f32 ulps per step:** FK, IK, Euler angles, `slerp`.
- **Every difference in a discrete result is at an edge:** f32's range, or an input within an ulp of a threshold.

Compare the two tiers' outputs within a tolerance, never for equality.

## What the f64 tier costs

24 of 1.2.0's 35 benchmarks run within 10 % of the f32 tier's time
([the benchmark record](../benchmarks-rust-v-cyrius.md)). The f64 tier is slower in two cases:
- **It copies or walks records twice the size:**
  - `support_polygon_4`: 843 ns against 611 ns;
  - `apply_morphology_20`: 13.2 µs against 9.7 µs;
  - the allometric biped: 9.7 µs against 7.6 µs.
- **Its `slerp` takes the correctly rounded `acos`** where the f32 tier evaluates glam's polynomial:
  `pose_blend_20` takes 11.1 µs against 9.3 µs.

It is faster where the cost is a single transcendental. Correctly rounded binary64 primitives are cheaper than binary32
ones, which test the binary64 value for a midpoint before they round:
- `muscle_current_force`: 90 ns against 122 ns;
- `fatigue_time_to_exhaustion`: 104 ns against 119 ns.

Every record takes twice the float bytes.

## Where the numbers come from

- **P6:** `scripts/probes/p6_drift.py` (the models, in Python and MPFR) and `scripts/probes/p6_drift.cyr` (the
  library, both tiers on `[lib.dual]`). They print identical lines on x86_64, aarch64 and Windows, and every gate run
  checks that. ADR 005 has the full table.
- **Class F (2):** `scripts/oracle/class_f2.py` and its record, `scripts/oracle/class_f2.expected`.
