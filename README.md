# Sharira

**Sharira** (शरीर — Sanskrit for "body, physical form") — physiology engine for skeletal structures, musculature,
locomotion, and biomechanics, in [Cyrius](https://github.com/MacCracken/cyrius).

Part of the [AGNOS](https://github.com/MacCracken) ecosystem.

> **sharira 2.x is the Cyrius port of the Rust crate 1.2.0**: the same modules and formulas, every result correctly
> rounded and the same bits on every target, in two precisions. The **f32 tier** (`shar_*`, since 2.0.0) keeps 1.2.0's
> f32 types and JSON; the **f64 tier** (`shar64_*`, since 2.1.0) runs the same functions in binary64. Rust users can
> stay on [crates.io](https://crates.io/crates/sharira) sharira 1.2.x (frozen in `rust-old/`); the
> [migration guide](docs/guides/migration-2.0.md) covers the move, and the [precision guide](docs/guides/precision.md)
> says which tier to take.

## What It Does

Sharira defines what a body **is** — bones, joints, muscles, gaits, and biomechanics. Other libraries decide what it
does, how it moves, and how it looks.

```text
soorat  → renders the body (mesh + skinned skeleton)
sharira → defines the body (bones, joints, muscles, gaits)  ← this library
jantu   → decides what the body does (instinct, survival)
bhava   → reads the body into mood and metabolic load (personality, emotion)
impetus → physics (forces, collision, gravity)
```

## Features

- **Skeleton** — bone hierarchies with parent-child navigation, mass computation, chain traversal, structural validation
- **Joints** — ball, hinge, pivot, saddle, fixed, planar — with axis limits, clamping, violation measurement, stiffness,
  damping
- **Muscles** — Hill-type model (Gaussian active force-length, exponential passive tension, Hill/Katz force-velocity,
  pennation), activation dynamics, tendon (toe + linear region), moment arms
- **Kinematics & IK** — forward kinematics, poses with slerp blending, analytic two-bone IK (pole vectors) and FABRIK
  (effector orientation), both verified by FK round trip
- **Gaits** — walk, run, trot, canter, gallop presets with Hildebrand footfall timing, circular gait blending,
  speed-driven gait controller, foot placements
- **Biomechanics** — center of mass, ground reaction force (per limb), cost of transport, support polygon, Zero Moment
  Point, stability margin
- **Fatigue** — three-compartment motor-unit model (Xia & Frey-Law 2008) with closed-form endurance time
- **Scaling & variation** — allometric skeletons from body mass (McMahon, Alexander), morphology presets and random
  variation
- **Body Plans** — bipedal, quadruped, hexapod, octopod, serpentine, avian, aquatic, centipede
- **Bridges** — primitive-value converters for impetus (physics), ushma (thermal), dravya (materials)
- **soorat** — skeleton, muscle, gait and body-plan visualization data, dropped by DCE when unused
- **Bioenergetics** — energy-driven fatigue rates on rasayan 2.1.0 (the `[lib.bio]` bundle)
- **Text** — every type reads and writes serde_json's text (byte-compatible with 1.x) and Rust's `{:?}`
- **Two precisions** — the f32 tier (1.2.0's types) and the f64 tier (`shar64_*`: for long clocks, tight tolerances
  and values beyond f32's range), generated from one source; `[lib.dual]` takes both into one program

## Quick Start

```toml
[deps]
stdlib = ["log", "sakshi", "bayan", "result", "ganita", "math", "string", "atomic", "io", "str", "float_text", "fmt",
    "freelist", "sort"]

[deps.sharira]
git = "https://github.com/MacCracken/sharira.git"
tag = "2.2.0"
modules = ["dist/sharira.cyr"]
```

sharira 2.2 needs cyrius 6.7.23 or later: it takes `float_text`, `sort` and the correctly rounded functions from the
stdlib.

```cyrius
# A skeleton, a muscle on the Hill model, a gait. An f32 comes back as its bits in an i64: bind it to a typed f32.
var skeleton: SharSkeleton;
var t, e = shar_skeleton_new(&skeleton, "biped", 5);
var b: SharBone;
shar_bone_new(&b, 0, "pelvis", 6, f32_from(0.2), f32_from(5.0), SHAR_BONE_NONE);
var t0, e0 = shar_skeleton_add_bone(&skeleton, &b);
shar_bone_new(&b, 1, "femur_l", 7, f32_from(0.45), f32_from(4.0), 0);
var t1, e1 = shar_skeleton_add_bone(&skeleton, &b);
var mass: f32 = shar_skeleton_total_mass(&skeleton);

var quad: SharMuscle;
shar_muscle_new(&quad, "quad", 4, 0, 1, SHAR_MUSCLE_GROUP_EXTENSOR, f32_from(5000.0), f32_from(0.3));
shar_muscle_set_activation(&quad, f32_from(0.8));
var force: f32 = shar_muscle_current_force(&quad, f32_from(0.3));      # isometric, at rest length
var dynamic: f32 = shar_muscle_force_at(&quad, f32_from(0.3), f32_from(-3.0));   # while shortening

var walk: SharGait;
var tw, ew = shar_gait_human_walk(&walk);
var speed: f32 = shar_gait_speed(&walk);

shar_gait_drop(&walk);
shar_skeleton_drop(&skeleton);
```

[`docs/examples/basic.cyr`](docs/examples/basic.cyr) is a complete program (1.2.0's `basic.rs`, with IK and the
posed body's center of mass); [the guide](docs/guides/getting-started.md) shows each task. In the f64 tier the same
code reads `Shar64Skeleton`, `shar64_skeleton_new`, `var mass: f64 = …` and plain f64 literals;
[`docs/examples/dual.cyr`](docs/examples/dual.cyr) runs basic.rs's leg in both tiers.

### Bundles

| Bundle | Rust feature | Description |
|---|---|---|
| `dist/sharira.cyr` (`[lib]`) | default, `soorat-compat`, `logging` | the f32 tier: everything but bioenergetics; DCE drops what a program never calls |
| `dist/sharira-bio.cyr` (`[lib.bio]`) | `bioenergetics` | adds the rasayan coupling; declare rasayan 2.1.0 before it |
| `dist/sharira-f64.cyr` (`[lib.f64]`) | — | the f64 tier, as `[lib]` |
| `dist/sharira-bio64.cyr` (`[lib.bio64]`) | — | the f64 tier, as `[lib.bio]` |
| `dist/sharira-dual.cyr` (`[lib.dual]`) | — | both tiers in one program, the files they share once; DCE drops the tier a program doesn't call |

## Dependencies

| Dependency | Purpose |
|---|---|
| Cyrius stdlib | `ganita` (correctly rounded functions), `math` (IEEE and Rust float semantics), `float_text` (float text), `sort` (the hull), `alloc` / `freelist` (owned storage), `atomic` (the IK scratch pool), `bayan` (JSON), `sakshi` + `log` (logging), `result`, `str`, `fmt`, `io` |
| rasayan 2.1.0 | optional (`[lib.bio]`, `[lib.bio64]`): the bioenergy state |

The vector layer is sharira's own: glam 0.29.3's scalar path, transcribed (ADR 006). The correctly rounded primitives
are the stdlib's, `ganita` (ADR 003).

## Consumers

| Library | Usage |
|---|---|
| **kiran** | Character/creature body definitions |
| **soorat** | Skeletal mesh rendering, muscle debug overlay |
| **jantu** | Body plan drives creature behavior capabilities |
| **bhava** | Its Cyrius port's `physiology` bridge: Kleiber's BMR as metabolic load (`body_mass_to_bmr`), the `GaitType` members |
| **impetus** | Body mass/inertia for physics simulation |

## Documentation

- [Getting started](docs/guides/getting-started.md) — the common tasks in Cyrius
- [Migrating from 1.x](docs/guides/migration-2.0.md) — what changes from the Rust crate
- [Choosing a precision](docs/guides/precision.md) — the f32 tier or the f64 tier, by measurement
- [Architecture overview](docs/architecture/overview.md) — module map, memory, numbers, verification
- [ADRs](docs/adr/) — the port's decisions; ADR 002 lists every API difference, ADR 005 the numbers against 1.2.0
- [Benchmarks](docs/benchmarks-rust-v-cyrius.md) — every 1.2.0 benchmark, twinned

## Development

```sh
cyrius deps                                   # resolve dependencies (vendors lib/)
cyrius build src/main.cyr build/sharira       # compile
cyrius test                                   # every suite and the 322,038-row parity corpus
cyrius bench                                  # benchmarks
bash scripts/gates.sh                         # every gate, on x86_64 ELF, PE and aarch64
```

Correctness is checked against an accurate reference, not against Rust: Python and MPFR evaluate each formula of
1.2.0's source with every operation correctly rounded (`scripts/oracle/`) at each tier's precision, and the Cyrius
library must match every row at 0 ulp on three targets. All 244 of 1.2.0's tests are ported, in both tiers, and every
Rust public item has its Cyrius name in each. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and [CLAUDE.md](CLAUDE.md) for the rules.

## Roadmap

See [docs/development/roadmap.md](docs/development/roadmap.md): joints, IK, mass and muscle (2.3), locomotion and
balance (2.4), fatigue and energetics (2.5), then the 1.x roadmap's milestones (2.6–2.10), each in both tiers. The
literature review behind them is [docs/development/research-2.1.md](docs/development/research-2.1.md).

## License

GPL-3.0-only: version 3 of the License only. See [LICENSE](LICENSE).
